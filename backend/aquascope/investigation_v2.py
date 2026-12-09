"""Investigation v2 (EXPERIMENTAL): choose one portable pressure reading by expected decision value.

States: the top-K physical states (investigation.physical_states via the pump-calibrated verification.calibrated_states)
plus a residual "something else" state with the remaining probability mass (not renormalised away).
Outcome model: y | s_k ~ N(mu_k(n), sd_k(n)^2) from investigation._predict (imported, unchanged); the residual state is a
wide Gaussian (declared sigma) centred on the mean state prediction.
Actions: act(k) or abstain, with declared utilities (+1 correct, -L_wrong wrong, -L_delay abstain).
EVSI(n) = E_y[max_a E[U | y]] - max_a E[U], by deterministic Gauss-Hermite quadrature (no RNG).
Rule: measure at argmax EVSI(n) - c(n) if EVSI > c there, else stop.

Expected information gain (entropy reduction) is reported per candidate as a separate diagnostic. It is NOT decision value
and is not used by the rule. The planner reads only the diagnosis and the telemetry, never the hidden simulator state.
Confirmation reuses the existing gate unchanged (remediation.confirmation.confirm_measurement) through an adapter.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from fastapi import APIRouter
from scipy.stats import norm

from . import config as C
from .evidence import ADVISORY, SIMULATED_NET1
from .features import residuals
from .investigation import MIN_SEPARATION, _predict, _start_estimate, simulate_measurement
from .remediation import config as R
from .remediation.verification import K_STATES, calibrated_states

CONFIG = json.loads(Path(__file__).with_name("investigation_v2_config.json").read_text())
EXPERIMENTAL = "Experimental method."


def _entropy(q: np.ndarray) -> float:
    q = q[q > 0]
    return float(-(q * np.log2(q)).sum())


def _gate_winner(y: float, top2: tuple[int, int], mu: np.ndarray, sd: np.ndarray, prior: np.ndarray,
                 n_kway: int) -> int | None:
    """Mirror of the existing confirmation checks for a reading y (planning only; the real gate decides later).
    Returns the state index the gate would confirm, or None."""
    a, b = top2
    s = float(np.sqrt((sd[a] ** 2 + sd[b] ** 2) / 2))
    if abs(mu[a] - mu[b]) / s < MIN_SEPARATION:
        return None
    la = norm.logpdf(y, mu[a], s) + np.log(max(prior[a], 1e-9))
    lb = norm.logpdf(y, mu[b], s) + np.log(max(prior[b], 1e-9))
    w, pw = (a, 1 / (1 + np.exp(np.clip(lb - la, -700, 700)))) if la >= lb else (b, 1 / (1 + np.exp(np.clip(la - lb, -700, 700))))
    if pw < R.CONFIRMATION_MIN_POSTERIOR or abs(y - mu[w]) / s > R.CONFIRMATION_MAX_Z:
        return None
    ll = norm.logpdf(y, mu[:n_kway], sd[:n_kway])            # equal-prior K-way check, as verification.kway_posterior
    post = np.exp(ll - ll.max()); post /= post.sum()
    return w if w < n_kway and post[w] >= R.CONFIRMATION_MIN_KWAY_POSTERIOR else None


def _node_value(mu, sd, p_all, U, cfg, n_kway) -> tuple[float, float]:
    """Preposterior value V(n) and expected information gain at one node. mu/sd/p_all include the residual last."""
    x, w = np.polynomial.hermite.hermgauss(cfg["quadrature_nodes"])
    w = w / np.sqrt(np.pi)
    K = len(p_all) - 1
    V = eig_post = 0.0
    for j in range(K + 1):
        if p_all[j] <= 0:
            continue
        for y, wi in zip(mu[j] + np.sqrt(2) * sd[j] * x, w):
            lik = p_all * norm.pdf(y, mu, sd)
            q = lik / lik.sum() if lik.sum() > 0 else p_all
            eu = U @ q                                        # expected utility of act(0..K-1), abstain
            if cfg["gate_aware"]:
                top2 = tuple(int(i) for i in np.argsort(-q[:K])[:2])
                g = _gate_winner(y, top2, mu, sd, p_all, n_kway) if K >= 2 else None
                best = max(eu[-1], eu[g]) if g is not None else eu[-1]
            else:
                best = eu.max()
            V += p_all[j] * wi * best
            eig_post += p_all[j] * wi * _entropy(q)
    return V, _entropy(p_all) - eig_post


def plan(sc: dict, diag: dict, overrides: dict | None = None) -> dict:
    cfg = CONFIG | (overrides or {})
    K = int(cfg["K"])
    states = calibrated_states(sc, diag)[:max(K, K_STATES)]
    base = {"scenario_id": sc["scenario_id"], "status": "EXPERIMENTAL",
            "method": "expected decision value (EVSI) minus declared measurement cost, with a stop rule",
            "gate_aware": bool(cfg["gate_aware"]), "measurement_window": "last 2 h of record (4 readings averaged)",
            "assumptions": {k: cfg[k] for k in ("K", "L_wrong", "L_delay", "residual_sigma_m", "cost_table",
                                                "cost_to_utility", "cost_multiplier")},
            "limitations": [SIMULATED_NET1, ADVISORY, EXPERIMENTAL,
                            "Utilities and costs are declared assumptions in relative units, not real costs.",
                            "Expected information gain is a diagnostic only; the rule uses decision value.",
                            "Confirmation still requires the existing gate; a v2 recommendation unlocks nothing."]}
    if len(states) < 2:
        return base | {"recommended_node": None, "decision": "stop", "prior_action": "abstain", "states": [],
                       "candidates": [], "explanation": "Fewer than two physical explanations; nothing to discriminate."}
    pk = np.array([s["probability"] for s in states[:K]])
    p_all = np.append(pk, max(0.0, 1.0 - pk.sum()))
    Kp = len(pk)
    U = np.full((Kp + 1, Kp + 1), -cfg["L_wrong"])          # rows: act(0..Kp-1), abstain; cols: states + residual
    np.fill_diagonal(U[:Kp, :Kp], 1.0)
    U[Kp, :] = -cfg["L_delay"]
    if cfg["gate_aware"]:
        V0 = -cfg["L_delay"]                                   # unconfirmed act(k) is not available
    else:
        V0 = float((U @ p_all).max())
    prior_idx = int(np.argmax(U @ p_all))
    R_ = residuals(sc["telemetry"])
    start, ref = _start_estimate(diag), diag["features"]["ref_residual_level"]
    preds = [_predict(s, sc, R_, start, ref) for s in states]
    n_kway = min(K_STATES, len(states))
    cands = []
    for n in C.JUNCTIONS:
        mu_all = np.array([p[0][n] for p in preds])
        sd_all = np.array([p[1][n] for p in preds])
        mu = np.append(mu_all[:Kp], mu_all[:Kp].mean())
        sd = np.append(sd_all[:Kp], np.hypot(cfg["residual_sigma_m"], sd_all[:Kp].max()))
        if cfg["gate_aware"]:                                  # gate mirror needs the K-way states too
            mu_g, sd_g = np.append(mu_all, mu[-1]), np.append(sd_all, sd[-1])
            p_g = np.append(np.append(pk, np.zeros(len(states) - Kp)), p_all[-1])
            U_g = np.full((len(states) + 1, len(states) + 1), -cfg["L_wrong"])
            np.fill_diagonal(U_g[:len(states), :len(states)], 1.0)
            U_g[-1, :] = -cfg["L_delay"]
            V, eig = _node_value(mu_g, sd_g, p_g, U_g, cfg, n_kway)
        else:
            V, eig = _node_value(mu, sd, p_all, U, cfg, n_kway)
        monitored = n in C.PRESSURE_SENSORS
        cost_units = cfg["cost_table"]["co_located_gauge" if monitored else "unmonitored_junction"] * cfg["cost_multiplier"]
        cost = cost_units * cfg["cost_to_utility"]
        evsi = V - V0
        cands.append({"node": n, "monitored": monitored, "cost_units": cost_units, "cost_utility": round(cost, 4),
                      "evsi": round(evsi, 4), "net_value": round(evsi - cost, 4),
                      "expected_information_gain_bits_diagnostic_only": round(eig, 4),
                      "predicted_m": [round(float(v), 3) for v in mu_all], "uncertainty_m": [round(float(v), 3) for v in sd_all]})
    cands.sort(key=lambda c: -c["net_value"])
    best = cands[0]
    st_out = [{"rank": i + 1, "description": s["description"], "probability": round(float(s["probability"]), 4),
               "event_class": s["lead"]["event_class"], "location": s["lead"]["location"],
               "in_planner": i < Kp} for i, s in enumerate(states)]
    common = {"states": st_out, "residual_probability": round(float(p_all[-1]), 4), "prior_value": round(V0, 4),
              "candidates": cands}
    if best["evsi"] > best["cost_utility"]:
        return base | common | {"recommended_node": best["node"], "decision": "measure", "prior_action": None,
                                "explanation": f"Measure at junction {best['node']}: expected decision value "
                                               f"{best['evsi']:.3f} exceeds its declared cost {best['cost_utility']:.3f}."}
    if cfg["gate_aware"] or prior_idx == Kp:
        prior_action, why = "abstain", "abstain (escalate)"
    else:
        prior_action = f"act: {states[prior_idx]['description']}"
        why = prior_action + " - still subject to the confirmation gate, which an unconfirmed diagnosis does not pass"
    return base | common | {"recommended_node": None, "decision": "stop", "prior_action": prior_action,
                            "explanation": f"Stop: no reading is worth its declared cost (best {best['node']}: "
                                           f"value {best['evsi']:.3f} vs cost {best['cost_utility']:.3f}). Prior choice: {why}."}


def measure_and_confirm(sc: dict, diag: dict, p: dict) -> dict:
    """Take the simulated reading at the v2 node and run the EXISTING confirmation gate through an adapter that builds
    the two-hypothesis rec/meas shape it accepts (top two states by prior-weighted posterior after the reading)."""
    from .remediation.confirmation import confirm_measurement, from_diagnosis
    from .physics import fitted_params
    node = p["recommended_node"]
    cand = next(c for c in p["candidates"] if c["node"] == node)
    states = calibrated_states(sc, diag)[:len(cand["predicted_m"])]
    stub = {"hypotheses": [{"description": "a", "probability": 0.5, "event_class": None, "location": None}] * 2,
            "candidates": [{"node": node, "predicted_h1_m": 0.0, "predicted_h2_m": 0.0, "uncertainty_m": 1.0}]}
    y = simulate_measurement(sc, stub, node)["reading_m"]     # deterministic per (seed, node): same reading below
    mu, sd = np.array(cand["predicted_m"]), np.array(cand["uncertainty_m"])
    Kp = sum(s["in_planner"] for s in p["states"])
    pr = np.array([s["probability"] for s in p["states"][:Kp]])
    p_all = np.append(pr, p["residual_probability"])
    mu_r = np.append(mu[:Kp], mu[:Kp].mean())
    sd_r = np.append(sd[:Kp], np.hypot(p["assumptions"]["residual_sigma_m"], sd[:Kp].max()))
    lik = p_all * norm.pdf(y, mu_r, sd_r)
    q = lik / lik.sum() if lik.sum() > 0 else p_all
    out = {"node": node, "reading_m": y, "posterior": [round(float(v), 4) for v in q], "advisory_only": False}
    if Kp < 2 or int(np.argmax(q)) == Kp:   # reading fits no listed explanation best: advisory only
        return out | {"advisory_only": True, "confirmation": from_diagnosis(diag)}   # never unlocks
    a, b = (int(i) for i in np.argsort(-q[:Kp])[:2])
    s = float(np.sqrt((sd[a] ** 2 + sd[b] ** 2) / 2))
    hyps = [{"rank": r + 1, "description": states[i]["description"], "probability": float(pr[i]),
             "event_class": states[i]["lead"]["event_class"], "location": states[i]["lead"]["location"],
             "fitted_parameters": {k: round(float(v), 4) for k, v in
                                   fitted_params(states[i]["lead"]["event_class"], states[i]["lead"]["scale"]).items()}}
            for r, i in enumerate((a, b))]
    rec = {"hypotheses": hyps, "candidates": [{"node": node, "predicted_h1_m": round(float(mu[a]), 3),
                                               "predicted_h2_m": round(float(mu[b]), 3), "uncertainty_m": round(s, 3),
                                               "separation": round(abs(mu[a] - mu[b]) / s, 2)}]}
    meas = simulate_measurement(sc, rec, node)
    faithful = (meas["reading_m"] == y and meas["resolved_event_class"] == hyps[0]["event_class"]
                and meas["resolved_location"] == hyps[0]["location"])
    if not faithful:      # the two-hypothesis shape cannot represent this case: advisory only, never confirms
        return out | {"advisory_only": True, "confirmation": from_diagnosis(diag), "measurement": meas}
    return out | {"measurement": meas, "confirmation": confirm_measurement(sc, diag, rec, meas)}


router = APIRouter()


@router.post("/api/investigation/{sid}/v2")
def investigation_v2(sid: str):
    from .api import SIM_LOCK, _get, diagnose_scenario
    sc = _get(sid)
    with SIM_LOCK:
        d = diagnose_scenario(sc)
        # serve the variant selected on validation (A5g, gate-aware); the as-defined A5 failed the gate
        return plan(sc, d, {"gate_aware": True}) | {"variant": "A5g (gate-aware, selected on validation)",
                                                    "diagnosis_status": d["status"], "approach": d["approach"]}


RESULTS_PATH = Path(__file__).resolve().parent.parent / "data" / "investigation_v2" / "investigation_v2_eval.json"
_RESULT_SYSTEMS = ["A0", "A1", "A2", "A3", "A4", "A5", "A5g", "oracle"]


@router.get("/api/investigation_v2/results")
def investigation_v2_results():
    """Stored held-out evaluation of v2 vs baselines (read-only; produced by eval_investigation_v2.py)."""
    from fastapi import HTTPException
    if not RESULTS_PATH.exists():
        raise HTTPException(404, "investigation v2 evaluation results not found; run python -m aquascope.eval_investigation_v2 fresh_test")
    r = json.loads(RESULTS_PATH.read_text())
    keep = ("resolved_rate", "wrong_location_or_class_action_rate", "ineffective_or_harmful_rate", "measurement_rate",
            "mean_measurement_cost", "wrong_confirmation_rate")
    out = {"split": r["split"], "status": r["status"], "disclaimer": r["disclaimer"], "bootstrap": r["bootstrap"],
           "cost_table": r["config"]["cost_table"], "assumptions": {k: r["config"][k] for k in ("K", "L_wrong", "L_delay")},
           "by_gauge_noise": {}}
    for g, e in r["by_gauge_noise"].items():
        out["by_gauge_noise"][g] = {
            "n_scenarios": e["n_scenarios"], "n_errors": e["n_errors"],
            "systems": {s: {k: e["systems"][s][k] for k in keep} for s in _RESULT_SYSTEMS if s in e["systems"]},
            "sensitivity": {s: e["systems"][s]["resolved_rate"] for s in e["systems"] if "|" in s and s.startswith("A5g")},
            "gate_A5g": e["gates"]["A5g"]}
    return out
