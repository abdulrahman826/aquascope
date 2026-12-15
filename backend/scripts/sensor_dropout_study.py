"""Sensor dropout / missing / invalid / stale telemetry study (engineering validation, not a model change).

For every fresh-test scenario (seeds 1,000,001+, never used in training or tuning) the telemetry the operator would
receive is perturbed, then the unchanged production pipeline runs: diagnosis -> confirmation (investigation /
verification) -> rank -> chosen action, scored on the hidden TRUE simulated network with remediation.evaluate's own
TrueNetwork.outcome. Readings are never invented: a perturbation only removes, nulls, corrupts or freezes values.
The hidden state (used for virtual field readings at junctions) is left untouched.

  python scripts/sensor_dropout_study.py <out.json> [per_cell] [workers]

per_cell defaults to 20 (the full 600-scenario fresh-test design).
"""
from __future__ import annotations

import copy
import json
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))
warnings.filterwarnings("ignore")

from aquascope import config as C  # noqa: E402
from aquascope.diagnosis import diagnose_scenario  # noqa: E402
from aquascope.remediation.evaluate import TrueNetwork, _pipeline_confirmation, _rec_iv, _spec, fresh_test_rows  # noqa: E402
from aquascope.remediation.rank import rank  # noqa: E402
from aquascope.remediation.config import HYDRAULIC_UNLOCK_STATUSES  # noqa: E402
from aquascope.simulation import run_scenario, under_artifact_hydraulic_model  # noqa: E402

DAY3 = 2 * C.STEPS_PER_DAY + 12           # index of 54 h, inside every scenario's post-event window


def _drop(kind, *ids):
    return lambda t: [t[kind].pop(i) for i in ids]


def _null(kind, sid, sl, val=None):
    def f(t):
        t[kind][sid][sl] = [val] * len(t[kind][sid][sl])
    return f


def _hold(kind, sid, i0):
    def f(t):
        t[kind][sid][i0:] = [t[kind][sid][i0 - 1]] * len(t[kind][sid][i0:])
    return f


CONDITIONS = {
    "baseline": lambda t: None,
    # dropout: a configured sensor is unavailable (key absent)
    "drop_pressure_11": _drop("pressure", "11"), "drop_pressure_13": _drop("pressure", "13"),
    "drop_pressure_22": _drop("pressure", "22"), "drop_pressure_31": _drop("pressure", "31"),
    "drop_flow_9": _drop("flow", "9"), "drop_flow_110": _drop("flow", "110"),
    "drop_pressure_11_31": _drop("pressure", "11", "31"),
    "drop_pressure_22_flow_9": lambda t: (t["pressure"].pop("22"), t["flow"].pop("9")),
    "drop_all_pressure": lambda t: t["pressure"].clear(), "drop_all_flow": lambda t: t["flow"].clear(),
    # missing observations inside an otherwise available series (JSON null)
    "missing_1_sample_pressure_13": _null("pressure", "13", slice(DAY3, DAY3 + 1)),
    "missing_6h_pressure_22": _null("pressure", "22", slice(DAY3, DAY3 + 12)),
    "missing_6h_flow_9": _null("flow", "9", slice(DAY3, DAY3 + 12)),
    # invalid observations
    "invalid_nan_pressure_31": _null("pressure", "31", slice(DAY3, DAY3 + 1), float("nan")),
    "invalid_inf_flow_110": _null("flow", "110", slice(DAY3, DAY3 + 1), float("inf")),
    "invalid_sentinel_-9999_pressure_22": _null("pressure", "22", slice(DAY3, DAY3 + 1), -9999.0),
    # stale observations
    "stale_hold_pressure_22_from_54h": _hold("pressure", "22", DAY3),
    "stale_hold_flow_9_from_54h": _hold("flow", "9", DAY3),
    "stale_time_axis_shifted_1_day": lambda t: t.__setitem__("time", [x + C.DAY for x in t["time"]]),
    "stale_truncated_at_66h": lambda t: [v.__setitem__(slice(132, None), []) for k in ("pressure", "flow")
                                         for v in t[k].values()] + [t.__setitem__("time", t["time"][:132])],
}


def _one(row: dict) -> list[dict]:
    spec = _spec(row)
    sc0 = run_scenario(spec)
    tn = TrueNetwork(spec)
    out = []
    for name, mutate in CONDITIONS.items():
        sc = copy.deepcopy(sc0)
        mutate(sc["telemetry"])
        r = {"condition": name, "scenario_id": row["scenario_id"], "true_class": spec.event_class,
             "true_location": spec.location, "mismatch": spec.mismatch, "hydraulic": tn.hydraulic}
        try:
            d = diagnose_scenario(sc)
            cd, path, _ = _pipeline_confirmation(sc, d)
            iv = _rec_iv(rank(cd, d, telemetry=sc["telemetry"]))
            o = tn.outcome(iv)
            top = d["hypotheses"][0]
            r.update(refused=False, status=d["status"], top_class=top["event_class"], top_p=top["probability"],
                     top_loc=(top["candidate_locations"] or [None])[0], confirmation=cd.status, path=path,
                     # same definition as evaluate.aggregate's investigation_confirmations
                     confirmed_correct=bool(cd.status in HYDRAULIC_UNLOCK_STATUSES and
                                            C.CLASS_FAMILY.get(cd.event_class) == C.CLASS_FAMILY[spec.event_class]
                                            and cd.location == spec.location),
                     acted=o["acted"], resolved=o["resolved"], harmful=o["ineffective_or_harmful"],
                     action=f"{iv.kind}:{iv.target}")
        except ValueError as e:         # TelemetryError subclasses ValueError; pre-fix code raised plain ValueError
            r.update(refused=True, refusal=f"{type(e).__name__}: {str(e)[:160]}", acted=False, resolved=False,
                     harmful=False)
        out.append(r)
    return out


def _macro_f1(y, p) -> float:
    f = []
    for c in sorted(set(y)):
        tp = sum(a == c and b == c for a, b in zip(y, p))
        fp = sum(a != c and b == c for a, b in zip(y, p))
        fn = sum(a == c and b != c for a, b in zip(y, p))
        f.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return float(np.mean(f)) if f else None


def _ece(conf, correct, bins=10) -> float:
    conf, correct = np.asarray(conf), np.asarray(correct, dtype=float)
    e = 0.0
    for lo in np.linspace(0, 1, bins, endpoint=False):
        m = (conf > lo) & (conf <= lo + 1 / bins)
        if m.any():
            e += m.mean() * abs(conf[m].mean() - correct[m].mean())
    return float(e)


def summarise(rows: list[dict]) -> dict:
    res = {}
    for name in CONDITIONS:
        g = [r for r in rows if r["condition"] == name]
        ok = [r for r in g if not r["refused"]]
        hyd = [r for r in g if r["hydraulic"]]
        s = {"n": len(g), "refused": len(g) - len(ok),
             "refusal_messages": sorted({r["refusal"].split(" at sensors")[0] for r in g if r["refused"]})[:3]}
        if ok:
            y, p = [r["true_class"] for r in ok], [r["top_class"] for r in ok]
            correct = [a == b for a, b in zip(y, p)]
            conf = [r for r in ok if r["status"] == "CONFIDENT"]
            loc = [r for r in ok if r["true_class"] in C.LEAK_CLASSES | {"valve_disturbance"} and r["top_class"] == r["true_class"]]
            abnormal = [r for r in ok if r["true_class"] != "normal"]
            s.update({
                "accuracy_top1": float(np.mean(correct)), "macro_f1_top1": _macro_f1(y, p),
                "ece_top1": _ece([r["top_p"] for r in ok], correct),
                "coverage_confident": len(conf) / len(g),
                "abstention_rate": 1 - len(conf) / len(ok),
                "selective_accuracy": float(np.mean([r["top_class"] == r["true_class"] for r in conf])) if conf else None,
                "status_counts": {k: sum(r["status"] == k for r in ok) for k in ("CONFIDENT", "AMBIGUOUS_DIAGNOSIS", "INSUFFICIENT_EVIDENCE")},
                "abnormal_reported_as_normal": sum(r["top_class"] == "normal" for r in abnormal),
                "top_class_counts": {k: sum(r["top_class"] == k for r in ok) for k in sorted(set(p))},
                "localisation_top1_when_class_correct": {"n": len(loc), "correct": sum(r["top_loc"] == r["true_location"] for r in loc)},
                "confirmation_counts": {k: sum(r["confirmation"] == k for r in ok) for k in sorted({r["confirmation"] for r in ok})},
                "investigation_confirmed_correct": sum(r["confirmed_correct"] for r in ok),
            })
        s["engine_hydraulic_faults"] = {"n": len(hyd), "intervention_rate": float(np.mean([r["acted"] for r in hyd])) if hyd else None,
                                        "resolved_rate": float(np.mean([bool(r["resolved"]) for r in hyd])) if hyd else None,
                                        "ineffective_or_harmful_rate": float(np.mean([r["harmful"] for r in hyd])) if hyd else None}
        nh = [r for r in g if not r["hydraulic"]]
        s["engine_non_hydraulic"] = {"n": len(nh), "interventions": int(sum(r["acted"] for r in nh))}
        res[name] = s
    return res


@under_artifact_hydraulic_model
def main(out: str, per_cell: int = 20, workers: int = 8) -> None:
    t0 = time.time()
    rows_in = [r for r in fresh_test_rows(per_cell=20)]
    if per_cell < 20:   # same design, first per_cell scenarios of every (class, mismatch) cell
        rows_in = [r for i, r in enumerate(rows_in) if i % 20 < per_cell]
    with ProcessPoolExecutor(workers) as ex:
        rows = [x for chunk in ex.map(_one, rows_in, chunksize=2) for x in chunk]
    res = {"design": "fresh_test (seeds 1,000,001+)", "n_scenarios": len(rows_in), "conditions": list(CONDITIONS),
           "runtime_s": round(time.time() - t0, 1), "results": summarise(rows),
           "disclaimer": "Simulated EPANET Net1 telemetry perturbed in software; not field data."}
    Path(out).write_text(json.dumps(res, indent=1, default=float))
    Path(out).with_suffix(".rows.json").write_text(json.dumps(rows, default=float))
    print(json.dumps({k: res[k] for k in ("n_scenarios", "runtime_s")}))


if __name__ == "__main__":
    main(sys.argv[1], *(int(a) for a in sys.argv[2:]))
