#!/usr/bin/env python
"""AquaScope scenario package exporter — AquaScope Package Contract 2.0 (docs/integration/AQUASCOPE_CONTRACT_2.0.md).

Main is the only producer of scenario packages. The package is built by aquascope.contract.package from
aquascope.engine (the same code the REST routes and the live session API use); this script only handles files.

  cd backend
  python scripts/export_package.py init     --spec '{"event_class":"abrupt_leak","location":"31","severity":0.5,"seed":7000001}'
                                            --label "Demonstration: pressure anomaly" [--package-id ID] [--inputs FILE]
  python scripts/export_package.py export   --inputs ../private/<id>.inputs.json --out <dir> [--replace] [--operator-only]
  python scripts/export_package.py verify   --package <dir>
  python scripts/export_package.py examples --out ../docs/integration/examples      (the documented reference set)
  python scripts/export_package.py library  --out <Aquascope-3D>/library            (3D Scenario Library, 98 packages)

`init` writes the PRIVATE inputs file (true spec + reveal nonce + creation time) under private/ (git-ignored). The same
inputs re-export byte-identical packages. Seeds must lie outside every benchmark seed range (demonstration packages are
never benchmark cases). Limitations: all values are simulations of EPANET Net1; integrity is not authenticity.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from aquascope.contract import package as P  # noqa: E402
from aquascope.contract.canonical import Rejected, encode, parse  # noqa: E402
from aquascope.simulation import ScenarioSpec  # noqa: E402

PRIVATE = BACKEND.parent / "private"

# The documented reference examples (R4). Public demonstration scenarios: their reveal halves are published on purpose,
# so consumers can test reveal handling. They are NOT operator-exercise packages.
EXAMPLES = [
    {"package_id": "example-leak-act", "display_label": "Example A: pressure anomaly (reference package)",
     "spec": {"event_class": "abrupt_leak", "location": "121", "severity": 0.7, "seed": 7000101, "mismatch": 0.05},
     "nonce": "0" * 63 + "1", "created_utc": "2026-12-15T00:00:00Z"},
    {"package_id": "example-leak-investigate", "display_label": "Example B: pressure anomaly (reference package)",
     "spec": {"event_class": "abrupt_leak", "location": "122", "severity": 0.7, "seed": 7000102, "mismatch": 0.05},
     "nonce": "0" * 63 + "2", "created_utc": "2026-12-15T00:00:00Z"},
    {"package_id": "example-baseline", "display_label": "Example C: routine monitoring (reference package)",
     "spec": {"event_class": "normal", "seed": 7000101, "mismatch": 0.05},
     "nonce": "0" * 63 + "3", "created_utc": "2026-12-15T00:00:00Z"},
    {"package_id": "example-sensor-bias", "display_label": "Example D: instrument anomaly (reference package)",
     "spec": {"event_class": "sensor_bias", "location": "22", "severity": 0.6, "seed": 7000101, "mismatch": 0.05},
     "nonce": "0" * 63 + "4", "created_utc": "2026-12-15T00:00:00Z"},
]


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def export(inputs: dict) -> dict:
    spec = ScenarioSpec(**inputs["spec"])
    r = P.run_pipeline(spec)
    return P.package_from_pipeline(r, package_id=inputs["package_id"], display_label=inputs["display_label"],
                                   nonce=inputs["nonce"], created_utc=inputs["created_utc"])


def cmd_init(a) -> None:
    spec = ScenarioSpec(**json.loads(a.spec))           # Main's own validation
    if not (P.DEMO_SEED_RANGE[0] <= spec.seed <= P.DEMO_SEED_RANGE[1]):
        sys.exit(f"seed {spec.seed}: choose a seed in {P.DEMO_SEED_RANGE[0]}–{P.DEMO_SEED_RANGE[1]} "
                 "(never a benchmark case)")
    pid = a.package_id or f"pkg-{secrets.token_hex(6)}"
    p = Path(a.inputs) if a.inputs else PRIVATE / f"{pid}.inputs.json"
    if p.exists():
        sys.exit(f"{p} exists; refusing to overwrite (its nonce is part of a published commitment)")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(encode({"package_id": pid, "display_label": a.label, "spec": json.loads(a.spec),
                          "nonce": secrets.token_hex(32), "created_utc": _now()}))
    print(f"wrote {p} (PRIVATE: contains the true scenario spec and the reveal nonce)")


def cmd_export(a) -> None:
    inputs = parse(Path(a.inputs).read_bytes())
    built = export(inputs)
    P.write(built, Path(a.out), include_reveal=not a.operator_only, replace=a.replace)
    print(json.dumps({"package": str(Path(a.out)), **built["roots"],
                      "commit_dirty": P.source_block()["commit_dirty"]}))


def cmd_verify(a) -> None:
    op, rv = P.read(Path(a.package))
    print(json.dumps(P.verify_files(op, rv)))


def cmd_examples(a) -> None:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for ex in EXAMPLES:
        built = export(ex)
        P.write(built, out / ex["package_id"], replace=True)
        P.verify_files(*P.read(out / ex["package_id"]))
        dec = json.loads(built["operator"]["decisions.json"])["data"]
        index.append({**built["roots"], "display_label": ex["display_label"], "inputs": ex,
                      "main_decision": dec["decision"]["kind"], "diagnosis_status": dec["diagnosis"]["status"]})
        print(f"{ex['package_id']}: {dec['diagnosis']['status']} -> decision {dec['decision']['kind']}")
    src = P.source_block()
    (out / "INDEX.json").write_bytes(encode({"schema_version": P.SCHEMA_VERSION, "producer": P.PRODUCER,
                                             "aquascope_commit": src["aquascope_commit"],
                                             "commit_dirty": src["commit_dirty"],
                                             "hydraulic_model": src["hydraulic_model"], "packages": index}))


LIBRARY_SEED_BASE = 8_000_001
SEV = {"low": 0.2, "medium": 0.5, "high": 0.8, "faint": 0.02}
CATEGORY_RULE = ("first match: event_class normal -> normal; Main's diagnosis or confirmation INSUFFICIENT_EVIDENCE -> "
                 "abstention; diagnosis AMBIGUOUS_DIAGNOSIS -> ambiguous; faint severity (0.02) at model mismatch 0.15 "
                 "-> difficult; otherwise straightforward")


def library_grid() -> list[dict]:
    """The Scenario Library's 98 demonstration scenarios (same keys and seeds as AquaScope 3D's earlier library)."""
    pipes = ["10", "11", "12", "21", "22", "31", "111", "112", "113", "121", "122"]
    items = [("abrupt_leak", p, s) for p in pipes for s in ("low", "medium", "high")]
    items += [("incipient_leak", p, "medium") for p in ("11", "22", "112", "122")]
    items += [(c, n, "medium") for c in ("sensor_bias", "sensor_drift", "sensor_noise", "sensor_stuck")
              for n in ("11", "13", "22", "31")]
    items += [("pump_disturbance", "9", s) for s in ("low", "medium", "high")]
    items += [("demand_anomaly", n, s) for n in ("11", "12", "13", "21", "22", "23", "31", "32") for s in ("low", "high")]
    items += [("valve_disturbance", p, s) for p in ("10", "11", "12", "111", "112", "121", "122") for s in ("low", "high")]
    items += [("normal", None, "none"), ("normal", None, "none")]
    items += [(c, loc, "faint") for c, loc in (("abrupt_leak", "11"), ("abrupt_leak", "31"), ("abrupt_leak", "122"),
              ("incipient_leak", "21"), ("sensor_drift", "13"), ("sensor_bias", "31"), ("demand_anomaly", "21"),
              ("valve_disturbance", "111"), ("pump_disturbance", "9"), ("normal", None))]
    out = []
    for i, (c, loc, s) in enumerate(items):
        key = f"{c.replace('_', '-')}-{loc or 'net'}-{s}" + (f"-{i}" if c == "normal" else "")
        spec = {"event_class": c, "seed": LIBRARY_SEED_BASE + i, "severity": SEV.get(s, 0.5),
                "mismatch": 0.15 if s == "faint" else 0.05, "pressure_noise": 0.1}
        if loc:
            spec["location"] = loc
        out.append({"key": key, "spec": spec, "severity_label": s})
    return out


def cmd_library(a) -> None:
    """Scenario Library for AquaScope 3D: one contract 2.0 package per scenario (reveal includes `remediation`),
    a canonical manifest and its SHA-256 (ROOT.txt, embedded in the 3D build)."""
    from aquascope.live.sessions import capabilities
    out = Path(a.out)
    (out / "packages").mkdir(parents=True, exist_ok=True)
    entries, now = [], _now()
    for it in library_grid():
        spec = ScenarioSpec(**it["spec"])
        r = P.run_pipeline(spec)
        pid = it["key"]
        built = P.package_from_pipeline(r, package_id=pid, display_label=f"Scenario Library: {pid}",
                                        nonce=secrets.token_hex(32), created_utc=now, with_remediation=True)
        P.write(built, out / "packages" / pid, replace=True)
        ds, cs = r["diagnosis"]["status"], r["confirmation"]["status"]
        cat = ("normal" if spec.event_class == "normal" else "abstention" if "INSUFFICIENT_EVIDENCE" in (ds, cs)
               else "ambiguous" if ds == "AMBIGUOUS_DIAGNOSIS" else "difficult" if it["severity_label"] == "faint"
               else "straightforward")
        sp = r["scenario"]["spec"]
        entries.append({"key": pid, "operator_root": built["roots"]["operator_root"],
                        "reveal_commitment": built["roots"]["reveal_commitment"],
                        "event_class": sp["event_class"], "location": sp["location"], "severity": sp["severity"],
                        "severity_label": it["severity_label"], "seed": sp["seed"], "mismatch": sp["mismatch"],
                        "category": cat, "diagnosis_status": ds, "confirmation_status": cs,
                        "decision": r["decision"]["kind"]})
        print(f"{pid}: {ds} / {cs} -> {r['decision']['kind']} [{cat}]", flush=True)
    cap = {k: v for k, v in capabilities().items() if k not in ("instance_id", "limits")}
    src = P.source_block()
    manifest = encode({"schema": "aquascope.library.manifest", "schema_version": P.SCHEMA_VERSION,
                       "producer": {"name": "aquascope-main/export_package.py library", "version": P.SCHEMA_VERSION},
                       "aquascope_commit": src["aquascope_commit"], "commit_dirty": src["commit_dirty"],
                       "hydraulic_model": src["hydraulic_model"], "classification": "demonstration",
                       "generated_utc": now, "category_rule": CATEGORY_RULE, "capabilities": cap,
                       "seed_range_min": LIBRARY_SEED_BASE, "scenarios": entries})
    (out / "manifest.json").write_bytes(manifest)
    (out / "ROOT.txt").write_bytes((P.sha256(manifest) + "\n").encode("ascii"))
    print(f"library: {len(entries)} packages, manifest {P.sha256(manifest)[:12]}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Export AquaScope Package Contract 2.0 scenario packages.")
    sp = ap.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("init")
    i.add_argument("--spec", required=True)
    i.add_argument("--label", required=True)
    i.add_argument("--package-id")
    i.add_argument("--inputs")
    e = sp.add_parser("export")
    e.add_argument("--inputs", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--replace", action="store_true")
    e.add_argument("--operator-only", action="store_true")
    v = sp.add_parser("verify")
    v.add_argument("--package", required=True)
    lb = sp.add_parser("library")
    lb.add_argument("--out", required=True)
    x = sp.add_parser("examples")
    x.add_argument("--out", default=str(BACKEND.parent / "docs" / "integration" / "examples"))
    a = ap.parse_args()
    try:
        {"init": cmd_init, "export": cmd_export, "verify": cmd_verify, "examples": cmd_examples,
         "library": cmd_library}[a.cmd](a)
    except Rejected as err:
        sys.exit(f"REJECTED: {err}")


if __name__ == "__main__":
    main()
