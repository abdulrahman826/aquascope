"""Regression gate for the existing AquaScope engine (Remediation M0).

  python scripts/regression_snapshot.py --record   # write data/regression/baseline.json
  python scripts/regression_snapshot.py --check    # recompute and compare against the baseline

Reproduces the dataset and the held-out evaluation into a temporary directory (existing artifacts are
only read, never written) and compares a canonical hash of the evaluation that excludes wall-clock
fields (timestamps, runtimes, latencies), which legitimately vary between runs.

The frozen artefacts were generated with the legacy hydraulic model; dataset.build and evaluation.run run under the model
the artefact set declares (simulation.artifact_hydraulic_model), so this gate checks legacy reproduction.

Dataset check (2026-12-15): byte equality of the regenerated dataset.csv is reported (dataset_md5_identical) but the gate
requires EQUIVALENCE (dataset_equivalent): same rows and columns, scenario ids equal after removing the "<class>-" prefix
that 541a68b removed on purpose, and numbers equal within a relative 1e-9. Byte equality cannot hold across machines:
np.polyfit's slope features differ in the last bits between numeric-library builds (observed max relative difference
1.4e-12 on the 2026-12-15 machine). Any real change to the data is far above that tolerance and still fails the gate.
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
BASELINE = ROOT / "data" / "regression" / "baseline.json"
VOLATILE = ("generated_at", "runtime_s", "latency")


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def _round(x):
    """Floats rounded to 12 significant digits: RandomForest.predict_proba (n_jobs=-1) sums tree outputs in a
    thread-dependent order, producing last-bit differences (~1e-17) in ECE/Brier between identical runs."""
    if isinstance(x, float):
        return float(f"{x:.12g}")
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return x


def canonical_eval(ev: dict) -> str:
    ev = copy.deepcopy(ev)
    for k in VOLATILE:
        ev.pop(k, None)
    ev.get("selection", {}).pop("p95_latency_s", None)
    return hashlib.md5(json.dumps(_round(ev), sort_keys=True).encode()).hexdigest()


def dataset_equivalent(new_csv: Path, stored_csv: Path, rtol: float = 1e-9) -> tuple[bool, str]:
    import numpy as np
    import pandas as pd
    a = pd.read_csv(stored_csv, dtype={"location": str})
    b = pd.read_csv(new_csv, dtype={"location": str})
    if a.shape != b.shape or list(a.columns) != list(b.columns):
        return False, f"shape/columns differ: {a.shape} vs {b.shape}"
    sid = a.scenario_id.astype(str).str.replace(r"^[a-z_]+-", "", regex=True)
    if not sid.equals(b.scenario_id.astype(str)):
        return False, "scenario ids differ"
    num = a.select_dtypes("number").columns
    other = [c for c in a.columns if c not in num and c != "scenario_id"]
    if not a[other].fillna("").astype(str).equals(b[other].fillna("").astype(str)):
        return False, "non-numeric columns differ"
    diff = (a[num] - b[num]).abs().to_numpy()
    scale = np.maximum(np.abs(b[num].to_numpy()), 1e-12)
    worst = float(np.nanmax(diff / scale)) if diff.size else 0.0
    return worst <= rtol, f"max relative difference {worst:.3g} (tolerance {rtol:g})"


def snapshot() -> dict:
    from aquascope import config as C, dataset, evaluation
    art = C.ARTIFACT_DIR
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests",
                            "--ignore-glob=tests/test_remediation*.py"], cwd=ROOT, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr[-300:]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dataset.DATASET_CSV = tmp / "dataset.csv"          # regenerate into temp, compare bytes
        dataset.build()
        regenerated_dataset = md5(tmp / "dataset.csv")
        equivalent, why = dataset_equivalent(tmp / "dataset.csv", art / "dataset.csv")
        dataset.DATASET_CSV = art / "dataset.csv"          # evaluate on the committed dataset (read-only)
        evaluation.EVAL_PATH = tmp / "evaluation.json"
        evaluation.SELECTION_PATH = tmp / "selection.json"
        evaluation.DETECTOR_PATH = tmp / "detector.json"
        reproduced = evaluation.run()
        reproduced = json.loads(json.dumps(reproduced, default=float))
        det_same = (tmp / "detector.json").read_text() == (art / "detector.json").read_text()
        sel_new = json.loads((tmp / "selection.json").read_text())
    stored = json.loads((art / "evaluation.json").read_text())
    sel_old = json.loads((art / "selection.json").read_text())
    for s in (sel_new, sel_old):
        s.pop("p95_latency_s", None)
    return {
        "existing_tests": {"returncode": tests.returncode, "summary": summary},
        "artifact_md5": {p.name: md5(p) for p in sorted(art.iterdir()) if p.is_file()},
        "dataset_regenerated_md5": regenerated_dataset,
        "dataset_md5_identical": regenerated_dataset == md5(art / "dataset.csv"),
        "dataset_equivalent": equivalent, "dataset_equivalence_detail": why,
        "evaluation_canonical_md5_stored": canonical_eval(stored),
        "evaluation_canonical_md5_reproduced": canonical_eval(reproduced),
        "detector_reproduced_identical": det_same,
        "selection_reproduced_identical": _round(sel_new) == _round(sel_old),  # same 12-sig-fig rule as the eval hash
    }


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--check"
    snap = snapshot()
    ok = (snap["existing_tests"]["returncode"] == 0
          and snap["dataset_equivalent"]
          and snap["evaluation_canonical_md5_reproduced"] == snap["evaluation_canonical_md5_stored"]
          and snap["detector_reproduced_identical"] and snap["selection_reproduced_identical"])
    snap["reproduced_ok"] = ok
    print(json.dumps(snap, indent=2))
    if mode == "--record":
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(json.dumps(snap, indent=2))
        print(f"baseline written to {BASELINE}")
    else:
        base = json.loads(BASELINE.read_text())
        diffs = [k for k in ("artifact_md5", "evaluation_canonical_md5_reproduced") if base[k] != snap[k]]
        ok = ok and not diffs
        print("REGRESSION CHECK:", "PASS" if ok else f"FAIL {diffs}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
