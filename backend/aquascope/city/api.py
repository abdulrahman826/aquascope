"""AquaScope City API (contract city-1.0.0): network, sensors, scenarios, telemetry, live frames, diagnosis, evaluation.

Core computes; clients present. Operator endpoints never carry the fault class, location, onset or the clean hydraulic
state; the facilitator reveal is a privileged route (loopback + X-AquaScope-Reveal-Key, as for the Net1 live API).
Three clocks are kept apart and reported in every live frame: the EPANET hydraulic step (900 s), the telemetry sample
interval (900 s of simulated time) and the dashboard refresh (10 s of wall-clock time, revealing `steps_per_tick` samples).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import APIRouter, Header, HTTPException, Query

from . import config as K, network as N
from .detect import alert as detector_alert
from .features import END_MIN, TelemetryError
from .schemas import (LiveFrame, NetworkOut, ScenarioIn, ScenarioOut, SensorsOut, SessionIn, TelemetryOut)
from .sim import ScenarioSpec, nominal, run_scenario, sensor_status, valid_locations

log = logging.getLogger("aquascope.city")
router = APIRouter(prefix="/api/city", tags=["city"])
privileged = APIRouter(prefix="/api/privileged/city", tags=["city-privileged"])

SIM_LOCK = threading.Lock()                     # EPANET is not assumed thread-safe
_CACHE: "OrderedDict[str, dict]" = OrderedDict()
_SESSIONS: dict[str, dict] = {}
_ACTIVE: dict[str, Optional[str]] = {"session": None}
_now = time.monotonic                           # replaceable in tests
_utc = lambda: datetime.now(timezone.utc)
SPEC_DIR = K.CITY_SCENARIOS
PRESSURE_DEVIATION_M, FLOW_DEVIATION_REL = 1.5, 0.05


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _list(a) -> list:
    return [None if not np.isfinite(v) else round(float(v), 4) for v in np.asarray(a, float)]


def _scenario(sid: str) -> dict:
    if not sid.isalnum():
        raise HTTPException(404, f"scenario '{sid}' not found")
    if sid in _CACHE:
        _CACHE.move_to_end(sid)
        return _CACHE[sid]
    p = SPEC_DIR / f"{sid}.json"
    if not p.exists():
        raise HTTPException(404, f"scenario '{sid}' not found")
    meta = json.loads(p.read_text())
    with SIM_LOCK:
        sc = run_scenario(ScenarioSpec(**meta["spec"]))
    sc["created_utc"] = meta["created_utc"]
    _CACHE[sid] = sc
    while len(_CACHE) > 24:
        _CACHE.popitem(last=False)
    return sc


def _operator_view(sc: dict) -> dict:
    return {"scenario_id": sc["scenario_id"], "model_id": K.MODEL_ID, "contract_version": K.CONTRACT_VERSION,
            "created_utc": sc["created_utc"], "seed": sc["spec"]["seed"], "mismatch": sc["spec"]["mismatch"],
            "pressure_noise": sc["spec"]["pressure_noise"], "telemetry_ref": sc["telemetry_ref"],
            "sample_interval_s": K.REPORT_STEP, "samples": K.N_SAMPLES,
            "sensor_count": len(N.pressure_sensors()) + len(N.flow_sensors()), "units": _units()}


def _units() -> dict:
    return {"pressure": K.PRESSURE_UNIT, "flow": K.FLOW_UNIT, "length": "m", "elevation": "m", "diameter": "mm", "demand": "m3/h"}


def _telemetry(sc: dict, end: int) -> dict:
    t = sc["telemetry"]
    return {"time": np.asarray(t["time"])[:end], "pressure": {k: np.asarray(v)[:end] for k, v in t["pressure"].items()},
            "flow": {k: np.asarray(v)[:end] for k, v in t["flow"].items()}}


# ------------------------------------------------------------------ static
@router.get("/health")
def health():
    from .diagnosis import _nn
    ok_models = (K.CITY_ARTIFACTS / "models.joblib").exists()
    nn = _nn() if (K.CITY_ARTIFACTS / "nn" / "nn_meta.json").exists() else "checkpoint missing"
    return {"status": "ok" if ok_models else "degraded", "model_id": K.MODEL_ID, "contract_version": K.CONTRACT_VERSION,
            "network": N.summary()["counts"], "models_loaded": ok_models,
            "neural_model": "available" if not isinstance(nn, str) else f"not_available: {nn}",
            "clocks": {"hydraulic_step_s": K.HYD_STEP, "sample_interval_s": K.REPORT_STEP,
                       "dashboard_refresh_s": K.DASHBOARD_REFRESH_S},
            "evaluation_available": (K.CITY_ARTIFACTS / "evaluation_test.json").exists(),
            "data_source": "SIMULATED", "fusion_config": "file" if (K.CITY_ARTIFACTS / "fusion.json").exists() else "DEFAULTS (fusion.json missing)"}


@router.get("/network", response_model=NetworkOut, response_model_by_alias=True)
def network():
    topo = N.topology()
    ps = {s["node"]: s["id"] for s in N.pressure_sensors()}
    fs = {s["link"]: s["id"] for s in N.flow_sensors()}
    nodes = [{**{k: n[k] for k in ("id", "kind", "zone", "x", "y", "elevation_m")},
              **{k: n[k] for k in ("base_demand_cmh", "pattern", "min_level_m", "max_level_m", "diameter_m") if k in n},
              "pressure_sensor": ps.get(n["id"])} for n in topo["nodes"]]
    links = [{**{k: l[k] for k in ("id", "kind", "role", "zone", "from", "to", "length_m", "diameter_mm", "roughness_hw")},
              "flow_sensor": fs.get(l["id"])} for l in topo["links"]]
    return {"model_id": K.MODEL_ID, "contract_version": K.CONTRACT_VERSION, "summary": N.summary(), "units": _units(),
            "nodes": nodes, "links": links}


@router.get("/sensors", response_model=SensorsOut)
def sensors():
    cfg = N.sensors()
    out = []
    for s in cfg["pressure"] + cfg["flow"]:
        out.append({k: s.get(k) for k in ("id", "type", "node", "link", "role", "zone", "x", "y", "unit")})
    return {"model_id": K.MODEL_ID, "method": cfg["method"], "pressure_unit": cfg["pressure_unit"], "flow_unit": cfg["flow_unit"],
            "flow_sign": cfg["flow_sign"], "sensors": out}


@router.get("/fault-catalog")
def fault_catalog():
    """What the scenario controls may inject: families, subtypes and the valid locations (the catalogue is not truth)."""
    return {"families": {fam: [{"event_class": c, "locations": valid_locations(c)} for c in K.CLASSES if K.CLASS_FAMILY[c] == fam]
                         for fam in K.FAMILIES if fam != "normal"},
            "normal": {"event_class": "normal"}, "mismatch_levels": K.MISMATCH_LEVELS,
            "onset_window_s": [K.EVENT_START_MIN, K.EVENT_START_MAX]}


@router.get("/model")
def model_registry():
    meta = {}
    p = K.CITY_ARTIFACTS / "nn" / "nn_meta.json"
    if p.exists():
        m = json.loads(p.read_text())
        meta = {"version": m["version"], "input_schema": m["input_schema"], "hidden": m["hidden"], "variants": {
            k: {x: v[x] for x in ("params", "val_macro_f1", "temperature", "abstention_threshold", "train_seconds")}
            for k, v in m["variants"].items()}, "loss": m["loss"], "device": m["device"]}
    cm = json.loads((K.CITY_ARTIFACTS / "model_meta.json").read_text()) if (K.CITY_ARTIFACTS / "model_meta.json").exists() else {}
    fu = json.loads((K.CITY_ARTIFACTS / "fusion.json").read_text()) if (K.CITY_ARTIFACTS / "fusion.json").exists() else {}
    return {"model_id": K.MODEL_ID, "supported_network": K.MODEL_ID, "classes": K.CLASSES, "families": K.FAMILIES,
            "experts": {"physics": "signature-fit physics diagnosis on the EPANET digital twin",
                        "random_forest": "Random Forest on 171 residual features",
                        "hybrid": "logistic stacker over [RF, physics]", "gnn_gru": "GCN (spatial) + GRU (temporal), CPU inference"},
            "classical": {k: cm.get(k) for k in ("n_train", "n_val", "temperatures", "thresholds", "train_seconds")},
            "neural": meta, "fusion": fu, "execution": "CPU",
            "safety": "the neural model returns evidence only; every recommendation needs operator confirmation"}


@router.get("/evaluation")
def evaluation(split: str = Query("test", pattern="^(test|val)$")):
    p = K.CITY_ARTIFACTS / ("evaluation_test.json" if split == "test" else "evaluation_val.json")
    if not p.exists():
        raise HTTPException(404, f"evaluation for the {split} split has not been run")
    r = json.loads(p.read_text())
    r["scope_note"] = ("Synthetic benchmark on simulated EPANET data of the AquaScope City network (held-out scenarios and held-out "
                       "locations). It is not field performance and no real utility data was used.")
    return r


_BATTLEDIM_PATH = Path(__file__).parent.parent.parent / "data" / "battledim" / "battledim_results.json"


@router.get("/validation/battledim")
def battledim_validation():
    """Real-data validation against BattLeDIM 2020 (doi:10.5281/zenodo.4017659).
    Run scripts/battledim_validate.py to generate or refresh this file."""
    if not _BATTLEDIM_PATH.exists():
        raise HTTPException(404, "BattLeDIM results not found — run: python -m scripts.battledim_validate")
    return json.loads(_BATTLEDIM_PATH.read_text())


# ------------------------------------------------------------------ scenarios
@router.post("/scenarios", response_model=ScenarioOut)
def create_scenario(body: ScenarioIn):
    try:
        spec = ScenarioSpec(**body.model_dump())
    except Exception as e:
        raise HTTPException(422, str(e).split("\n", 1)[0])
    with SIM_LOCK:
        sc = run_scenario(spec)
    sc["created_utc"] = _iso(_utc())
    sid = sc["scenario_id"]
    SPEC_DIR.mkdir(parents=True, exist_ok=True)
    (SPEC_DIR / f"{sid}.json").write_text(json.dumps({"spec": sc["spec"], "created_utc": sc["created_utc"]}))
    _CACHE[sid] = sc
    return _operator_view(sc)


@router.get("/scenarios/{sid}", response_model=ScenarioOut)
def get_scenario(sid: str):
    return _operator_view(_scenario(sid))


@router.get("/scenarios/{sid}/telemetry", response_model=TelemetryOut)
def get_telemetry(sid: str, since: int = Query(0, ge=0), end: int = Query(K.N_SAMPLES, ge=1, le=K.N_SAMPLES)):
    sc = _scenario(sid)
    if since >= end:
        raise HTTPException(422, "since must be smaller than end")
    t = _telemetry(sc, end)
    return {"scenario_id": sid, "model_id": K.MODEL_ID, "telemetry_ref": sc["telemetry_ref"], "units": _units(), "since": since,
            "time_s": [int(x) for x in t["time"][since:]],
            "pressure": {k: _list(v[since:]) for k, v in t["pressure"].items()},
            "flow": {k: _list(v[since:]) for k, v in t["flow"].items()}, "status": sensor_status(t)}


def _diagnose(sc: dict, end: int) -> dict:
    from .diagnosis import diagnose_telemetry
    if not END_MIN <= end <= K.N_SAMPLES:
        raise HTTPException(422, f"a diagnosis needs at least sample {END_MIN} (54 h) and at most {K.N_SAMPLES}; got {end}")
    try:
        d = diagnose_telemetry(_telemetry(sc, end), end=end)
    except TelemetryError as e:
        raise HTTPException(422, str(e))
    d["scenario_id"] = sc["scenario_id"]
    return d


def _alerted(d: dict) -> dict:
    """R3: every diagnosis is traced to a persisted, de-duplicated alert (additive `alert` field). A persistence failure is reported in the
    response and logged; it never hides the diagnosis and is never silent."""
    from aquascope.ops import service as OPS
    done = time.time()
    try:
        d["alert"] = OPS.record_diagnosis(d, d["scenario_id"], data_source="SIMULATED", diag_done=done)
    except Exception:
        log.exception("alert persistence failed")
        d["alert"] = {"error": "alert_persistence_failed"}
    return d


@router.post("/scenarios/{sid}/diagnose")
def diagnose(sid: str, end: int = Query(K.N_SAMPLES)):
    return _alerted(_diagnose(_scenario(sid), end))


# ------------------------------------------------------------------ live
def _label(sample: int) -> str:
    s = sample * K.REPORT_STEP
    return f"Day {s // K.DAY + 1} · {s % K.DAY // 3600:02d}:{s % 3600 // 60:02d}"


def _cursor(sess: dict) -> tuple[int, int]:
    tick = int((_now() - sess["t0"]) // K.DASHBOARD_REFRESH_S)
    return tick, min(K.N_SAMPLES, sess["start"] + sess["steps"] * tick)


@router.post("/live/sessions")
def create_session(body: SessionIn):
    sc = _scenario(body.scenario_id)
    if _ACTIVE["session"] in _SESSIONS and not body.confirm_replace:
        raise HTTPException(409, "a live session is already running; resend with confirm_replace=true to replace it")
    sid = f"L{int(_now() * 1000) % 10**8:08d}{len(_SESSIONS) % 100:02d}"
    _SESSIONS.pop(_ACTIVE["session"], None)
    _SESSIONS[sid] = {"scenario": sc["scenario_id"], "t0": _now(), "wall0": _utc(), "start": body.start_sample, "steps": body.steps_per_tick}
    _ACTIVE["session"] = sid
    return {"session_id": sid, "scenario_id": sc["scenario_id"], "refresh_interval_s": K.DASHBOARD_REFRESH_S,
            "steps_per_tick": body.steps_per_tick, "sample_interval_s": K.REPORT_STEP, "start_sample": body.start_sample,
            "contract_version": K.CONTRACT_VERSION}


def _session(sid: str) -> dict:
    s = _SESSIONS.get(sid)
    if s is None:
        raise HTTPException(404, f"live session '{sid}' not found (it may have been replaced)")
    return s


def _frame(sid: str, since: Optional[int]) -> dict:
    sess = _session(sid)
    sc = _scenario(sess["scenario"])
    tick, cur = _cursor(sess)
    tel = _telemetry(sc, cur)                               # nothing after the cursor is ever read
    nom = nominal()
    status = sensor_status(tel)
    updated_sim = (cur - 1) * K.REPORT_STEP
    t_upd = sess["wall0"].timestamp() + tick * K.DASHBOARD_REFRESH_S
    wall = _iso(datetime.fromtimestamp(t_upd, timezone.utc))
    readings, dev_p, dev_f = [], 0, 0
    pv = []
    for s in N.pressure_sensors() + N.flow_sensors():
        kind = s["type"]
        arr = tel[kind][s["id"]]
        exp = (nom["pressure"][s["node"]] if kind == "pressure" else nom["flow"][s["link"]])[cur - 1]
        v = float(arr[-1]) if np.isfinite(arr[-1]) else None
        if v is not None:
            if kind == "pressure":
                pv.append(v); dev_p += abs(v - exp) > PRESSURE_DEVIATION_M
            else:
                dev_f += abs(v - exp) / max(abs(exp), 1.0) > FLOW_DEVIATION_REL
        readings.append({"id": s["id"], "type": kind, "node": s.get("node"), "link": s.get("link"), "zone": s["zone"], "x": s["x"],
                         "y": s["y"], "unit": s["unit"], "value": None if v is None else round(v, 3), "expected": round(float(exp), 3),
                         "status": status[s["id"]], "last_updated_sim_s": int(updated_sim), "last_updated_utc": wall})
    cons_ids = [s["id"] for s in N.flow_sensors() if s["role"] in ("pump_discharge", "tank_connection")]
    cv = [tel["flow"][i][-1] for i in cons_ids]
    supply = round(float(sum(cv)), 2) if all(np.isfinite(cv)) else None
    lo = max(0, since if since is not None else cur - K.STEPS_PER_DAY)
    lo = min(lo, cur)
    al = detector_alert(tel, cur) if cur >= K.STEPS_PER_DAY + 8 else {"active": False, "statistic": 0.0, "threshold": 0.0,
                                                                   "first_alert_sample": None, "first_alert_time_s": None}
    bad = sum(r["status"] != "ok" for r in readings)
    return {"session_id": sid, "contract_version": K.CONTRACT_VERSION, "model_id": K.MODEL_ID, "scenario_id": sc["scenario_id"],
            "tick": tick, "cursor": cur, "finished": cur >= K.N_SAMPLES, "simulated_time_s": int(updated_sim),
            "simulated_label": _label(cur - 1), "server_time_utc": _iso(_utc()), "data_source": "SIMULATED", "refresh_interval_s": K.DASHBOARD_REFRESH_S,
            "sample_interval_s": K.REPORT_STEP, "steps_per_tick": sess["steps"], "units": _units(), "sensors": readings,
            "series": {"since": lo, "time_s": [int(x) for x in tel["time"][lo:]],
                       "pressure": {k: _list(v[lo:]) for k, v in tel["pressure"].items()},
                       "flow": {k: _list(v[lo:]) for k, v in tel["flow"].items()},
                       "expected_pressure": {s["id"]: _list(nom["pressure"][s["node"]][lo:cur]) for s in N.pressure_sensors()},
                       "expected_flow": {s["id"]: _list(nom["flow"][s["link"]][lo:cur]) for s in N.flow_sensors()}},
            "summary": {"pressure_status": "deviating" if dev_p else "normal", "pressure_min_m": round(min(pv), 2) if pv else None,
                        "pressure_mean_m": round(float(np.mean(pv)), 2) if pv else None,
                        "flow_status": "deviating" if dev_f else "normal", "supply_total_L_s": supply,
                        "active_sensors": len(readings) - bad, "total_sensors": len(readings),
                        "active_alerts": int(al["active"]) + bad},
            "alert": al, "diagnosis_available": cur >= END_MIN, "diagnosis_available_from_sample": END_MIN}


@router.get("/live/sessions/{sid}/frame", response_model=LiveFrame)
def live_frame(sid: str, since: Optional[int] = Query(None, ge=0)):
    return _frame(sid, since)


@router.post("/live/sessions/{sid}/diagnose")
def live_diagnose(sid: str):
    sess = _session(sid)
    _, cur = _cursor(sess)
    if cur < END_MIN:
        raise HTTPException(409, f"diagnosis becomes available at simulated hour {END_MIN * K.REPORT_STEP // 3600}; the stream is at "
                                 f"hour {cur * K.REPORT_STEP // 3600}")
    return _alerted(_diagnose(_scenario(sess["scenario"]), cur))


@router.delete("/live/sessions/{sid}")
def end_session(sid: str):
    _session(sid)
    _SESSIONS.pop(sid, None)
    if _ACTIVE["session"] == sid:
        _ACTIVE["session"] = None
    return {"ended": sid}


# ------------------------------------------------------------------ facilitator
@privileged.post("/scenarios/{sid}/reveal")
def reveal(sid: str, x_aquascope_reveal_key: Optional[str] = Header(None)):
    from aquascope.live import security as SEC
    if not SEC.reveal_key_matches(x_aquascope_reveal_key):
        raise HTTPException(403, "facilitator key required")
    sc = _scenario(sid)
    return {"scenario_id": sid, "model_id": K.MODEL_ID, "ground_truth": sc["ground_truth"], "spec": sc["spec"],
            "hydraulic_model": sc["hidden_state"]["hydraulic_model"]}


def install(app) -> None:
    app.include_router(router)
    app.include_router(privileged)
