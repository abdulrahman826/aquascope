"""AquaScope engine service layer: the ONE implementation of the diagnosis → investigation → confirmation → plan →
decision → intervention → verification pipeline.

The REST routes (api.py, remediation/router.py), the package exporter (contract/package.py, scripts/export_package.py)
and the live session API (live/) all call these functions, so the three can never compute different answers.
Every function takes the scenario dict produced by simulation.run_scenario and returns JSON-safe data. None of them
holds the EPANET lock; callers serialise EPANET access (api.SIM_LOCK).

`choices` and `decision` (AquaScope Package Contract 2.0, R1) live here: Main owns every engineering decision; the
3D application only displays them.
"""
from __future__ import annotations

import json
import math
from typing import Optional

import numpy as np

from . import config as C
from .diagnosis import diagnose_scenario
from .investigation import recommend, simulate_measurement
from .remediation import config as R
from .remediation import confirmation as K
from .remediation.evaluate import TrueNetwork, _naive, _pipeline_confirmation, _rec_iv
from .remediation.explain import explain
from .remediation.rank import rank
from .remediation.simulate import Intervention, fault_from_spec, run
from .remediation.verify import verify as verify_on_true
from .simulation import ScenarioSpec, nominal

HYDRAULIC_KINDS = ("isolate_pipe", "restore_valve", "restore_pump")


# ------------------------------------------------------------------ JSON helpers
def plain(obj):
    """JSON-safe copy: numpy scalars/arrays become Python values; non-finite floats become null (JSON has no inf/NaN;
    rank.py uses -inf as a sort sentinel for "no trustworthy benefit")."""
    def conv(o):
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o).__name__)

    def finite(o):
        if isinstance(o, float):
            return o if math.isfinite(o) else None
        if isinstance(o, dict):
            return {k: finite(v) for k, v in o.items()}
        if isinstance(o, list):
            return [finite(v) for v in o]
        return o
    return finite(json.loads(json.dumps(obj, default=conv)))


# ------------------------------------------------------------------ observation
def telemetry(sc: dict) -> dict:
    """What the operator's instruments recorded, plus Core's nominal model at the same sensors."""
    nom = nominal()
    n = len(sc["telemetry"]["time"])
    return {"telemetry": sc["telemetry"], "units": sc["sensor_config"]["units"],
            "nominal_model": {"pressure": {s: nom["pressure"][s][:n].tolist() for s in C.PRESSURE_SENSORS},
                              "flow": {f: nom["flow"][f][:n].tolist() for f in C.FLOW_SENSORS}},
            "reference_period_s": sc["metadata"]["reference_period_s"]}


def nominal_full_state(n: int) -> dict:
    """Core's nominal (fault-free, no-mismatch) model for EVERY junction and link: a model output, not a measurement.
    The pump is link '9'. Flow sign: + = from the link's start node to its end node."""
    nom = nominal()
    return {"time_s": nom["time"][:n].tolist(),
            "pressure_m": {j: np.round(nom["pressure"][j][:n], 4).tolist() for j in C.JUNCTIONS},
            "flow_L_s": {l: np.round(nom["flow"][l][:n], 4).tolist() for l in nom["flow"]},
            "function": "aquascope.simulation.nominal()"}


# ------------------------------------------------------------------ diagnosis and investigation
def diagnosis(sc: dict, approach: Optional[str] = None) -> dict:
    return diagnose_scenario(sc, approach)


def investigation(sc: dict, d: dict) -> dict:
    """Measurement recommendation for the diagnosis `d` (cached on the scenario for /measure and /confirm)."""
    rec = recommend(sc, d)
    sc["_last_recommendation"] = rec
    return rec | {"diagnosis_status": d["status"], "approach": d["approach"]}


def measurement(sc: dict, rec: dict, node: str) -> dict:
    """The simulated field reading at `node` (a virtual measurement of the hidden true network, with noise)."""
    return simulate_measurement(sc, rec, node)


# ------------------------------------------------------------------ confirmation and plan
def cd_dict(cd: K.ConfirmedDiagnosis, path: str) -> dict:
    return {"status": cd.status, "event_class": cd.event_class, "location": cd.location,
            "probability": cd.probability, "source": cd.source, "reason": cd.reason, "route": path,
            "parameters": dict(cd.parameters), "alternative_locations": list(cd.alternative_locations),
            "evidence": list(cd.evidence), "hydraulic_interventions_unlocked": cd.unlocks_hydraulic}


def confirm_auto(sc: dict, d: dict) -> tuple[K.ConfirmedDiagnosis, str]:
    cd, path, _ = _pipeline_confirmation(sc, d, cached_rec=sc.get("_last_recommendation"))
    sc["_remediation"] = {"confirmation": cd, "route": path}
    return cd, path


def confirmation_payload(cd: K.ConfirmedDiagnosis, path: str, d: dict) -> dict:
    return plain(cd_dict(cd, path) | {"diagnosis_status": d["status"], "label": R.SIMULATION_LABEL})


def plan(sc: dict, d: dict) -> dict:
    """Rank candidate interventions for the stored confirmation; returns the ranking (kept on the scenario)."""
    state = sc["_remediation"]
    r = rank(state["confirmation"], d, telemetry=sc["telemetry"])
    state["plan"] = r
    return r


def plan_payload(sc: dict) -> dict:
    state = sc["_remediation"]
    r = state["plan"]
    ranked = [{k: v for k, v in row.items() if k != "evaluation"} | (
        {"after": row["evaluation"]["after"], "constraint_checks": row["evaluation"]["constraint_checks"],
         "labels": row["evaluation"]["labels"], "warnings": row["evaluation"]["warnings"],
         "physical_valve_availability": row["evaluation"]["intervention"]["physical_valve_availability"]}
        if "evaluation" in row else {}) for row in r["ranked"]]
    return plain({"confirmation": cd_dict(state["confirmation"], state["route"]),
                  "candidates": r["candidates"], "ranked": ranked, "recommendation": r["recommendation"],
                  "hypothesis_fault": r.get("hypothesis_fault"), "notes": r.get("notes", []),
                  "benefit_threshold": r.get("benefit_threshold"), "preview_only": r.get("preview_only", False),
                  "explanation": explain(r), "disclaimer": r["disclaimer"],
                  "execution_status": R.NOT_EXECUTABLE})


# ------------------------------------------------------------------ R1: choices and the decision
CHOICE_TEXT = {
    "act_now": "Act immediately on the leading, unconfirmed diagnosis (no investigation, no gate)",
    "investigate": "Follow AquaScope's gated pipeline: investigate, confirm, then act only if it helps",
    "abstain": "Take no hydraulic action",
}


def choices(d: dict, r: dict) -> dict:
    """The three policies AquaScope compares (counterfactual evaluation, remediation.evaluate): Main computes them
    from operator-visible outputs only. Their outcomes on the true network are simulator truth (reveal only)."""
    iv = lambda x: {"kind": x.kind, "target": x.target}  # noqa: E731
    return {
        "act_now": {"policy": "naive_top1", "intervention_from": "aquascope.remediation.evaluate._naive(diagnosis)",
                    "intervention": iv(_naive(d)), "description": CHOICE_TEXT["act_now"]},
        "investigate": {"policy": "engine_pipeline", "intervention_from": "aquascope.remediation.evaluate._rec_iv(plan)",
                        "intervention": iv(_rec_iv(r)), "description": CHOICE_TEXT["investigate"]},
        "abstain": {"policy": "do_nothing", "intervention_from": "aquascope.remediation.simulate.Intervention()",
                    "intervention": iv(Intervention()), "description": CHOICE_TEXT["abstain"]},
    }


def decision(d: dict, cd: K.ConfirmedDiagnosis, r: dict, plan_view: dict) -> dict:
    """Main's single recommendation to the operator: act_now | investigate | abstain, derived ONLY from Main's own
    diagnosis, confirmation gate and ranking (no new thresholds). Mapping (docs/integration/AQUASCOPE_CONTRACT_2.0.md §7):

      plan recommends isolate/restore (gate unlocked, benefit above the configured minimum, constraints passed) -> act_now
      plan recommends investigate_first (insufficient evidence, or confident but unverified)                   -> investigate
      plan recommends none, diagnosed fault has no hydraulic action (sensor / demand)                          -> investigate
          (the field task Main lists: sensor maintenance, customer-side inspection)
      plan recommends none, no fault diagnosed                                                                  -> abstain
      plan recommends none, every simulated action fails constraints or helps too little                       -> abstain
    """
    rec = r["recommendation"]
    kind = rec["kind"]
    field_tasks = [c for c in plan_view["candidates"] if c.get("category") == "NON_HYDRAULIC"
                   and c.get("kind") != "continue_monitoring"]
    if kind in HYDRAULIC_KINDS:
        out, why = "act_now", ("The diagnosis was confirmed and a simulated intervention passed every configured "
                               "constraint with a benefit above the minimum.")
    elif kind == "investigate_first":
        out, why = "investigate", ("The evidence does not yet justify a hydraulic action. "
                                   + ("The diagnosis is confident but has not been confirmed."
                                      if cd.status == "CONFIDENT_BUT_UNVERIFIED" else
                                      "Competing explanations remain or the evidence is insufficient."))
    elif cd.event_class == "normal":
        out, why = "abstain", "No fault was diagnosed. Continue monitoring."
    elif cd.event_class and cd.event_class not in ("abrupt_leak", "incipient_leak", "valve_disturbance",
                                                   "pump_disturbance"):
        out, why = "investigate", (f"The diagnosed fault ({cd.event_class}) has no hydraulic corrective action in "
                                   "the model. A field task is recommended instead.")
    else:
        out, why = "abstain", ("No simulated intervention is both safe and beneficial enough; acting is not "
                               "recommended.")
    lead = d["hypotheses"][:3]
    return plain({
        "kind": out,
        "summary": why,
        "plan_recommendation": {"kind": kind, "target": rec.get("target"), "reason": rec.get("reason")},
        "field_tasks": [{"kind": c["kind"], "target": c.get("target"), "description": c.get("description")}
                        for c in field_tasks],
        "uncertainty": {
            "diagnosis_status": d["status"], "diagnosis_reason": d["reason"], "threshold": d.get("threshold"),
            "leading_hypotheses": [{"event_class": h["event_class"], "probability": h["probability"],
                                    "candidate_locations": h.get("candidate_locations", [])} for h in lead],
            "confirmation_status": cd.status, "confirmation_probability": cd.probability,
            "confirmed_event_class": cd.event_class, "confirmed_location": cd.location,
            "alternative_locations": list(cd.alternative_locations),
            "probability_type": d.get("probability_type"),
        },
        "rule": "aquascope.engine.decision (mapping of the plan recommendation; no new thresholds)",
    })


# ------------------------------------------------------------------ intervention outcome (after the decision)
def series(run_: dict) -> dict:
    """Day 3 onwards (48–96 h) of a pressure-driven remediation run, for display."""
    t = run_["time"]
    keep = slice(2 * C.STEPS_PER_DAY, None)
    P = np.array([run_["pressure"][j] for j in C.JUNCTIONS])
    return {"time_h": (t[keep] / 3600).tolist(), "min_pressure_m": P.min(0)[keep].round(3).tolist(),
            "mean_pressure_m": P.mean(0)[keep].round(3).tolist(),
            "leak_flow_L_s": np.round(run_["leak_flow"][keep], 3).tolist(),
            "tank_volume_m3": np.round(run_["tank_volume_m3"][keep], 1).tolist(),
            "junction_pressure_m": {j: np.round(run_["pressure"][j][keep], 3).tolist() for j in C.JUNCTIONS},
            "pipe_flow_L_s": {l: np.round(run_["flow"][l][keep], 3).tolist()
                              for l in C.PIPES + [C.PUMP_ID] if l in run_["flow"]},
            "units": {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "h", "volume": "m3"},
            "provenance": "pressure_driven_simulation_96h"}


def verify_recommended(sc: dict) -> dict:
    """The /verify route: the RECOMMENDED action on the hidden true network (simulator truth; reveal only)."""
    state = sc["_remediation"]
    spec = ScenarioSpec(**sc["spec"])
    r = state["plan"]
    rec = r["recommendation"]
    iv = Intervention(rec["kind"], rec["target"]) if rec["kind"] in HYDRAULIC_KINDS else Intervention()
    v = verify_on_true(r, spec)
    if not v.get("applicable"):
        # contract: a missing value is null, never absent (the consumer's schema requires every field)
        v = {"applicable": False, "action": {"kind": iv.kind, "target": iv.target}, "actual_verdict": None,
             "leak_stopped": None, "diagnosis_matched_truth": None, "before": None, "after": None,
             "after_without_intervention": None, "disclaimer": f"{R.SIMULATION_LABEL}. {R.NOT_EXECUTABLE}.", **v}
    out = None
    if v.get("applicable"):
        f = fault_from_spec(spec)
        kw = dict(mismatch=spec.mismatch, seed=spec.seed)
        without = run(f, Intervention(), **kw)
        out = {"without": series(without), "with": series(without if iv.kind == "none" else run(f, iv, **kw)),
               "intervention_time_h": R.DECISION_TIME / 3600}
    return plain(v | {"series": out})


def supported_interventions(plan_view: dict) -> list[dict]:
    """What the operator may approve: 'no action' plus every candidate Main ranked as ELIGIBLE (confirmation gate
    unlocked, not screened out, every configured simulation constraint passed). Locked or failing candidates are shown
    as information only and can never be approved: the confirmation gate is not bypassable from the client. To act on
    an unconfirmed diagnosis, a named operator must record an OPERATOR_CONFIRMED assertion first."""
    out = [{"kind": "none", "target": None}]
    for row in plan_view.get("ranked", []):
        if (row.get("kind") in HYDRAULIC_KINDS and row.get("eligible") is True
                and {"kind": row["kind"], "target": row["target"]} not in out):
            out.append({"kind": row["kind"], "target": row["target"]})
    return out


def _rnd(a, dp: int) -> list:
    return [round(float(x), dp) for x in a]


def remediation_entry(tn: TrueNetwork, iv: Intervention, *, operator_safe: bool) -> dict:
    """One intervention on the scenario's true network, in the contract's `remediation` run format (0–96 h
    pressure-driven model; series window 48–96 h; 3 dp, tank 1 dp): Main's outcome metric, metrics.evaluate and the
    series. operator_safe=True withholds what would name the true fault before the reveal: EPyT-Flow's derived leak
    links ("leak_pipe_<id>") and closed links that are not network pipes. The total leak outflow stays (observable)."""
    from .remediation.metrics import evaluate as metrics_evaluate
    keep = slice(2 * C.STEPS_PER_DAY, None)
    applicable, err = True, None
    try:
        w = tn.without if iv.kind == "none" else run(tn.fault, iv, **tn.kw)
    except ValueError as e:
        applicable, err, w = False, str(e), None
    entry = {"intervention": {"kind": iv.kind, "target": iv.target}, "applicable": applicable, "error": err,
             "outcome": plain(tn.outcome(iv)),
             "outcome_function": "aquascope.remediation.evaluate.TrueNetwork(spec).outcome"}
    if w is not None:
        flows = {l: v for l, v in w["flow"].items() if not (operator_safe and l.startswith("leak_pipe_"))}
        closed = [l for l in w["closed_links"] if not (operator_safe and l not in C.PIPES)]
        met = plain(metrics_evaluate({"with": w, "without": tn.without, "requested": tn.requested}))
        if operator_safe:      # metrics.evaluate also reports the run's true fault, seed and mismatch: truth
            for k in ("fault", "seed", "mismatch"):
                met.pop(k, None)
            met["intervention"]["closed_links"] = closed
        entry["metrics"] = met
        entry["metrics_function"] = "aquascope.remediation.metrics.evaluate"
        entry["series"] = {
            "time_h": (w["time"][keep] / 3600).tolist(),
            "pressure_m": {j: _rnd(w["pressure"][j][keep], 3) for j in C.JUNCTIONS},
            "flow_L_s": {l: _rnd(v[keep], 3) for l, v in flows.items()},
            "leak_flow_L_s": _rnd(w["leak_flow"][keep], 3),
            "tank_volume_m3": _rnd(w["tank_volume_m3"][keep], 1),
            "closed_links": closed,
            "derived_links": [] if operator_safe else [l for l in w["flow"] if l.startswith("leak_pipe_")],
            "pressure_driven": bool(w["pressure_driven"]),
            "source": "aquascope.remediation.simulate.run",
        }
    return plain(entry)


def remediation_section_data(tn: TrueNetwork, ivs: list[Intervention], *, operator_safe: bool) -> dict:
    out = {}
    for iv in ivs:
        out[f"{iv.kind}:{iv.target}"] = remediation_entry(tn, iv, operator_safe=operator_safe)
    return {"decision_time_h": R.DECISION_TIME / 3600, "horizon_h": R.HORIZON / 3600,
            "demand_model": "pressure-driven (EPANET PDA)", "timeline": "remediation_96h", "series_window_h": [48, 96],
            "series_rounding": "3 decimals; tank volume 1 decimal", "interventions": out}


def all_candidate_interventions(plan_view: dict, ch: dict) -> list[Intervention]:
    """For recorded packages: no action, every intervention an operator could approve (supported_interventions) and
    the three policies' actions (needed to replay the counterfactual comparison)."""
    seen, out = set(), []
    for k, t in ([(x["kind"], x["target"]) for x in supported_interventions(plan_view)]
                 + [(c["intervention"]["kind"], c["intervention"]["target"]) for c in ch.values()]):
        if (k, t) not in seen:
            seen.add((k, t))
            out.append(Intervention(k, t))
    return out


def intervention_outcome(sc: dict, iv: Intervention, tn: Optional[TrueNetwork] = None) -> dict:
    """Outcome of an APPROVED intervention on the scenario's true network, as the operator would observe it after
    acting: Main's own outcome metric (remediation.evaluate.TrueNetwork.outcome), metrics and the 48–96 h series of the
    action and of no action, in the contract's remediation run format (operator-safe: see remediation_entry).
    It never names the true fault; the ground truth is released only by the authorised reveal."""
    tn = tn or TrueNetwork(ScenarioSpec(**sc["spec"]))
    ivs = [iv] if iv.kind == "none" else [Intervention(), iv]
    rem = remediation_section_data(tn, ivs, operator_safe=True)
    o = rem["interventions"][f"{iv.kind}:{iv.target}"]["outcome"]
    if not o["applicable"]:
        verdict, text = "not_applicable", ("The approved action could not act on the network as it is (for example, "
                                           "the valve or pump was found to be operating normally).")
    elif iv.kind == "none":
        verdict, text = "no_action", "No action was taken; the network continues as it was."
    elif o["resolved"]:
        verdict, text = "resolved", "The simulated action resolved the problem within the configured criteria."
    else:
        verdict, text = "not_resolved", "The simulated action did NOT resolve the problem."
    if o["applicable"] and iv.kind != "none" and not o["actual_passed_constraints"]:
        text += " It also violated at least one configured service constraint."
    return plain({"intervention": {"kind": iv.kind, "target": iv.target}, "verdict": verdict, "summary": text,
                  "remediation": rem,
                  "label": "SIMULATED OUTCOME ON THE SCENARIO'S TRUE NETWORK — NOT AN OPERATIONAL RESULT"})


def counterfactual_outcomes(sc: dict, ch: dict, tn: Optional[TrueNetwork] = None) -> dict:
    """Simulator truth: each policy's action on the true network (remediation.evaluate.TrueNetwork.outcome)."""
    tn = tn or TrueNetwork(ScenarioSpec(**sc["spec"]))
    out = {}
    for name, c in ch.items():
        iv = Intervention(c["intervention"]["kind"], c["intervention"]["target"])
        out[name] = {"policy": c["policy"], "intervention_from": c["intervention_from"],
                     "intervention": c["intervention"], "outcome": plain(tn.outcome(iv))}
    return out
