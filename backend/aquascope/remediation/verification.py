"""Verification measurement for CONFIDENT_BUT_UNVERIFIED diagnoses (fix for the M4 confirmation gap).

The existing active investigation only runs when a competing physical explanation has >= 5 % probability, so a
confident diagnosis could never be confirmed by measurement. Here the confident hypothesis H1 is tested against the
strongest PHYSICALLY DIFFERENT alternative H0 (however unlikely the model thinks it is), with EQUAL PRIORS: the reading
alone must discriminate. Predictions, separation score and the virtual reading reuse the existing investigation
module (read-only); its MIN_SEPARATION applies.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm

from .. import config as C
from ..features import residuals
from ..investigation import MIN_SEPARATION, _predict, _start_estimate, _state_key, physical_states, virtual_reading
from ..physics import REF_SEVERITY, fitted_params
from ..simulation import severity_params

K_STATES = 6      # leading physical states checked against every confirming reading


def calibrated_states(sc: dict, diag: dict) -> list[dict]:
    """Physical states of the diagnosis; pump hypotheses use the telemetry-calibrated speed instead of the physics fit
    (the physics fit under-estimates pump speed loss - M3/M4 finding)."""
    states = physical_states(diag)
    if any(st["lead"]["event_class"] == "pump_disturbance" for st in states):
        from .rank import estimate_pump_speed
        sp, _ = estimate_pump_speed(sc["telemetry"], _start_estimate(diag))
        if sp is not None:
            ref = severity_params("pump_disturbance", REF_SEVERITY)["speed"]
            for st in states:
                if st["lead"]["event_class"] == "pump_disturbance":
                    st["lead"] = dict(st["lead"], scale=max((1 - sp) / (1 - ref), 0.05))
    return states


_FAMILY_CLASS = {"leak": "abrupt_leak", "valve_disturbance": "valve_disturbance", "demand_anomaly": "demand_anomaly"}


def family_states(diag: dict, winner: tuple, have: set) -> list[dict]:
    """Every other location of the winner's fault family, at its own physics-fit magnitude.

    The K leading states hold at most three locations per family (investigation.candidate_hypotheses), so a location
    ranked lower by the telemetry fit was never weighed against the confirming reading. Under aquascope-hyd-2 that let
    a reading at junction 23 'confirm' a leak on pipe 21 when the truth was pipe 112 (rank 4-6), which predicts the same
    reading (docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md section 5)."""
    fam = winner[0] if isinstance(winner, tuple) and winner else None
    if fam not in _FAMILY_CLASS:
        return []
    phys = diag.get("physics", {})
    fits = phys.get("location_fits", {}).get(fam) or phys.get("localization", {}).get(fam, [])
    return [{"key": (fam, f["location"]),
             "lead": {"event_class": _FAMILY_CLASS[fam], "location": f["location"], "scale": f["scale"]}}
            for f in fits if (fam, f["location"]) not in have]


def _kway_predictions(sc: dict, diag: dict, winner: tuple) -> dict:
    """Predicted pressure (mu, sd per junction) for the K leading physical states plus every other location of the
    winner's fault family."""
    R = residuals(sc["telemetry"])
    start, ref_level = _start_estimate(diag), diag["features"]["ref_residual_level"]
    states = calibrated_states(sc, diag)[:K_STATES]
    states += family_states(diag, winner, {st["key"] for st in states})
    return {st["key"]: _predict(st, sc, R, start, ref_level) for st in states}


def _posterior(preds: dict, readings: list[tuple[str, float]]) -> dict:
    """Equal-prior posterior over the states given independent readings [(node, value), ...]."""
    keys = list(preds)
    v = np.array([sum(norm.logpdf(y, preds[k][0][n], preds[k][1][n]) for n, y in readings) for k in keys])
    post = np.exp(v - v.max()); post /= post.sum()
    return dict(zip(keys, post.tolist()))


def kway_posterior(sc: dict, diag: dict, node: str, reading: float, winner: tuple,
                   followup: bool = False) -> dict:
    """Equal-prior posterior of the confirmed state among the K leading physical states plus every other location of
    its fault family, given the reading at `node`. A neighbouring explanation that predicts the same reading splits the
    probability and blocks confirmation.

    followup=True adds a second reading (docs/audit/PIPE_112_CONFIRMATION_FIX.md, "Second separating reading"): at the
    junction that best separates the winner from its strongest rival after the first reading, if any junction reaches
    MIN_SEPARATION. The posterior then uses both readings; `followup` reports the second one and its z-score against
    the winner's prediction."""
    preds = _kway_predictions(sc, diag, winner)
    if winner not in preds:
        return {"n_states": len(preds), "winner_in_states": False, "posterior": 0.0, "single_posterior": 0.0,
                "followup": None}
    post = _posterior(preds, [(node, reading)])
    out = {"n_states": len(preds), "winner_in_states": True, "posterior": post[winner], "single_posterior": post[winner],
           "top_state_is_winner": max(post, key=post.get) == winner, "followup": None}
    if not followup or len(preds) < 2:
        return out
    rival = max((k for k in preds if k != winner), key=lambda k: post[k])
    (mw, sw), (mr, sr) = preds[winner], preds[rival]
    sep = {n: abs(mw[n] - mr[n]) / float(np.sqrt((sw[n] ** 2 + sr[n] ** 2) / 2)) for n in C.JUNCTIONS if n != node}
    n2 = max(sep, key=sep.get)
    if sep[n2] < MIN_SEPARATION:
        return out | {"followup": {"node": None, "rival": list(rival), "separation": round(sep[n2], 2)}}
    y2 = round(virtual_reading(sc, n2), 3)
    post2 = _posterior(preds, [(node, reading), (n2, y2)])
    return out | {"posterior": post2[winner], "top_state_is_winner": max(post2, key=post2.get) == winner,
                  "followup": {"node": n2, "reading_m": y2, "rival": list(rival), "separation": round(sep[n2], 2),
                               "predicted_winner_m": round(float(mw[n2]), 3), "predicted_rival_m": round(float(mr[n2]), 3),
                               "z_winner": round(float((y2 - mw[n2]) / sw[n2]), 2)}}


def verification_measurement(sc: dict, diag: dict) -> dict:
    states = calibrated_states(sc, diag)
    base = {"scenario_id": sc["scenario_id"], "method": "verification measurement, equal priors (pressure separation)",
            "min_separation": MIN_SEPARATION, "recommended_node": None, "hypotheses": [], "candidates": []}
    if len(states) < 2:
        return base | {"explanation": "no physically different alternative to test against"}
    h1, h0 = states[0], states[1]
    R = residuals(sc["telemetry"])
    start, ref_level = _start_estimate(diag), diag["features"]["ref_residual_level"]
    mu1, sd1 = _predict(h1, sc, R, start, ref_level)
    mu0, sd0 = _predict(h0, sc, R, start, ref_level)
    cands = []
    for n in C.JUNCTIONS:
        s = float(np.sqrt((sd1[n] ** 2 + sd0[n] ** 2) / 2))
        S = abs(mu1[n] - mu0[n]) / s
        cands.append({"node": n, "monitored": n in C.PRESSURE_SENSORS, "predicted_h1_m": round(mu1[n], 3),
                      "predicted_h2_m": round(mu0[n], 3), "difference_m": round(mu1[n] - mu0[n], 3),
                      "uncertainty_m": round(s, 3), "separation": round(S, 2),
                      "p_correct_single_reading": round(float(norm.cdf(S / 2)), 3)})
    cands.sort(key=lambda c: -c["separation"])
    hyps = [{"rank": i + 1, "description": h["description"], "probability": 0.5,          # equal priors
             "model_probability": round(float(h["probability"]), 4), "event_class": h["lead"]["event_class"],
             "location": h["lead"]["location"],
             "fitted_parameters": {k: round(float(v), 4) for k, v in
                                   fitted_params(h["lead"]["event_class"], h["lead"]["scale"]).items()}}
            for i, h in enumerate((h1, h0))]
    best = cands[0]
    if best["separation"] < MIN_SEPARATION:
        return base | {"hypotheses": hyps, "candidates": cands,
                       "explanation": f"no junction separates '{h1['description']}' from '{h0['description']}' by "
                                      f">= {MIN_SEPARATION} sigma (best {best['node']}: {best['separation']:.2f})"}
    return base | {"recommended_node": best["node"], "hypotheses": hyps, "candidates": cands,
                   "explanation": f"verify '{h1['description']}' against '{h0['description']}' with a reading at "
                                  f"junction {best['node']} ({best['separation']:.1f} sigma separation)"}
