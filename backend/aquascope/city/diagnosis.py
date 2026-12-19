"""Diagnosis of AquaScope City telemetry: physics + Random Forest + GNN+GRU, evidence fusion, confidence, evidence list and
the ACT-NOW / INVESTIGATE / ABSTAIN recommendation.

Confidence methodology (all fitted on the validation split, evaluated on the test split):
  1. every expert (physics A, Random Forest B, GNN+GRU D) returns a probability over the 12 classes and is temperature-scaled
     separately on validation (models.fit_T);
  2. the experts are fused by a product of experts (equal weights on log-probabilities), then re-normalised and temperature
     scaled once more on validation;
  3. the family probability is the sum of the subtype probabilities of the family; the confidence percentage reported for
     the diagnosis is that calibrated fused family probability. Disagreement is NOT folded into the percentage: it is a
     separate, explicit uncertainty state that blocks ACT-NOW.
The neural network is evidence only. It never triggers anything: the recommendation passes through the same gates as the
classical experts and every action needs operator confirmation.
"""
from __future__ import annotations

import json
import logging
import time
from functools import lru_cache

import numpy as np

from . import config as K, network as N, physics

from .features import extract, feature_names, sensor_lists
from .models import APPROACHES, apply_T, bundle, raw_probas

log = logging.getLogger("aquascope.city.diagnosis")

FUSION_PATH = K.CITY_ARTIFACTS / "fusion.json"
EXPERTS = ("physics", "random_forest", "gnn_gru")
FAMILY_OF = np.array([K.FAMILIES.index(K.CLASS_FAMILY[c]) for c in K.CLASSES])
ACTION_NOW, INVESTIGATE, ABSTAIN = "ACT-NOW", "INVESTIGATE", "ABSTAIN"
MIN_SENSOR_COVERAGE = 0.6      # fraction of sensors that must be reporting for any diagnosis


def family_probs(p: np.ndarray) -> np.ndarray:
    out = np.zeros(p.shape[:-1] + (len(K.FAMILIES),))
    for j, f in enumerate(FAMILY_OF):
        out[..., f] += p[..., j]
    return out


def poe(ps: list[np.ndarray]) -> np.ndarray:
    z = np.mean([np.log(p + 1e-9) for p in ps], axis=0)
    z = np.exp(z - z.max(-1, keepdims=True))
    return z / z.sum(-1, keepdims=True)


def fusion_config() -> dict:
    if FUSION_PATH.exists():
        return json.loads(FUSION_PATH.read_text())
    log.error("fusion.json is missing: diagnosing with UNCALIBRATED defaults (temperature 1.0, abstention 0.9); /health reports it")
    return {"temperature": 1.0, "abstention_threshold": 0.9, "experts": list(EXPERTS)}


@lru_cache(maxsize=1)
def _nn():
    try:
        from .nn import NeuralDiagnoser
        return NeuralDiagnoser("gnn_gru")
    except Exception as e:            # torch or checkpoint missing: reported as not_available, never silently ignored
        return f"{type(e).__name__}: {e}"


def expert_probas(feats: dict, telemetry: dict, use_nn: bool = True, end: int = K.N_SAMPLES) -> tuple[dict, dict, dict]:
    """Calibrated class probabilities per expert + provenance records + raw NN output."""
    b = bundle()
    row = {k: feats[k] for k in feature_names()}
    import pandas as pd
    df = pd.DataFrame([row])
    raw = raw_probas(b["rf"], b["stacker"], df, b["physics_params"])
    probs = {a: apply_T(raw[a], b["temperatures"][a])[0] for a in APPROACHES}
    prov = {a: {"id": a, "status": "executed"} for a in APPROACHES}
    nn_out = None
    if use_nn:
        m = _nn()
        if isinstance(m, str):
            prov["gnn_gru"] = {"id": "gnn_gru", "status": "not_available", "detail": m}
        else:
            nn_out = m.diagnose(telemetry, end=end)
            probs["gnn_gru"] = np.array([nn_out["scores"][c] for c in K.CLASSES])
            prov["gnn_gru"] = nn_out["model"]
    return probs, prov, nn_out


def fuse(probs: dict) -> np.ndarray:
    cfg = fusion_config()
    have = [probs[e] for e in cfg["experts"] if e in probs]
    return apply_T(poe(have)[None], cfg["temperature"])[0]


# ---------------------------------------------------------------- evidence (every item names its source)
def evidence_items(feats: dict, diag_phys: dict, nn_out: dict | None, family: str, subtype: str) -> list[dict]:
    ps, fs = sensor_lists()
    topo_node = {s["id"]: s["node"] for s in N.pressure_sensors()}
    topo_link = {s["id"]: s["link"] for s in N.flow_sensors()}
    items = []
    pres = sorted(ps, key=lambda s: -abs(feats[f"shift_{s}"]))[:3]
    for s in pres:
        v = feats[f"shift_{s}"]
        if abs(v) >= 0.3:
            items.append({"kind": "pressure_residual", "sensor": s, "node": topo_node[s], "value": round(v, 2), "unit": "m",
                          "text": f"Pressure at {s} (node {topo_node[s]}) is {abs(v):.1f} m {'below' if v < 0 else 'above'} the model "
                                  f"expectation (day-matched median over the last 24 h).", "source": f"features.shift_{s}"})
    flows = sorted(fs, key=lambda s: -abs(feats[f"fshift_{s}"]))[:2]
    for s in flows:
        v = feats[f"fshift_{s}"]
        if abs(v) >= 0.02:
            items.append({"kind": "flow_residual", "sensor": s, "link": topo_link[s], "value": round(100 * v, 1), "unit": "%",
                          "text": f"Flow at {s} (link {topo_link[s]}) deviates {100 * v:+.1f}% from the model.", "source": f"features.fshift_{s}"})
    if feats["miss_max"] > 0.05:
        s = max(ps + fs, key=lambda x: feats.get(f"miss_{x}", feats.get(f"fmiss_{x}", 0)))
        m = feats.get(f"miss_{s}", feats.get(f"fmiss_{s}", 0))
        items.append({"kind": "sensor_missing", "sensor": s, "value": round(100 * m, 1), "unit": "%",
                      "text": f"Sensor {s} is missing {100 * m:.0f}% of its readings; they are left missing, not filled.",
                      "source": f"features.miss_{s}"})
    if feats["stuck_max"] > 0.3 or feats["fstuck_max"] > 0.3:
        s = max(ps, key=lambda x: feats[f"stuck_{x}"]) if feats["stuck_max"] >= feats["fstuck_max"] else max(fs, key=lambda x: feats[f"fstuck_{x}"])
        items.append({"kind": "sensor_frozen", "sensor": s, "text": f"Sensor {s} repeats identical readings (frozen).",
                      "source": "features.stuck/fstuck"})
    if abs(feats["cons_shift_rel"]) > 0.02:
        items.append({"kind": "mass_balance", "value": round(100 * feats["cons_shift_rel"], 1), "unit": "%",
                      "text": f"Total supply (pumps + tanks) is {100 * feats['cons_shift_rel']:+.1f}% against the model.",
                      "source": "features.cons_shift_rel"})
    if min(feats["pump_on_frac_PU1"], feats["pump_on_frac_PU2"]) < 0.1:
        pid = "PU1" if feats["pump_on_frac_PU1"] < feats["pump_on_frac_PU2"] else "PU2"
        items.append({"kind": "pump_state", "link": pid, "text": f"Pump {pid} delivers no flow in the monitoring window.",
                      "source": f"features.pump_on_frac_{pid}"})
    best = diag_phys["location_fits"].get("leak" if "leak" in subtype else subtype, [])
    if best:
        items.append({"kind": "physics_fit", "value": round(best[0]["rss"], 1),
                      "text": f"Best {subtype.replace('_', ' ')} hypothesis ({best[0]['location']}) leaves a misfit of {best[0]['rss']:.1f} "
                              f"against {diag_phys['indicators']['null_misfit']:.1f} for no fault.", "source": "physics.location_fits"})
    if nn_out:
        for e in nn_out.get("evidence", [])[:2]:
            items.append({"kind": "neural_occlusion", "sensor": e["sensor"], "value": round(e["probability_drop"], 3),
                          "text": f"The GNN+GRU's probability of this class falls by {100 * e['probability_drop']:.1f} points if {e['sensor']} is removed.",
                          "source": "gnn_gru.occlusion"})
    return items[:7]


def location_candidates(diag_phys: dict, nn_out: dict | None, subtype: str) -> dict:
    fam = K.CLASS_FAMILY[subtype]
    if fam == "leak":
        fits = diag_phys["location_fits"]["leak"]
        ll = np.array([f["loglik"] for f in fits]); pp = np.exp(ll - ll.max()); pp /= pp.sum()
        score = {f["location"]: float(p) for f, p in zip(fits, pp)}
        # Ranking = physics posterior. On the validation split the product physics x GNN+GRU located leaks worse than physics alone
        # (docs/city/BENCHMARK_RESULTS.md), so the GNN+GRU pipe distribution is shown as a second opinion, not multiplied in.
        fused = dict(score)
        gscore = {c["pipe"]: c["score"] for c in nn_out["leak_candidates"]} if nn_out else {}
        order = sorted(fused, key=fused.get, reverse=True)
        top = order[0]
        near = [p for p in order[1:6] if N.hop_distance_pipes(top, p) <= 2]
        gnn_top = max(gscore, key=gscore.get) if gscore else None
        return {"kind": "pipe", "ranking": "physics posterior",
                "candidates": [{"id": p, "score": round(fused[p], 4), "physics_score": round(score[p], 4),
                                **({"gnn_gru_score": round(gscore.get(p, 0.0), 4)} if gscore else {})} for p in order[:5]],
                "top_probability": round(fused[top], 4), "neighbouring_candidates_within_2_hops": near,
                "gnn_gru_top": gnn_top, "gnn_gru_agrees": None if gnn_top is None else N.hop_distance_pipes(top, gnn_top) <= 2}
    if fam == "sensor":
        d = diag_phys["location_fits"]["sensor"][:3]
        return {"kind": "sensor", "candidates": [{"id": x["location"], "score": round(float(x["loglik"]), 2)} for x in d]}
    if fam == "pump":
        d = diag_phys["location_fits"][subtype][:2]
        return {"kind": "pump", "candidates": [{"id": x["location"], "score": round(float(x["loglik"]), 2)} for x in d]}
    d = diag_phys["location_fits"][subtype][:3]
    return {"kind": "zone" if subtype != "demand_local" else "junction",
            "candidates": [{"id": x["location"], "score": round(float(x["loglik"]), 2)} for x in d]}


def location_is_ambiguous(loc: dict | None) -> bool:
    """A leak location is ambiguous when its probability is below 50% or a runner-up within two hops holds >30% of the top score
    (the Net1 pipe 112 vs 21 failure: adjacent pipes cannot be told apart, so the answer must not be presented as certain)."""
    if not loc or loc["kind"] != "pipe":
        return False
    near = set(loc["neighbouring_candidates_within_2_hops"])
    top = loc["candidates"][0]["score"]
    runner = max((c["score"] for c in loc["candidates"][1:] if c["id"] in near), default=0.0)
    return bool(loc["top_probability"] < 0.5 or runner > 0.3 * top or loc.get("gnn_gru_agrees") is False)


def diagnose_telemetry(telemetry: dict, use_nn: bool = True, end: int = K.N_SAMPLES) -> dict:
    t0 = time.perf_counter()
    b = bundle()
    ps, fs = sensor_lists()
    x, feats = extract(telemetry, end)
    coverage = float(np.mean([np.isfinite(np.asarray([np.nan if v is None else v for v in telemetry[k][s]], float)[end - 12:end]).any()
                              for k, ids in (("pressure", ps), ("flow", fs)) for s in ids]))
    probs, prov, nn_out = expert_probas(feats, telemetry, use_nn, end)
    diag_phys = physics.diagnose(feats, b["physics_params"])
    p = fuse(probs)
    fam_p = family_probs(p)
    fi = int(fam_p.argmax()); family = K.FAMILIES[fi]
    sub_idx = [j for j in range(len(K.CLASSES)) if K.CLASS_FAMILY[K.CLASSES[j]] == family]
    sub = K.CLASSES[sub_idx[int(np.argmax(p[sub_idx]))]]
    conf = float(fam_p[fi])
    experts_top = {e: K.FAMILIES[int(family_probs(probs[e]).argmax())] for e in probs if e in fusion_config()["experts"]}
    agree = len(set(experts_top.values())) == 1
    models = [{"id": e, "provenance": prov.get(e), "family": experts_top[e], "family_confidence": round(float(family_probs(probs[e]).max()), 4),
               "subtype": K.CLASSES[int(probs[e].argmax())]} for e in experts_top]
    reasons, state = [], "confident"
    if coverage < MIN_SENSOR_COVERAGE:
        state, reasons = "insufficient_data", [f"only {100 * coverage:.0f}% of sensors are reporting"]
    elif not agree:
        state, reasons = "models_disagree", ["experts name different families: " + ", ".join(f"{k}={v}" for k, v in experts_top.items())]
    elif conf < fusion_config()["abstention_threshold"]:
        state, reasons = "low_confidence", [f"fused family confidence {100 * conf:.1f}% is below the validated threshold {100 * fusion_config()['abstention_threshold']:.0f}%"]
    loc = location_candidates(diag_phys, nn_out, sub) if family != "normal" else None
    alt = [{"family": K.FAMILIES[j], "probability": round(float(fam_p[j]), 4)} for j in np.argsort(-fam_p)[1:3] if fam_p[j] >= 0.02]
    if family == "normal":
        action = {"action": ABSTAIN if state != "confident" else "NO_ACTION", "reason": "No fault detected." if state == "confident" else "; ".join(reasons)}
        status = "normal" if state == "confident" else state
    else:
        status = "fault_detected" if state != "insufficient_data" else state
        ambiguous = location_is_ambiguous(loc)
        if state == "insufficient_data":
            action = {"action": ABSTAIN, "reason": "; ".join(reasons)}
        elif state != "confident":
            action = {"action": INVESTIGATE, "reason": "; ".join(reasons)}
        elif ambiguous:
            action = {"action": INVESTIGATE, "reason": "location is ambiguous between neighbouring pipes; take one more reading"}
        else:
            action = {"action": ACTION_NOW, "reason": "experts agree, calibrated confidence above the validated threshold, location resolved"}
        if family == "sensor":
            action["next_step"] = "Treat the readings of the named sensor as unreliable; verify the instrument before acting on the network."
    action["operator_confirmation_required"] = True
    return {
        "model_id": K.MODEL_ID, "contract_version": K.CONTRACT_VERSION, "status": status,
        "family": family, "subtype": sub if family != "normal" else "normal",
        "confidence": {"percent": round(100 * conf, 1), "method": "temperature-scaled product of experts (validation-calibrated)",
                       "family_probabilities": {f: round(float(fam_p[j]), 4) for j, f in enumerate(K.FAMILIES)}},
        "diagnosis_time": {"sample": end, "hours": end * K.REPORT_STEP / 3600},
        "uncertainty": {"state": state, "reasons": reasons, "sensor_coverage": round(coverage, 3), "experts_agree": agree},
        "location": loc, "alternatives": alt, "models": models,
        "evidence": evidence_items(feats, diag_phys, nn_out, family, sub) if family != "normal" else
        [{"kind": "residual_summary", "value": round(feats["shift_abs_mean"], 2), "unit": "m",
          "text": f"Mean absolute pressure residual {feats['shift_abs_mean']:.2f} m: within the normal range.", "source": "features.shift_abs_mean"}],
        "recommendation": action, "latency_ms": round(1000 * (time.perf_counter() - t0), 1),
    }
