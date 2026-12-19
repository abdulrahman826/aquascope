"""Authentication, role-based authorisation, rate limiting and audit (R4). All enforcement is server-side, in one middleware, deny by default.

Auth mode (AQUASCOPE_AUTH): "on" (default) enforces everything; "off" is a development/integration escape hatch (e.g. the 3D app and the
legacy test-suite) and is reported by /api/health-style endpoints and logged at startup. Secrets come from the environment
(AQUASCOPE_JWT_SECRET) or, if unset, a random per-install key generated once and stored under data/ops (git-ignored).
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .. import config as C
from . import db

log = logging.getLogger("aquascope.security")
ROLES = ("operator", "engineer", "admin")
MIN_PASSWORD = 12
ISSUER = "aquascope"
_PH = PasswordHasher()   # Argon2id with the library's recommended parameters
_DUMMY = _PH.hash("dummy-password-for-constant-time-checks")

# ---------------------------------------------------------------- permission matrix (documented in docs/final_evaluation/SECURITY_AUDIT.md)
PERMS: dict[str, set[str]] = {
    "data:read":          {"operator", "engineer", "admin"},   # network, sensors, telemetry, evaluation, health-like reads
    "diagnosis:run":      {"operator", "engineer", "admin"},
    "scenario:create":    {"engineer", "admin"},               # simulation / facilitator controls
    "evaluation:run":     {"engineer", "admin"},
    "truth:reveal":       {"engineer", "admin"},               # hidden simulator ground truth (also needs the reveal key)
    "alert:read":         {"operator", "engineer", "admin"},
    "alert:acknowledge":  {"operator", "engineer", "admin"},
    "alert:resolve":      {"engineer", "admin"},
    "workorder:read":     {"operator", "engineer", "admin"},
    "workorder:create":   {"operator", "engineer", "admin"},
    "workorder:assign":   {"engineer", "admin"},
    "workorder:work":     {"operator", "engineer", "admin"},   # start / complete repair (field logging)
    "workorder:verify":   {"engineer", "admin"},
    "workorder:close":    {"engineer", "admin"},
    "workorder:cancel":   {"engineer", "admin"},
    "crew:manage":        {"engineer", "admin"},
    "ingest:write":       {"engineer", "admin"},               # telemetry gateways run under an engineer/admin service account
    "history:read":       {"operator", "engineer", "admin"},
    "report:read":        {"operator", "engineer", "admin"},
    "user:manage":        {"admin"},
    "audit:read":         {"admin"},
}
_W = r"[^/]+"
RULES: list[tuple[str, str, Optional[str]]] = [   # (method, path regex, permission | None = public); first match wins
    ("POST", r"/api/auth/login", None), ("GET", r"/api/health", None), ("GET", r"/api/city/health", None),
    ("GET", r"/(docs|redoc|openapi\.json|docs/oauth2-redirect)", None),
    ("POST", r"/api/auth/logout", "*"), ("GET", r"/api/auth/me", "*"),
    ("GET", r"/api/admin/users", "user:manage"), ("POST", r"/api/admin/users", "user:manage"),
    ("POST", rf"/api/admin/users/{_W}/(disable|enable)", "user:manage"), ("GET", r"/api/admin/audit", "audit:read"),
    ("GET", r"/api/ops/alerts(/.*)?", "alert:read"), ("POST", rf"/api/ops/alerts/{_W}/acknowledge", "alert:acknowledge"),
    ("POST", rf"/api/ops/alerts/{_W}/resolve", "alert:resolve"), ("POST", rf"/api/ops/alerts/{_W}/work-orders", "workorder:create"),
    ("GET", r"/api/ops/work-orders(/.*)?", "workorder:read"), ("POST", rf"/api/ops/work-orders/{_W}/assign", "workorder:assign"),
    ("POST", rf"/api/ops/work-orders/{_W}/(start|complete)", "workorder:work"), ("POST", rf"/api/ops/work-orders/{_W}/verify", "workorder:verify"),
    ("POST", rf"/api/ops/work-orders/{_W}/close", "workorder:close"), ("POST", rf"/api/ops/work-orders/{_W}/cancel", "workorder:cancel"),
    ("GET", r"/api/ops/crews", "workorder:read"), ("POST", r"/api/ops/crews", "crew:manage"),
    ("POST", r"/api/ops/ingest/readings", "ingest:write"), ("GET", r"/api/ops/ingest/status", "data:read"),
    ("GET", r"/api/ops/history/.*", "history:read"), ("GET", r"/api/ops/reports/.*", "report:read"),
    ("POST", r"/api/privileged/.*", "truth:reveal"), ("GET", r"/api/privileged/.*", "truth:reveal"),
    ("GET", rf"/api/scenarios/{_W}/ground_truth", "truth:reveal"),
    ("POST", r"/api/evaluation/run", "evaluation:run"),
    ("POST", r"/api/city/scenarios", "scenario:create"), ("POST", r"/api/city/live/sessions", "scenario:create"),
    ("DELETE", rf"/api/city/live/sessions/{_W}", "scenario:create"), ("POST", r"/api/scenarios/run", "scenario:create"),
    ("POST", rf"/api/city/(scenarios|live/sessions)/{_W}/diagnose", "diagnosis:run"),
    ("POST", r"/api/(diagnosis|investigation|remediation)/.*", "diagnosis:run"),
    ("POST", r"/api/live/.*", "scenario:create"), ("DELETE", r"/api/live/.*", "scenario:create"),
    ("GET", r"/api/.*", "data:read"),
]
_RULES = [(m, re.compile(p + r"\Z"), perm) for m, p, perm in RULES]


def auth_enabled() -> bool:
    return os.environ.get("AQUASCOPE_AUTH", "on").lower() not in ("off", "0", "false")


def required_permission(method: str, path: str):
    """(matched, permission). permission None = public, '*' = any authenticated user. No rule = deny."""
    for m, rx, perm in _RULES:
        if m == method and rx.match(path):
            return True, perm
    return False, None


# ---------------------------------------------------------------- secrets
def _secret() -> str:
    env = os.environ.get("AQUASCOPE_JWT_SECRET")
    if env:
        if len(env) < 32:
            raise RuntimeError("AQUASCOPE_JWT_SECRET must be at least 32 characters")
        return env
    p = db.db_path().parent / "jwt_secret.key"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(secrets.token_urlsafe(48))
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    return p.read_text().strip()


def token_ttl_minutes() -> int:
    return int(os.environ.get("AQUASCOPE_TOKEN_TTL_MIN", "30"))


# ---------------------------------------------------------------- users
class AuthError(Exception):
    pass


def hash_password(pw: str) -> str:
    if len(pw) < MIN_PASSWORD:
        raise ValueError(f"password must be at least {MIN_PASSWORD} characters")
    return _PH.hash(pw)


def create_user(username: str, password: str, role: str) -> dict:
    username = username.strip()
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
        raise ValueError("username must be 3-40 characters of letters, digits, '_', '.', '-'")
    h = hash_password(password)
    with db.connect() as c:
        if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise ValueError("username already exists")
        cur = c.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)", (username, h, role, db.utcnow()))
        return {"id": cur.lastrowid, "username": username, "role": role, "active": True}


def bootstrap_admin() -> Optional[str]:
    """Create the first admin from AQUASCOPE_ADMIN_USERNAME / AQUASCOPE_ADMIN_PASSWORD, only if there are no users. No default credentials exist."""
    u, p = os.environ.get("AQUASCOPE_ADMIN_USERNAME"), os.environ.get("AQUASCOPE_ADMIN_PASSWORD")
    with db.connect() as c:
        n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if n or not (u and p):
        return None
    create_user(u, p, "admin")
    audit("system", None, "user.bootstrap_admin", u, "ok")
    return u


def public_user(r) -> dict:
    return {"id": r["id"], "username": r["username"], "role": r["role"], "active": bool(r["active"]),
            "created_at": r["created_at"], "last_login_at": r["last_login_at"]}


def authenticate(username: str, password: str) -> Optional[dict]:
    with db.connect() as c:
        r = c.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
    try:
        _PH.verify(r["password_hash"] if r else _DUMMY, password)   # always hash-verify: no username-enumeration timing signal
    except (VerificationError, InvalidHashError):
        return None
    if not r or not r["active"]:
        return None
    if _PH.check_needs_rehash(r["password_hash"]):
        with db.connect() as c:
            c.execute("UPDATE users SET password_hash=? WHERE id=?", (_PH.hash(password), r["id"]))
    return dict(r)


def issue_token(user: dict) -> dict:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=token_ttl_minutes())
    jti = uuid.uuid4().hex
    tok = jwt.encode({"sub": str(user["id"]), "jti": jti, "iss": ISSUER, "iat": now, "exp": exp}, _secret(), algorithm="HS256")
    with db.connect() as c:
        c.execute("INSERT INTO sessions(jti,user_id,issued_at,expires_at) VALUES(?,?,?,?)", (jti, user["id"], db.utcnow(), exp.strftime("%Y-%m-%dT%H:%M:%S.000Z")))
        c.execute("UPDATE users SET last_login_at=? WHERE id=?", (db.utcnow(), user["id"]))
    return {"access_token": tok, "token_type": "bearer", "expires_in": token_ttl_minutes() * 60}


def user_from_token(tok: str) -> Optional[dict]:
    """The user row for a valid, unexpired, un-revoked token of an active user; else None. Role is read from the DB, not the token."""
    try:
        p = jwt.decode(tok, _secret(), algorithms=["HS256"], issuer=ISSUER, options={"require": ["exp", "iat", "iss", "sub", "jti"]})
    except jwt.PyJWTError:
        return None
    with db.connect() as c:
        s = c.execute("SELECT revoked FROM sessions WHERE jti=?", (p["jti"],)).fetchone()
        u = c.execute("SELECT * FROM users WHERE id=?", (p["sub"],)).fetchone() if s else None
    if not s or s["revoked"] or not u or not u["active"]:
        return None
    return {**dict(u), "jti": p["jti"]}


def revoke(jti: str) -> None:
    with db.connect() as c:
        c.execute("UPDATE sessions SET revoked=1 WHERE jti=?", (jti,))


def set_active(user_id: int, active: bool) -> bool:
    with db.connect() as c:
        n = c.execute("UPDATE users SET active=? WHERE id=?", (int(active), user_id)).rowcount
        if n and not active:
            c.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))   # disabling a user ends their sessions at once
    return bool(n)


# ---------------------------------------------------------------- rate limiting (in-memory sliding window; per process, see KNOWN_LIMITATIONS)
class Limiter:
    def __init__(self):
        self.hits: dict[str, deque] = defaultdict(deque)
        self.now = time.monotonic

    def check(self, key: str, limit: int, window_s: float) -> float:
        """0 if allowed (and counted), else seconds until the oldest hit leaves the window."""
        t, q = self.now(), self.hits[key]
        while q and t - q[0] >= window_s:
            q.popleft()
        if len(q) >= limit:
            return max(1.0, window_s - (t - q[0]))
        q.append(t)
        return 0.0

    def reset(self) -> None:
        self.hits.clear()


LIMITER = Limiter()
def _lim(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


# ---------------------------------------------------------------- audit
_SENSITIVE = re.compile(r"pass|token|secret|authorization|key", re.I)


def _clean(o):
    if isinstance(o, dict):
        return {k: ("[redacted]" if _SENSITIVE.search(k) else _clean(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def audit(actor: Optional[str], role: Optional[str], action: str, target: Optional[str] = None, result: str = "ok",
          request_id: Optional[str] = None, detail: Optional[dict] = None) -> None:
    with db.connect() as c:
        c.execute("INSERT INTO audit_log(ts,request_id,actor,role,action,target,result,detail) VALUES(?,?,?,?,?,?,?,?)",
                  (db.utcnow(), request_id, actor, role, action, target, result, json.dumps(_clean(detail)) if detail else None))


def audit_page(limit: int = 100, offset: int = 0, actor: Optional[str] = None, action: Optional[str] = None) -> list[dict]:
    q, a = "SELECT * FROM audit_log WHERE 1=1", []
    if actor:
        q += " AND actor=?"; a.append(actor)
    if action:
        q += " AND action LIKE ?"; a.append(action + "%")
    with db.connect() as c:
        return db.rows(c.execute(q + " ORDER BY id DESC LIMIT ? OFFSET ?", (*a, min(max(limit, 1), 500), max(offset, 0))))


# ---------------------------------------------------------------- middleware
def _deny(status: int, code: str, msg: str, rid: str, headers: Optional[dict] = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": msg, "request_id": rid}}, status_code=status, headers={"x-request-id": rid, **(headers or {})})


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id", "")[:64] if re.fullmatch(r"[A-Za-z0-9._-]{8,64}", request.headers.get("x-request-id", "")) else uuid.uuid4().hex
        request.state.request_id, request.state.user = rid, None
        path, method = request.url.path, request.method
        if method == "OPTIONS" or not path.startswith(("/api/", "/docs", "/redoc", "/openapi.json")):
            return await call_next(request)
        matched, perm = required_permission(method, path)
        if not auth_enabled():
            resp = await call_next(request); resp.headers["x-request-id"] = rid; return resp
        if perm is None and matched:                      # public route
            if path == "/api/auth/login":
                wait = LIMITER.check(f"login-ip:{_client_ip(request)}", _lim("AQUASCOPE_LOGIN_IP_LIMIT", 20), 60)
                if wait:
                    audit(None, None, "auth.login", None, "rate_limited", rid)
                    return _deny(429, "rate_limited", "too many login attempts; retry later", rid, {"retry-after": str(int(wait))})
            resp = await call_next(request); resp.headers["x-request-id"] = rid; return resp
        auth = request.headers.get("authorization", "")
        user = user_from_token(auth[7:].strip()) if auth.lower().startswith("bearer ") else None
        if not user:
            return _deny(401, "unauthenticated", "authentication required", rid, {"www-authenticate": "Bearer"})
        request.state.user = user
        wait = LIMITER.check(f"api:{user['id']}", _lim("AQUASCOPE_API_RATE_LIMIT", 600), 60)
        if wait:
            audit(user["username"], user["role"], "api.request", f"{method} {path}", "rate_limited", rid)
            return _deny(429, "rate_limited", "rate limit exceeded", rid, {"retry-after": str(int(wait))})
        if not matched or (perm != "*" and user["role"] not in PERMS[perm]):
            audit(user["username"], user["role"], "api.request", f"{method} {path}", "denied", rid, {"permission": perm})
            return _deny(403, "forbidden", "your role is not permitted to perform this action", rid)
        resp = await call_next(request)
        resp.headers["x-request-id"] = rid
        return resp


def current_actor(request: Request) -> tuple[str, Optional[str], str]:
    u = getattr(request.state, "user", None)
    return (u["username"], u["role"], request.state.request_id) if u else ("anonymous", None, getattr(request.state, "request_id", ""))
