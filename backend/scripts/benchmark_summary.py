#!/usr/bin/env python
"""Summarise the frozen benchmark under both hydraulic models, from Main's committed result files only.

  python scripts/benchmark_summary.py [--out <file>]     (default: data/benchmarks/hydraulic_model_comparison.json)

Legacy (aquascope-hyd-1): data/artifacts/evaluation.json, data/remediation/fresh_test_evaluation.json (published).
Corrected (aquascope-hyd-2): data/benchmarks/hyd2/ (same frozen models; see data/benchmarks/hyd2/README.md).
Every figure is copied from those files; each source is listed with its SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = {
    "legacy_evaluation": ROOT / "data/artifacts/evaluation.json",
    "legacy_remediation": ROOT / "data/remediation/fresh_test_evaluation.json",
    "hyd2_evaluation": ROOT / "data/benchmarks/hyd2/evaluation.json",
    "hyd2_remediation": ROOT / "data/benchmarks/hyd2/remediation_fresh_test_evaluation.json",
    "hyd2_remediation_scenarios": ROOT / "data/benchmarks/hyd2/remediation_fresh_test_scenarios.csv",
    "hyd2_val_policy": ROOT / "data/benchmarks/hyd2/remediation_val_confirmation_policy.json",
}


def figures(ev: dict, rem: dict) -> dict:
    rf = ev["approaches"]["random_forest"]["overall"]
    loc = ev["localization"]["by_mismatch"]["all"]
    det = ev["detection"]
    inv = ev["investigation"]
    h = rem["hydraulic_fault_scenarios"]["all"]
    eng, nav = h["engine_pipeline"], h["naive_top1"]
    conf = rem["engine"]["investigation_confirmations"]
    return {
        "rf_macro_f1": rf["macro_f1"], "rf_ece": rf["ece"], "rf_coverage_at_threshold": rf["coverage_at_threshold"],
        "rf_selective_risk": rf["selective_risk"],
        "localisation_top1": loc["top1"], "localisation_top3": loc["top3"], "localisation_n": loc["n"],
        "event_detection_rate": det["event_detection_rate"], "false_alarms_per_day": det["false_alarms_per_day"],
        "measurement_resolves_truth": inv["accuracy_recommended_node"],
        "measurement_n": inv["n_with_recommendation_and_truth_in_pair"],
        "pipeline_n_hydraulic": eng["n"], "pipeline_intervention_rate": eng["intervention_rate"],
        "pipeline_resolved_rate": eng["resolved_rate"],
        "pipeline_ineffective_or_harmful_rate": eng["ineffective_or_harmful_rate"],
        "naive_ineffective_or_harmful_rate": nav["ineffective_or_harmful_rate"],
        "confirmations_n": conf["n"], "confirmations_correct": conf["correct_class_family_and_location"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/benchmarks/hydraulic_model_comparison.json"))
    a = ap.parse_args()
    load = lambda k: json.loads(SRC[k].read_text(encoding="utf-8"))  # noqa: E731
    legacy = figures(load("legacy_evaluation"), load("legacy_remediation"))
    hyd2 = figures(load("hyd2_evaluation"), load("hyd2_remediation"))
    sc = pd.read_csv(SRC["hyd2_remediation_scenarios"])
    wrong = sc[sc.confirmation_status.isin(["CONFIRMED_BY_INVESTIGATION"]) & sc.true_class.isin(
        ["abrupt_leak", "incipient_leak"]) & (sc.confirmed_location.astype(str) != sc.true_location.astype(str))]
    pairs = wrong.groupby(["true_location", "confirmed_location"]).size().reset_index(name="n")
    policy = load("hyd2_val_policy")
    out = {
        "schema": "aquascope.benchmark.hydraulic_model_comparison", "schema_version": "1.0.0",
        "note": ("The published benchmark was generated with the legacy hydraulic model aquascope-hyd-1, whose leak "
                 "split doubled the leaking pipe's length (docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md). The same frozen "
                 "models and policies, re-evaluated under the corrected model aquascope-hyd-2 by the same scripts."),
        "legacy_hyd1": legacy, "corrected_hyd2": hyd2,
        "corrected_wrong_leak_confirmations": [{"true_leak_pipe": str(int(r.true_location)),
                                                "confirmed_location": str(int(float(r.confirmed_location))),
                                                "n": int(r.n)} for r in pairs.itertuples()],
        "confirmation_policy_reselected_on_validation": {"selected": policy["selected"],
                                                         "validation": policy["validation"]},
        "sources": {k: {"path": str(p.relative_to(ROOT)).replace("\\", "/"),
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for k, p in SRC.items()},
    }
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("legacy_hyd1", "corrected_hyd2", "corrected_wrong_leak_confirmations")},
                     indent=1))


if __name__ == "__main__":
    main()
