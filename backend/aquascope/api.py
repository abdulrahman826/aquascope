"""AquaScope REST API (FastAPI)."""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config as C
from .diagnosis import EVAL_PATH, LABELS, diagnose_scenario, selected_approach
from .features import TelemetryError
from . import engine as E
from .models import APPROACHES, bundle
from .network import topology
from .simulation import ScenarioSpec, SimulationError, hydraulic_model, run_scenario, valid_locations

log = logging.getLogger("aquascope")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="AquaScope API", version="0.2.0",
              description="Evidence-driven water network diagnosis (EPyT-Flow / EPANET Net1 simulation)")
# Browser origins: Main's own Next.js UI (3000) and AquaScope 3D (Vite dev 5173, preview 4173). AquaScope 3D normally
# reaches Main through its same-origin dev/preview proxy; CORS is the fallback for a direct connection.
# CORS is registered after every other middleware (end of this module) so it is outermost and also covers 401/403/429 responses.
SIM_LOCK = threading.Lock()   # ponytail: one global EPANET lock; toolkit is not assumed thread-safe
_SCENARIOS: dict[str, dict] = {}
_EVAL = {"running": False, "error": None, "started": None}


# ------------------------------------------------------------------ errors
def _err(status: int, code: str, msg: str):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": msg}})


@app.exception_handler(HTTPException)
async def _http(_: Request, e: HTTPException):
    return _err(e.status_code, {404: "not_found", 422: "invalid_request", 409: "conflict", 403: "forbidden"}.get(e.status_code, "error"),
                str(e.detail))


@app.exception_handler(SimulationError)
async def _sim(_: Request, e: SimulationError):
    log.error("simulation error: %s", e)
    return _err(502, "simulation_failed", str(e))


@app.exception_handler(TelemetryError)
async def _tel(_: Request, e: TelemetryError):
    return _err(422, "invalid_telemetry", str(e))


@app.exception_handler(Exception)
async def _any(_: Request, e: Exception):
    log.exception("unhandled error")
    return _err(500, "internal_error", "Internal error; see server log.")


from fastapi.exceptions import RequestValidationError  # noqa: E402


@app.exception_handler(RequestValidationError)
async def _val(_: Request, e: RequestValidationError):
    msgs = "; ".join(f"{'.'.join(str(x) for x in er['loc'][1:])}: {er['msg']}" for er in e.errors())
    return _err(422, "invalid_request", msgs)


# ------------------------------------------------------------------ helpers
def _get(sid: str) -> dict:
    sc = _SCENARIOS.get(sid)
    if sc is None:
        p = C.SCENARIO_DIR / f"{sid}.json"
        if not p.exists() or "/" in sid or "\\" in sid or ".." in sid:
            raise HTTPException(404, f"scenario '{sid}' not found")
        sc = json.loads(p.read_text())
        _SCENARIOS[sid] = sc
    # The scenario id does not encode the hydraulic model (benchmark ids stay stable), so a cached scenario produced by
    # another model version (or by code that did not record it) is refused rather than silently mixed in.
    made_with = sc.get("hidden_state", {}).get("hydraulic_model")
    if made_with != hydraulic_model():
        _SCENARIOS.pop(sid, None)
        raise HTTPException(409, f"scenario '{sid}' was simulated with hydraulic model {made_with or 'unrecorded'}; "
                                 f"this server uses {hydraulic_model()}. Run the scenario again.")
    return sc


_SPEC_OPERATOR_KEYS = ("seed", "mismatch", "pressure_noise", "start_time")


def _redact_spec(spec: dict) -> dict:
    return {k: spec[k] for k in _SPEC_OPERATOR_KEYS if k in spec}


def _summary(sc: dict) -> dict:
    return {"scenario_id": sc["scenario_id"], "spec": _redact_spec(sc["spec"]), "network_id": sc["network_id"],
            "simulation_mode": sc["simulation_mode"], "created": sc.get("created"),
            "metadata": sc["metadata"], "model_mismatch": sc["model_mismatch"], "sensor_config": sc["sensor_config"]}


# ------------------------------------------------------------------ endpoints
@app.get("/api/health")
def health():
    try:
        b = bundle()
        models_ok, sel = True, selected_approach()
    except Exception as e:  # report, do not hide
        models_ok, sel = False, str(e)
    return {"status": "ok" if models_ok else "degraded", "simulation_mode": C.SIMULATION_MODE,
            "network": C.NETWORK_ID, "models_loaded": models_ok, "selected_approach": sel,
            "evaluation_available": EVAL_PATH.exists()}


@app.get("/api/network")
def network():
    return topology()


@app.get("/api/options")
def options():
    return {"classes": [{"id": c, "label": LABELS[c], "family": C.CLASS_FAMILY[c], "locations": valid_locations(c)}
                        for c in C.CLASSES],
            "mismatch_levels": C.MISMATCH_LEVELS, "approaches": APPROACHES,
            "event_start_range_s": [C.EVENT_START_MIN, C.EVENT_START_MAX], "report_step_s": C.REPORT_STEP}


@app.get("/api/scenarios")
def list_scenarios():
    items = []
    for p in sorted(C.SCENARIO_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:50]:
        sc = _SCENARIOS.get(p.stem) or json.loads(p.read_text())
        items.append(_summary(sc))
    return {"scenarios": items}


@app.post("/api/scenarios/run")
def run(spec: ScenarioSpec):
    with SIM_LOCK:
        sc = run_scenario(spec)
    sc["created"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _SCENARIOS[sc["scenario_id"]] = sc
    (C.SCENARIO_DIR / f"{sc['scenario_id']}.json").write_text(json.dumps(sc))
    log.info("scenario %s generated in %.2fs", sc["scenario_id"], sc["metadata"]["runtime_s"])
    return _summary(sc)


@app.get("/api/telemetry/{sid}")
def telemetry(sid: str):
    sc = _get(sid)
    with SIM_LOCK:
        return {"scenario_id": sid} | E.telemetry(sc)


@app.get("/api/privileged/hidden_state/{sid}")
def hidden_state(sid: str, x_aquascope_reveal_key: Optional[str] = Header(None)):
    """Hidden EPANET state of a REST-route scenario (expert/benchmark use). NOT operator-accessible.

    Protected like every privileged reveal: loopback peers only (live.security.LiveGuardMiddleware) AND the
    facilitator reveal key in X-AquaScope-Reveal-Key. AquaScope 3D never calls this route: live sessions release
    truth only through POST /api/live/sessions/{id}/reveal.
    """
    from .live import security as SEC
    if not SEC.reveal_key_matches(x_aquascope_reveal_key):
        log.warning("refused privileged hidden_state request for %s (missing or wrong reveal key)", sid)
        raise HTTPException(403, "privileged route: the facilitator reveal key is missing or wrong")
    sc = _get(sid)
    all_p = sc.get("hidden_state", {}).get("pressure", {})
    n = len(sc["telemetry"]["time"])
    return {
        "scenario_id": sid,
        "all_junction_pressures_m": {k: v[:n] for k, v in all_p.items()},
        "provenance": "simulated_ground_truth",
        "note": "Clean EPANET pressures; sensor faults not applied. Not known to the operator.",
    }


@app.get("/api/scenarios/{sid}/ground_truth")
def ground_truth(sid: str):
    gt = dict(_get(sid)["ground_truth"])
    gt.pop("per_step_event_active", None)
    return gt


@app.get("/api/scenarios/{sid}/damage")
def operator_damage(sid: str):
    """Operator view of possible pipe damage: a model hypothesis from the diagnosis, never simulator truth.

    Every dimension is UNKNOWN and the status is SUSPECTED_NOT_CONFIRMED. The confirmed damage record (type, length, width, area)
    exists only in the reveal half (`truth.damage`)."""
    from .damage import suspected_damage
    sc = _get(sid)
    with SIM_LOCK:
        d = diagnose_scenario(sc)
    hyps = sorted(d.get("hypotheses", []), key=lambda h: -h["probability"])
    top = next((h for h in hyps if h["family"] == "leak" and h.get("candidate_locations")), None)
    lead = hyps[0] if hyps else None
    out = {"scenario_id": sid, "provenance": "model_output", "diagnosis_status": d["status"],
           "label": "SUSPECTED \u2014 NOT CONFIRMED", "suspected": [], "alternative_pipes": []}
    if top is not None and lead is not None and lead["family"] == "leak":
        pipes = top["candidate_locations"]
        rec = suspected_damage(sid, pipes[0], top["family"], float(top["probability"]), f"diagnosis hypothesis '{top['event_class']}'")
        out["suspected"] = [rec.model_dump(mode="json")]
        out["alternative_pipes"] = pipes[1:]
        out["hypothesis_probability"] = top["probability"]
    return out


class DiagnosisRequest(BaseModel):
    approach: Optional[Literal["physics", "random_forest", "hybrid"]] = None


@app.post("/api/diagnosis/{sid}")
def diagnosis(sid: str, req: DiagnosisRequest = DiagnosisRequest()):
    sc = _get(sid)
    with SIM_LOCK:
        return diagnose_scenario(sc, req.approach)


@app.post("/api/investigation/{sid}")
def investigation(sid: str, req: DiagnosisRequest = DiagnosisRequest()):
    sc = _get(sid)
    with SIM_LOCK:
        return E.investigation(sc, E.diagnosis(sc, req.approach))


class MeasureRequest(BaseModel):
    node: str


@app.post("/api/investigation/{sid}/measure")
def measure(sid: str, req: MeasureRequest):
    sc = _get(sid)
    rec = sc.get("_last_recommendation")
    if rec is None:
        raise HTTPException(409, "run POST /api/investigation/{id} before taking a measurement")
    if not rec["candidates"]:
        raise HTTPException(409, "no competing hypotheses to test for this scenario")
    if req.node not in C.JUNCTIONS:
        raise HTTPException(422, f"node must be one of {C.JUNCTIONS}")
    with SIM_LOCK:
        return E.measurement(sc, rec, req.node)


def _eval_job():
    try:
        from .evaluation import run as run_eval
        run_eval(workers=4)
        _EVAL["error"] = None
    except Exception as e:
        log.exception("evaluation failed")
        _EVAL["error"] = f"{type(e).__name__}: {e}"
    finally:
        _EVAL["running"] = False


@app.post("/api/evaluation/run")
def evaluation_run():
    if _EVAL["running"]:
        raise HTTPException(409, "evaluation already running")
    _EVAL.update(running=True, error=None, started=time.strftime("%Y-%m-%d %H:%M:%S"))
    threading.Thread(target=_eval_job, daemon=True).start()
    return {"status": "started", "started": _EVAL["started"],
            "note": "Re-evaluates frozen models on the held-out test split (~1 min). Poll /api/evaluation/results."}


@app.get("/api/evaluation/results")
def evaluation_results():
    res = json.loads(EVAL_PATH.read_text()) if EVAL_PATH.exists() else None
    return {"running": _EVAL["running"], "error": _EVAL["error"], "started": _EVAL["started"], "results": res}


@app.on_event("startup")
def _warm():
    try:
        with SIM_LOCK:
            from .physics import signature_library
            bundle(); signature_library()
        log.info("models and hypothesis signature library loaded")
    except Exception:
        log.exception("startup warm-up failed (health will report degraded)")


from .remediation.router import router as remediation_router  # noqa: E402  (remediation module, M5)
app.include_router(remediation_router)

from .audit_router import AuditMiddleware, router as audit_router  # noqa: E402  (evidence/audit, P1)
app.include_router(audit_router)
app.add_middleware(AuditMiddleware)
from .investigation_v2 import router as investigation_v2_router  # noqa: E402  (EXPERIMENTAL decision-value planner, P2)
app.include_router(investigation_v2_router)

import os  # noqa: E402
if os.environ.get("AQUASCOPE_SEWER") == "1":   # Domain B, MANUAL-ONLY (P3); off by default
    from .sewer.router import router as sewer_router  # noqa: E402
    app.include_router(sewer_router)

from .live.router import install as install_live  # noqa: E402  (live session API, contract 2.0)
install_live(app)

from .city.api import install as install_city  # noqa: E402  (AquaScope City: 74-junction network, contract city-1.0.0)
install_city(app)

from .ops.router import install as install_ops  # noqa: E402  (R3 alerts/work orders, R4 auth/RBAC/audit)
install_ops(app)

app.add_middleware(CORSMiddleware, allow_origins=[f"http://{h}:{p}" for h in ("localhost", "127.0.0.1")
                                                  for p in (3000, 5173, 4173)],
                   allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["content-type", "authorization", "x-aquascope-reveal-key", "x-request-id"],
                   expose_headers=["x-aquascope-audit", "x-request-id", "retry-after"])
