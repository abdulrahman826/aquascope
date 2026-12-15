"""Evaluation of investigation v2 against baselines A0-A4 and the oracle (pre-registered: docs/audit/AQUASCOPE_EVALUATION_PLAN.md).

Every system ends in a ConfirmedDiagnosis -> existing ranking -> one intervention, whose outcome is simulated on the
scenario's hidden TRUE network (remediation.evaluate.TrueNetwork). Ground truth is read only here and by
investigation.simulate_measurement, never by a planner.

  A0 naive_top1      act on the unconfirmed top-1 diagnosis, no gate (existing baseline)
  A1 gate_only       no measurement; the gate never unlocks an unconfirmed diagnosis -> no hydraulic action
  A2 v1              existing engine pipeline (investigation or verification reading, existing gate)
  A3 random_node     v1's route and hypotheses, node drawn uniformly (seeded) from the junctions, always measures
  A4 max_spread      v1's route and hypotheses, node = max |predicted difference| (no uncertainty), always measures
  A5 / A5g           investigation v2 (as defined / gate-aware), adapter + existing gate
  oracle             correct action for the true fault if it passes constraints on the true network

  python -m aquascope.eval_investigation_v2 val            # variant selection (validation only)
  python -m aquascope.eval_investigation_v2 fresh_test     # held-out, run once with frozen config
  python -m aquascope.eval_investigation_v2 timing         # 20 validation scenarios, timing only
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import config as C
from . import investigation as INV
from . import investigation_v2 as V2
from .dataset import load
from .diagnosis import diagnose_scenario
from .evaluation import _truth_key
from .investigation import _state_key, recommend, simulate_measurement
from .remediation import confirmation as K
from .remediation.evaluate import (HYDRAULIC_TRUTHS, TrueNetwork, _naive, _oracle, _pipeline_confirmation, _rec_iv,
                                   _spec, fresh_test_rows)
from .remediation.rank import rank
from .remediation.simulate import Intervention
from .remediation.verification import verification_measurement
from .simulation import SimulationError, run_scenario, under_artifact_hydraulic_model

OUT_DIR = C.DATA_DIR / "investigation_v2"   # not ARTIFACT_DIR: the regression snapshot hashes every file there
OUT = OUT_DIR / "investigation_v2_eval.json"
BOOT = 1000
BOOT_SEED = 20261204
# planner configurations evaluated per scenario: (system name, overrides). "base" = declared config.
PLANNER_RUNS = [(f"{v}{tag}", {"gate_aware": v == "A5g", **ov})
                for v in ("A5", "A5g")
                for tag, ov in [("", {}), ("|K=2", {"K": 2}), ("|K=6", {"K": 6}),
                                ("|cost x0.5", {"cost_multiplier": 0.5}), ("|cost x2", {"cost_multiplier": 2.0})]]


def _cost(node) -> float:
    if node is None:
        return 0.0
    t = V2.CONFIG["cost_table"]
    return t["co_located_gauge"] if node in C.PRESSURE_SENSORS else t["unmonitored_junction"]


def _route(sc, d, cd):
    """v1's measurement route (the pair it would test), ignoring its separation threshold."""
    rec = recommend(sc, d)
    if rec["hypotheses"]:
        return rec
    if cd.status == "CONFIDENT_BUT_UNVERIFIED":
        ver = verification_measurement(sc, d)
        if ver["hypotheses"]:
            return ver
    return None


def _measured(sc, d, route, node):
    cd0 = K.from_diagnosis(d)
    m = simulate_measurement(sc, route, node)
    ci = K.confirm_measurement(sc, d, route, m)
    return ci if ci.status == "CONFIRMED_BY_INVESTIGATION" else cd0


def process(args) -> dict:
    row, noise = args
    INV.GAUGE_NOISE_M = noise     # sensitivity: module constant patched in this worker only (recorded in output)
    spec = _spec(row)
    base = {"scenario_id": row["scenario_id"], "true_class": row["label"], "true_location": spec.location,
            "mismatch": spec.mismatch, "hydraulic_truth": row["label"] in HYDRAULIC_TRUTHS}
    try:
        t0 = time.perf_counter()
        sc = run_scenario(spec)
        d = diagnose_scenario(sc)
        tn = TrueNetwork(spec)
        truth = _truth_key(sc["ground_truth"])
        correct_iv = _oracle_target(tn)
        ranked: dict = {}

        def act(cd) -> Intervention:
            if not cd.unlocks_hydraulic:     # the ranking makes no hydraulic action eligible without confirmation
                return Intervention()
            key = (cd.status, cd.event_class, cd.location, cd.parameters)
            if key not in ranked:
                ranked[key] = _rec_iv(rank(cd, d, telemetry=sc["telemetry"]))
            return ranked[key]

        out = {}

        def rec_sys(name, iv, node=None, cd=None, t=None):
            o = tn.outcome(iv)
            confirmed = cd is not None and cd.status == "CONFIRMED_BY_INVESTIGATION"
            out[name] = {"acted": o["acted"], "resolved": bool(o["resolved"]) if base["hydraulic_truth"] else None,
                         "ineffective_or_harmful": o["ineffective_or_harmful"],
                         "constraint_violation_when_acting": bool(o["acted"] and not o["actual_passed_constraints"]),
                         "wrong_location_or_class_action": bool(o["acted"] and (iv.kind, iv.target) != correct_iv),
                         "measured": node is not None, "node": node, "cost": _cost(node), "confirmed": confirmed,
                         "wrong_confirmation": bool(confirmed and _state_key({"event_class": cd.event_class,
                                                                              "location": cd.location}) != truth),
                         "planner_s": t}

        rec_sys("A0", _naive(d))
        rec_sys("A1", Intervention())
        cd2, _, raw = _pipeline_confirmation(sc, d)
        rec_sys("A2", act(cd2), raw.get("meas_node"), cd2)
        cd0 = K.from_diagnosis(d)
        route = _route(sc, d, cd0)
        if route is None:
            rec_sys("A3", Intervention()); rec_sys("A4", Intervention())
        else:
            rng = np.random.default_rng([spec.seed, 77])
            n3 = str(rng.choice(C.JUNCTIONS))
            n4 = max(route["candidates"], key=lambda c: abs(c["difference_m"]))["node"]
            for name, n in (("A3", n3), ("A4", n4)):
                cd = _measured(sc, d, route, n)
                rec_sys(name, act(cd), n, cd)
        for name, ov in PLANNER_RUNS:
            t = time.perf_counter()
            p = V2.plan(sc, d, ov)
            tp = time.perf_counter() - t
            if p["recommended_node"]:
                cd = V2.measure_and_confirm(sc, d, p)["confirmation"]
                rec_sys(name, act(cd), p["recommended_node"], cd, tp)
            else:
                rec_sys(name, Intervention(), None, None, tp)
        rec_sys("oracle", _oracle(tn))
        return {**base, "systems": out, "runtime_s": round(time.perf_counter() - t0, 2), "error": None}
    except (SimulationError, ValueError) as e:      # recorded, never dropped silently
        return {**base, "systems": {}, "error": f"{type(e).__name__}: {e}"}


def _oracle_target(tn) -> tuple:
    f = tn.fault
    if tn.leak:
        return ("isolate_pipe", f.location)
    if f.event_class == "valve_disturbance":
        return ("restore_valve", f.location)
    if f.event_class == "pump_disturbance":
        return ("restore_pump", C.PUMP_ID)
    return ("none", None)        # any hydraulic action on a non-hydraulic truth is wrong


# ------------------------------------------------------------------ metrics
METRICS = {  # name: (column, scenario filter, definition)
    "resolved_rate": ("resolved", "hydraulic", "fault resolved on the true network / hydraulic-truth scenarios"),
    "wrong_location_or_class_action_rate": ("wrong_location_or_class_action", "all",
                                            "hydraulic action whose (kind, target) differs from the true fault's / all scenarios"),
    "ineffective_or_harmful_rate": ("ineffective_or_harmful", "all", "action taken that did not resolve a hydraulic fault or broke a constraint / all scenarios"),
    "intervention_rate": ("acted", "all", "hydraulic action taken / all scenarios"),
    "measurement_rate": ("measured", "all", "one reading taken / all scenarios"),
    "mean_measurement_cost": ("cost", "all", "declared relative cost units per incident (co-located 1, unmonitored 2)"),
    "wrong_confirmation_rate": ("wrong_confirmation", "confirmed", "confirmed state differs from truth / confirmations"),
}


def _frame(results, system):
    rows = [dict(r, **r["systems"][system]) for r in results if not r["error"] and system in r["systems"]]
    df = pd.DataFrame(rows)
    df["stratum"] = df.true_class + "|" + df.mismatch.astype(str)
    return df


def _subset(df, filt):
    return df[df.hydraulic_truth] if filt == "hydraulic" else df[df.confirmed] if filt == "confirmed" else df


def _boot_idx(df, rng):
    return np.concatenate([rng.choice(g.index.values, len(g)) for _, g in df.groupby("stratum")])


def summarise(results, systems) -> dict:
    out = {}
    frames = {s: _frame(results, s) for s in systems}
    rng = np.random.default_rng(BOOT_SEED)
    idx = [_boot_idx(frames[systems[0]], rng) for _ in range(BOOT)]      # same resamples for every system (paired)
    for s in systems:
        df = frames[s]
        m = {}
        for name, (col, filt, definition) in METRICS.items():
            sub = _subset(df, filt)
            vals = sub[col].astype(float)
            boots = []
            for ix in idx:
                b = _subset(df.loc[ix], filt)[col].astype(float)
                if len(b):
                    boots.append(b.mean())
            m[name] = {"value": float(vals.mean()) if len(vals) else None,
                       "numerator": float(vals.sum()), "denominator": int(len(vals)),
                       "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))] if boots else None,
                       "definition": definition}
        m["by_mismatch_resolved_rate"] = {str(k): _rate(g[g.hydraulic_truth].resolved) for k, g in df.groupby("mismatch")}
        m["by_mismatch_wrong_action_rate"] = {str(k): _rate(g.wrong_location_or_class_action) for k, g in df.groupby("mismatch")}
        m["by_class_resolved_rate"] = {k: _rate(g.resolved) for k, g in df[df.hydraulic_truth].groupby("true_class")}
        if df.planner_s.notna().any():
            m["planner_latency_s"] = {"median": float(df.planner_s.median()), "p95": float(df.planner_s.quantile(0.95))}
        out[s] = m
    return out


def _rate(sr):
    sr = sr.astype(float)
    return {"value": float(sr.mean()) if len(sr) else None, "numerator": float(sr.sum()), "denominator": int(len(sr))}


def paired_diff(results, a, b, col, filt) -> dict:
    fa, fb = _frame(results, a), _frame(results, b)
    df = fa[["scenario_id", "stratum", "hydraulic_truth", col]].merge(
        fb[["scenario_id", col]], on="scenario_id", suffixes=("_a", "_b"))
    sub = df[df.hydraulic_truth] if filt == "hydraulic" else df
    diff = (sub[f"{col}_a"].astype(float) - sub[f"{col}_b"].astype(float))
    if diff.empty:
        return {"difference": None, "n": 0, "ci95": None, "definition": f"{a} - {b}, paired"}
    rng = np.random.default_rng(BOOT_SEED + 1)
    boots = [diff.loc[_boot_idx(sub, rng)].mean() for _ in range(BOOT)]
    return {"difference": float(diff.mean()), "n": int(len(diff)),
            "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))], "definition": f"{a} - {b}, paired"}


def gate(summary, results, cand, ref="A2") -> dict:
    s, r = summary[cand], summary[ref]
    wrong_ok = s["wrong_location_or_class_action_rate"]["value"] <= r["wrong_location_or_class_action_rate"]["value"]
    d = paired_diff(results, cand, ref, "resolved", "hydraulic")
    better = s["resolved_rate"]["value"] > r["resolved_rate"]["value"]
    cheaper_equal = d["ci95"] is not None and d["ci95"][0] <= 0 <= d["ci95"][1] and s["mean_measurement_cost"]["value"] < r["mean_measurement_cost"]["value"]
    return {"candidate": cand, "reference": ref, "wrong_action_not_higher": bool(wrong_ok),
            "resolved_higher": bool(better), "equal_resolved_and_cheaper": bool(cheaper_equal),
            "paired_resolved_difference": d, "passes_metric_part": bool(wrong_ok and (better or cheaper_equal)),
            "note": "Test-suite and regression-snapshot parts of the gate are checked separately (delivery report)."}


def _rows(split, n=None):
    if split == "fresh_test":
        rows = fresh_test_rows()
    else:
        data = load()
        rows = data[data.split == split].to_dict("records")
    return rows[::max(1, len(rows) // n)][:n] if n else rows   # timing: spread over classes


def _git():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=C.ROOT).stdout.strip()
    except OSError:
        return None


@under_artifact_hydraulic_model
def run(split: str, noise=(0.1,), workers: int = 6, n=None) -> dict:
    rows = _rows(split, n)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = {"split": split, "status": "EXPERIMENTAL", "commit": _git(), "working_tree": "uncommitted changes present",
           "config": V2.CONFIG, "planner_runs": [p[0] for p in PLANNER_RUNS],
           "dataset_md5": hashlib.md5((C.ARTIFACT_DIR / "dataset.csv").read_bytes()).hexdigest(),
           "bootstrap": {"resamples": BOOT, "seed": BOOT_SEED, "stratified_by": "true class x mismatch"},
           "disclaimer": "Simulated on EPANET Net1. Outcomes on the hidden true simulated network, not real-world validation.",
           "by_gauge_noise": {}}
    systems = ["A0", "A1", "A2", "A3", "A4"] + [p[0] for p in PLANNER_RUNS] + ["oracle"]
    for g in noise:
        t0 = time.time()
        with ProcessPoolExecutor(workers) as ex:
            results = list(ex.map(process, [(r, g) for r in rows], chunksize=2))
        ok = [r for r in results if not r["error"]]
        summ = summarise(ok, systems)
        entry = {"gauge_noise_m": g, "gauge_noise_mechanism": "investigation.GAUGE_NOISE_M patched inside the harness workers only",
                 "n_scenarios": len(results), "n_errors": len(results) - len(ok),
                 "errors": [r["error"] for r in results if r["error"]][:20], "runtime_s": round(time.time() - t0, 1),
                 "systems": summ, "gates": {c: gate(summ, ok, c) for c in ("A5", "A5g")}}
        res["by_gauge_noise"][str(g)] = entry
        pd.DataFrame([dict(scenario_id=r["scenario_id"], true_class=r["true_class"], mismatch=r["mismatch"], system=s, **v)
                      for r in ok for s, v in r["systems"].items()]).to_csv(
            OUT_DIR / f"investigation_v2_{split}_noise{g}_rows.csv", index=False)
    return res


if __name__ == "__main__":
    split = sys.argv[1] if len(sys.argv) > 1 else "val"
    if split == "timing":
        t = time.time()
        r = run("val", n=20)
        e = r["by_gauge_noise"]["0.1"]
        print(json.dumps({"n": e["n_scenarios"], "errors": e["n_errors"], "wall_s": round(time.time() - t, 1)}))
        sys.exit(0)
    if split not in ("val", "fresh_test"):
        raise SystemExit("split must be val, fresh_test or timing")
    noise = (0.1,) if split == "val" else (0.1, 0.05, 0.2)
    r = run(split, noise)
    path = OUT if split == "fresh_test" else OUT_DIR / "investigation_v2_val.json"
    path.write_text(json.dumps(r, indent=2, default=float))
    print(json.dumps({g: {"n": e["n_scenarios"], "errors": e["n_errors"], "runtime_s": e["runtime_s"]}
                      for g, e in r["by_gauge_noise"].items()}))
