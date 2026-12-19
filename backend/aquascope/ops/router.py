"""HTTP surface for R3/R4. Authorisation is enforced by security.AuthMiddleware (deny by default); handlers only record audit events and
translate service errors. Request bodies reject unknown fields (no mass assignment)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import ingest as G, security as S, service as V


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(_In):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class UserIn(_In):
    username: str = Field(max_length=40)
    password: str = Field(max_length=256)
    role: str


class WoIn(_In):
    description: Optional[str] = Field(None, max_length=1000)
    priority: Optional[str] = None


class AssignIn(_In):
    crew_id: int


class NoteIn(_In):
    note: Optional[str] = Field(None, max_length=2000)


class ResolveIn(_In):
    note: str = Field(min_length=1, max_length=2000)


class CompleteIn(_In):
    repair_notes: str = Field(min_length=1, max_length=4000)


class VerifyIn(_In):
    passed: bool
    note: str = Field(min_length=1, max_length=2000)


class ReadingsIn(_In):
    readings: list[dict] = Field(max_length=500)


class CrewIn(_In):
    name: str = Field(min_length=1, max_length=80)


router = APIRouter(prefix="/api")


def _run(request: Request, action: str, target: str, fn, *a, **k):
    actor, role, rid = S.current_actor(request)
    try:
        out = fn(*a, **k)
    except V.NotFound as e:
        S.audit(actor, role, action, target, "not_found", rid); raise HTTPException(404, str(e))
    except V.Conflict as e:
        S.audit(actor, role, action, target, "rejected", rid, {"reason": str(e)}); raise HTTPException(409, str(e))
    except ValueError as e:
        S.audit(actor, role, action, target, "invalid", rid, {"reason": str(e)}); raise HTTPException(422, str(e))
    S.audit(actor, role, action, target, "ok", rid)
    return out


# ---------------------------------------------------------------- auth
@router.post("/auth/login")
def login(body: LoginIn, request: Request):
    ip = request.client.host if request.client else "unknown"
    rid = request.state.request_id
    wait = S.LIMITER.check(f"login-user:{ip}:{body.username.lower()}", S._lim("AQUASCOPE_LOGIN_USER_LIMIT", 5), 60) if S.auth_enabled() else 0
    if wait:
        S.audit(body.username, None, "auth.login", None, "rate_limited", rid)
        return JSONResponse({"error": {"code": "rate_limited", "message": "too many login attempts; retry later", "request_id": rid}}, 429, headers={"retry-after": str(int(wait)), "x-request-id": rid})
    u = S.authenticate(body.username, body.password)
    if not u:
        S.audit(body.username, None, "auth.login", None, "failed", rid)
        raise HTTPException(401, "invalid username or password")
    S.audit(u["username"], u["role"], "auth.login", None, "ok", rid)
    return {**S.issue_token(u), "user": {"username": u["username"], "role": u["role"]}}


@router.post("/auth/logout")
def logout(request: Request):
    u = request.state.user
    if u:
        S.revoke(u["jti"]); S.audit(u["username"], u["role"], "auth.logout", None, "ok", request.state.request_id)
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request):
    u = request.state.user
    if not u:
        return {"authenticated": False, "auth_enabled": S.auth_enabled()}
    return {"authenticated": True, "auth_enabled": True, "username": u["username"], "role": u["role"],
            "permissions": sorted(p for p, r in S.PERMS.items() if u["role"] in r)}


# ---------------------------------------------------------------- admin
@router.get("/admin/users")
def users(request: Request):
    with S.db.connect() as c:
        return {"users": [S.public_user(r) for r in c.execute("SELECT * FROM users ORDER BY id").fetchall()]}


@router.post("/admin/users", status_code=201)
def add_user(body: UserIn, request: Request):
    return _run(request, "user.create", body.username, S.create_user, body.username, body.password, body.role)


@router.post("/admin/users/{uid}/{what}")
def toggle_user(uid: int, what: str, request: Request):
    ok = _run(request, f"user.{what}", str(uid), S.set_active, uid, what == "enable")
    if not ok:
        raise HTTPException(404, "user not found")
    return {"ok": True}


@router.get("/admin/audit")
def audit_log(request: Request, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), actor: Optional[str] = None, action: Optional[str] = None):
    return {"events": S.audit_page(limit, offset, actor, action)}


# ---------------------------------------------------------------- alerts
@router.get("/ops/alerts")
def alerts(status: Optional[str] = Query(None, pattern="^(NEW|ACKNOWLEDGED|RESOLVED)$"), limit: int = Query(100, ge=1, le=500)):
    return {"alerts": V.list_alerts(status, limit)}


@router.get("/ops/alerts/{aid}")
def alert(aid: str):
    try:
        return V.get_alert(aid)
    except V.NotFound as e:
        raise HTTPException(404, str(e))


@router.post("/ops/alerts/{aid}/acknowledge")
def ack(aid: str, request: Request):
    return _run(request, "alert.acknowledge", aid, V.acknowledge, aid, S.current_actor(request)[0])


@router.post("/ops/alerts/{aid}/resolve")
def resolve(aid: str, body: ResolveIn, request: Request):
    return _run(request, "alert.resolve", aid, V.resolve, aid, S.current_actor(request)[0], body.note)


@router.post("/ops/alerts/{aid}/work-orders", status_code=201)
def create_wo(aid: str, body: WoIn, request: Request):
    return _run(request, "workorder.create", aid, V.create_work_order, aid, S.current_actor(request)[0], body.description, body.priority)


# ---------------------------------------------------------------- work orders / crews
@router.get("/ops/work-orders")
def work_orders(status: Optional[str] = Query(None, pattern="^(OPEN|ASSIGNED|IN_PROGRESS|REPAIR_COMPLETED|VERIFIED|CLOSED|CANCELLED)$"), limit: int = Query(100, ge=1, le=500)):
    return {"work_orders": V.list_work_orders(status, limit)}


@router.get("/ops/work-orders/{wid}")
def work_order(wid: str):
    try:
        return V.get_work_order(wid)
    except V.NotFound as e:
        raise HTTPException(404, str(e))


@router.post("/ops/work-orders/{wid}/assign")
def assign(wid: str, body: AssignIn, request: Request):
    return _run(request, "workorder.assign", wid, V.assign, wid, body.crew_id, S.current_actor(request)[0])


@router.post("/ops/work-orders/{wid}/start")
def start(wid: str, body: NoteIn, request: Request):
    return _run(request, "workorder.start", wid, V.start, wid, S.current_actor(request)[0], body.note)


@router.post("/ops/work-orders/{wid}/complete")
def complete(wid: str, body: CompleteIn, request: Request):
    return _run(request, "workorder.complete", wid, V.complete, wid, S.current_actor(request)[0], body.repair_notes)


@router.post("/ops/work-orders/{wid}/verify")
def verify(wid: str, body: VerifyIn, request: Request):
    return _run(request, "workorder.verify", wid, V.verify, wid, S.current_actor(request)[0], body.passed, body.note)


@router.post("/ops/work-orders/{wid}/close")
def close(wid: str, body: NoteIn, request: Request):
    return _run(request, "workorder.close", wid, V.close, wid, S.current_actor(request)[0], body.note)


@router.post("/ops/work-orders/{wid}/cancel")
def cancel(wid: str, body: ResolveIn, request: Request):
    return _run(request, "workorder.cancel", wid, V.cancel, wid, S.current_actor(request)[0], body.note)


@router.get("/ops/crews")
def crews():
    return {"crews": V.list_crews()}


@router.post("/ops/crews", status_code=201)
def add_crew(body: CrewIn, request: Request):
    return _run(request, "crew.create", body.name, V.create_crew, body.name)


# ---------------------------------------------------------------- ingestion boundary (see ops/ingest.py for status and limits)
@router.post("/ops/ingest/readings")
def ingest_readings(body: ReadingsIn, request: Request):
    return _run(request, "ingest.readings", f"{len(body.readings)} readings", G.ingest, body.readings)


@router.get("/ops/ingest/status")
def ingest_status():
    return G.status()


# ---------------------------------------------------------------- history / reports
@router.get("/ops/history/{element_id}")
def history(element_id: str):
    return V.history(element_id)


@router.get("/ops/reports/monthly")
def monthly(year: int = Query(..., ge=2000, le=2100), month: int = Query(..., ge=1, le=12), tz: str = Query("UTC", max_length=64)):
    try:
        return V.monthly_report(year, month, tz)
    except ValueError as e:
        raise HTTPException(422, str(e))


def install(app) -> None:
    app.include_router(router)
    app.add_middleware(S.AuthMiddleware)   # added last => outermost: runs before the audit middleware and every route
    if S.auth_enabled():
        S.bootstrap_admin()
    else:
        import logging
        logging.getLogger("aquascope.security").warning("AQUASCOPE_AUTH=off: authentication and role checks are DISABLED (development only)")
