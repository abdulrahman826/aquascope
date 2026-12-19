"""Live session REST API (/api/live). Contract: docs/integration/AQUASCOPE_CONTRACT_2.0.md §9.

  GET    /api/live/health                         liveness + instance id (changes when Main restarts)
  GET    /api/live/ready                          readiness: models, network, worker, capacity (503 if not ready)
  GET    /api/live/capabilities                   what Main accepts (classes, locations, ranges, limits)
  POST   /api/live/sessions                       start: validate, simulate 72 h            → 202 {session_id, session_token}
  GET    /api/live/sessions/{id}                  status (state, steps, error, commitment, decision)
  GET    /api/live/sessions/{id}/observation      network + observed telemetry + nominal model (canonical sections)
  POST   /api/live/sessions/{id}/investigate      diagnose, investigate, measure, confirm, plan, decide → 202
  GET    /api/live/sessions/{id}/operator         the complete operator package (manifest + 5 sections)
  POST   /api/live/sessions/{id}/operator-confirmation   a named operator asserts the fault (OPERATOR_CONFIRMED)
  POST   /api/live/sessions/{id}/decision         {"action": "approve", "intervention": {...}} | {"action": "reject"|"abstain"}
  GET    /api/live/sessions/{id}/outcome          the simulated outcome of the decision on the true network
  POST   /api/live/sessions/{id}/reveal           facilitator only (X-AquaScope-Reveal-Key), after the decision
  DELETE /api/live/sessions/{id}                  cancel and forget

Every session route needs `Authorization: Bearer <session_token>`.
"""
from __future__ import annotations

import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import config as C
from ..contract import package as P
from ..contract.canonical import Rejected
from ..simulation import ScenarioSpec
from . import security as SEC
from . import sessions as L

router = APIRouter(prefix="/api/live", tags=["live"])


def _err(e: L.LiveError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content={"error": {"code": e.code, "message": e.message}})


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:].strip() or None
    return None


class SessionRequest(BaseModel):
    """What a client may ask Main to simulate. Everything else (seed, hydraulic model, noise model) is Main's."""
    model_config = ConfigDict(extra="forbid")
    event_class: Literal[tuple(C.CLASSES)]
    location: Optional[str] = Field(None, max_length=16)
    severity: float = Field(0.5, ge=0.0, le=1.0)
    start_time: Optional[int] = None
    mismatch: Literal[0.0, 0.05, 0.15] = 0.05
    pressure_noise: float = Field(C.DEFAULT_PRESSURE_NOISE_M, ge=0.0, le=0.5)
    seed: Optional[int] = Field(None, ge=P.DEMO_SEED_RANGE[0], le=P.DEMO_SEED_RANGE[1])
    damage_type: Optional[Literal["longitudinal_crack", "transverse_crack", "burst"]] = None   # leak scenarios only; hidden until reveal


class OperatorConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_class: Literal[tuple(C.CLASSES)]
    location: Optional[str] = Field(None, max_length=16)
    operator_id: str = Field(..., min_length=1, max_length=64)
    note: str = Field("", max_length=500)


class InterventionRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["isolate_pipe", "restore_valve", "restore_pump"]
    target: str = Field(..., max_length=16)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject", "abstain"]
    intervention: Optional[InterventionRef] = None


@router.get("/health")
def health():
    return {"status": "ok", "instance_id": L.INSTANCE_ID, "started_utc": L.STARTED_UTC,
            "contract": P.SCHEMA_VERSION, "live_api": True}


@router.get("/ready")
def ready():
    checks = {}
    try:
        from ..models import bundle
        bundle()
        checks["models_loaded"] = True
    except Exception as e:
        checks["models_loaded"] = f"{type(e).__name__}: {e}"
    checks["network_file"] = C.NET1_INP.exists()
    try:
        P.source_block()
        checks["provenance"] = True
    except Exception as e:
        checks["provenance"] = f"{e}"
    st = L.store().stats()
    checks["worker_alive"] = st["worker_alive"]
    ok = all(v is True for v in checks.values())
    body = {"ready": ok, "instance_id": L.INSTANCE_ID, "checks": checks, "capacity": st}
    return JSONResponse(status_code=200 if ok else 503, content=body)


@router.get("/capabilities")
def capabilities():
    return L.capabilities()


@router.post("/sessions", status_code=202)
def create(req: SessionRequest):
    try:
        spec = ScenarioSpec(event_class=req.event_class, location=req.location, severity=req.severity,
                            start_time=req.start_time, mismatch=req.mismatch, pressure_noise=req.pressure_noise, damage_type=req.damage_type,
                            seed=req.seed if req.seed is not None else
                            P.LIVE_SEED_RANGE[0] + secrets.randbelow(P.LIVE_SEED_RANGE[1] - P.LIVE_SEED_RANGE[0] + 1))
    except ValidationError as e:
        msg = "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}".strip(": ") for er in e.errors())
        return _err(L.LiveError(422, "invalid_request", msg))
    try:
        s, token = L.store().create(spec, {"mismatch": req.mismatch, "pressure_noise": req.pressure_noise})
    except L.LiveError as e:
        return _err(e)
    return JSONResponse(status_code=202, content={"session_id": s.id, "session_token": token,
                                                  "instance_id": L.INSTANCE_ID, "status": s.public()})


def _session(sid: str, authorization: Optional[str]) -> L.Session:
    return L.store().get(sid, _bearer(authorization))


@router.get("/sessions/{sid}")
def status(sid: str, authorization: Optional[str] = Header(None)):
    try:
        return _session(sid, authorization).public()
    except L.LiveError as e:
        return _err(e)


@router.get("/sessions/{sid}/observation")
def observation(sid: str, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        if s.observation is None:
            raise L.LiveError(409, "not_ready", f"no observation yet (session is '{s.state}')")
        return {"files": {n: b.decode("utf-8") for n, b in s.observation.items()}}
    except L.LiveError as e:
        return _err(e)


@router.post("/sessions/{sid}/investigate", status_code=202)
def investigate(sid: str, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        L.store().investigate(s)
        return JSONResponse(status_code=202, content=s.public())
    except L.LiveError as e:
        return _err(e)


@router.get("/sessions/{sid}/operator")
def operator(sid: str, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        if s.operator_package is None:
            raise L.LiveError(409, "not_ready", f"no operator package yet (session is '{s.state}')")
        return {"files": {n: b.decode("utf-8") for n, b in s.operator_package.items()}}
    except L.LiveError as e:
        return _err(e)


@router.post("/sessions/{sid}/operator-confirmation", status_code=202)
def operator_confirmation(sid: str, req: OperatorConfirmRequest, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        L.store().operator_confirm(s, req.event_class, req.location, req.operator_id, req.note)
        return JSONResponse(status_code=202, content=s.public())
    except L.LiveError as e:
        return _err(e)


@router.post("/sessions/{sid}/decision", status_code=202)
def decide(sid: str, req: DecisionRequest, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        if req.action == "approve" and req.intervention is None:
            raise L.LiveError(422, "invalid_request", "approve needs an intervention")
        if req.action != "approve" and req.intervention is not None:
            raise L.LiveError(422, "invalid_request", f"{req.action} takes no intervention")
        iv = req.intervention
        L.store().decide(s, req.action, iv.kind if iv else None, iv.target if iv else None)
        return JSONResponse(status_code=202, content=s.public())
    except L.LiveError as e:
        return _err(e)


@router.get("/sessions/{sid}/outcome")
def outcome(sid: str, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        if s.outcome is None:
            raise L.LiveError(409, "not_ready", f"no outcome yet (session is '{s.state}')")
        return s.outcome
    except L.LiveError as e:
        return _err(e)


@router.post("/sessions/{sid}/reveal")
def reveal(sid: str, authorization: Optional[str] = Header(None),
           x_aquascope_reveal_key: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        return L.store().reveal(s, x_aquascope_reveal_key)
    except L.LiveError as e:
        return _err(e)


@router.delete("/sessions/{sid}")
def delete(sid: str, authorization: Optional[str] = Header(None)):
    try:
        s = _session(sid, authorization)
        L.store().cancel(s)
        return {"deleted": sid}
    except L.LiveError as e:
        return _err(e)


def install(app) -> None:
    """Mount the router and the loopback/body-size guard; prepare the facilitator key."""
    app.include_router(router)
    app.add_middleware(SEC.LiveGuardMiddleware)
    try:
        SEC.reveal_key()
    except RuntimeError as e:   # an invalid configured key must stop the service, not weaken it
        raise SystemExit(str(e))


__all__ = ["router", "install", "Rejected"]
