#!/usr/bin/env python
"""
P1 Hydraulic Discrepancy Investigation.

Compares fault-free vs fault-injected EPANET runs at every timestep before
fault activation. Produces junction-level and sensor-level difference tables.

Usage (from backend/):
    python scripts/compare_hydraulics.py
    python scripts/compare_hydraulics.py --seed 3090 --location 31 --event_class abrupt_leak --severity 0.11
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import numpy as np
from aquascope.simulation import hydraulic_run, hydraulic_events, nominal, resolve
from aquascope.simulation import ScenarioSpec, severity_params
import aquascope.config as C


def compare(event_class: str, location: str, severity: float, seed: int, mismatch: float = 0.0) -> dict:
    """Run fault-free and fault-injected EPANET sims; return difference analysis."""
    spec = resolve(ScenarioSpec(
        event_class=event_class, seed=seed, severity=severity,
        mismatch=mismatch, location=location,
    ))
    params = severity_params(event_class, severity)
    events = hydraulic_events(event_class, location, spec.start_time, params)

    # Run A: no fault events (same mismatch + seed)
    run_a = hydraulic_run([], mismatch, mismatch_seed=seed)
    # Run B: with fault events (same mismatch + seed)
    run_b = hydraulic_run(events, mismatch, mismatch_seed=seed)
    # Run N: nominal() cached run (no events, no mismatch — used by diagnosis)
    run_n = nominal()

    times = run_a["time"]
    fault_start = spec.start_time  # seconds

    # Indices before fault activation
    pre_idx = times < fault_start

    results = {
        "spec": spec.model_dump(),
        "fault_start_s": int(fault_start),
        "n_timesteps_total": int(len(times)),
        "n_timesteps_pre_fault": int(pre_idx.sum()),
        "first_divergence_A_vs_B": None,
        "first_divergence_A_vs_N": None,
        "junctions": {},
        "sensors": {},
    }

    # Per-junction analysis
    max_abs_AvsB = 0.0
    max_abs_AvsN = 0.0
    for junc in C.JUNCTIONS:
        pa = run_a["pressure"][junc]
        pb = run_b["pressure"][junc]
        pn = run_n["pressure"][junc][:len(times)]

        diff_ab = pa[pre_idx] - pb[pre_idx]
        diff_an = pa[pre_idx] - pn[pre_idx]

        results["junctions"][junc] = {
            "max_abs_A_vs_B_m": float(np.max(np.abs(diff_ab))),
            "mean_abs_A_vs_B_m": float(np.mean(np.abs(diff_ab))),
            "max_abs_A_vs_N_m": float(np.max(np.abs(diff_an))),
            "mean_abs_A_vs_N_m": float(np.mean(np.abs(diff_an))),
            "A_vs_B_all_zero": bool(np.allclose(diff_ab, 0, atol=1e-6)),
            "A_vs_N_all_zero": bool(np.allclose(diff_an, 0, atol=1e-6)),
        }
        max_abs_AvsB = max(max_abs_AvsB, float(np.max(np.abs(diff_ab))))
        max_abs_AvsN = max(max_abs_AvsN, float(np.max(np.abs(diff_an))))

    results["global_max_abs_A_vs_B_m"] = max_abs_AvsB
    results["global_max_abs_A_vs_N_m"] = max_abs_AvsN

    # First divergence timestep A vs B
    pre_times = times[pre_idx]
    pre_indices = np.where(pre_idx)[0]
    for i, t in zip(pre_indices, pre_times):
        for junc in C.JUNCTIONS:
            pa = run_a["pressure"][junc]
            pb = run_b["pressure"][junc]
            if abs(pa[i] - pb[i]) > 1e-4:
                results["first_divergence_A_vs_B"] = {"time_s": int(t), "step_index": int(i), "junction": junc,
                                                        "diff_m": float(pa[i] - pb[i])}
                break
        if results["first_divergence_A_vs_B"]:
            break

    # First divergence timestep A vs N
    for i, t in zip(pre_indices, pre_times):
        for junc in C.JUNCTIONS:
            pa = run_a["pressure"][junc]
            pn = run_n["pressure"][junc][:len(times)]
            if abs(pa[i] - pn[i]) > 1e-4:
                results["first_divergence_A_vs_N"] = {"time_s": int(t), "step_index": int(i), "junction": junc,
                                                       "diff_m": float(pa[i] - pn[i])}
                break
        if results["first_divergence_A_vs_N"]:
            break

    # Sensor-level (4 pressure sensors only)
    for s in C.PRESSURE_SENSORS:
        pa = run_a["pressure"][s]
        pb = run_b["pressure"][s]
        pn = run_n["pressure"][s][:len(times)]
        diff_ab = pa[pre_idx] - pb[pre_idx]
        diff_an = pa[pre_idx] - pn[pre_idx]
        results["sensors"][s] = {
            "max_abs_A_vs_B_m": float(np.max(np.abs(diff_ab))),
            "mean_abs_A_vs_B_m": float(np.mean(np.abs(diff_ab))),
            "max_abs_A_vs_N_m": float(np.max(np.abs(diff_an))),
            "mean_abs_A_vs_N_m": float(np.mean(np.abs(diff_an))),
            "A_vs_B_all_zero": bool(np.allclose(diff_ab, 0, atol=1e-6)),
            "A_vs_N_all_zero": bool(np.allclose(diff_an, 0, atol=1e-6)),
        }

    # Config comparison
    results["config_comparison"] = {
        "run_A": {"events": [], "mismatch": mismatch, "mismatch_seed": seed},
        "run_B": {"events": [{"class": event_class, "location": location,
                               "start_s": spec.start_time, "params": params}],
                   "mismatch": mismatch, "mismatch_seed": seed},
        "run_N": {"events": [], "mismatch": 0.0, "mismatch_seed": 0,
                   "note": "nominal() cached — different mismatch_seed from A/B"},
    }

    return results


def print_report(r: dict) -> None:
    spec = r["spec"]
    print(f"\n{'='*60}")
    print(f"HYDRAULIC DISCREPANCY REPORT")
    print(f"{'='*60}")
    print(f"Scenario : {spec['event_class']} on {spec['location']}  severity={spec['severity']}  "
          f"mismatch={spec['mismatch']}  seed={spec['seed']}")
    print(f"Fault start: {r['fault_start_s']}s  |  Pre-fault steps: {r['n_timesteps_pre_fault']}")
    print()
    print(f"{'--- GLOBAL SUMMARY ':{'<'}50}")
    print(f"  max |A-B| before fault start : {r['global_max_abs_A_vs_B_m']:.6f} m  "
          f"(fault_free_same_params vs fault_injected_same_params)")
    print(f"  max |A-N| before fault start : {r['global_max_abs_A_vs_N_m']:.6f} m  "
          f"(fault_free_same_params vs nominal_diagnostic_twin)")
    if r["first_divergence_A_vs_B"]:
        d = r["first_divergence_A_vs_B"]
        print(f"\n  FIRST A vs B divergence: t={d['time_s']}s  step={d['step_index']}  "
              f"junction={d['junction']}  diff={d['diff_m']:.6f}m")
    else:
        print(f"\n  A vs B: NO DIVERGENCE before fault start (runs are identical)")
    if r["first_divergence_A_vs_N"]:
        d = r["first_divergence_A_vs_N"]
        print(f"  FIRST A vs N divergence: t={d['time_s']}s  step={d['step_index']}  "
              f"junction={d['junction']}  diff={d['diff_m']:.6f}m")
    else:
        print(f"  A vs N: NO DIVERGENCE before fault start")

    print(f"\n{'--- JUNCTION TABLE (pre-fault only) ':{'<'}50}")
    print(f"  {'junction':>8}  {'maxAB_m':>10}  {'meanAB_m':>10}  {'maxAN_m':>10}  {'meanAN_m':>10}")
    for junc, v in sorted(r["junctions"].items()):
        print(f"  {junc:>8}  {v['max_abs_A_vs_B_m']:>10.4f}  {v['mean_abs_A_vs_B_m']:>10.4f}  "
              f"{v['max_abs_A_vs_N_m']:>10.4f}  {v['mean_abs_A_vs_N_m']:>10.4f}")

    print(f"\n{'--- SENSOR TABLE (pre-fault only) ':{'<'}50}")
    print(f"  {'sensor':>8}  {'maxAB_m':>10}  {'meanAB_m':>10}  {'maxAN_m':>10}  {'meanAN_m':>10}")
    for s, v in sorted(r["sensors"].items()):
        print(f"  {s:>8}  {v['max_abs_A_vs_B_m']:>10.4f}  {v['mean_abs_A_vs_B_m']:>10.4f}  "
              f"{v['max_abs_A_vs_N_m']:>10.4f}  {v['mean_abs_A_vs_N_m']:>10.4f}")

    print(f"\n{'--- CONFIG COMPARISON ':{'<'}50}")
    cc = r["config_comparison"]
    print(f"  Run A (fault-free, matched params): {cc['run_A']}")
    print(f"  Run B (fault-injected):             {cc['run_B']}")
    print(f"  Run N (nominal diagnostic twin):    {cc['run_N']}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--event_class", default="abrupt_leak")
    parser.add_argument("--location", default="31")
    parser.add_argument("--severity", type=float, default=0.11)
    parser.add_argument("--seed", type=int, default=3090)
    parser.add_argument("--mismatch", type=float, default=0.0)
    args = parser.parse_args()
    r = compare(args.event_class, args.location, args.severity, args.seed, args.mismatch)
    print_report(r)
