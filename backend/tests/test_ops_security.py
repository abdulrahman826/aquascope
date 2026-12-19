"""R4: authentication, role-based authorisation (403), validation, rate limiting (429), password hashing, audit protection."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from aquascope.api import app
from aquascope.ops import db, security as S

PW = "correct-horse-battery-1"


@pytest.fixture()
def ops(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_AUTH", "on")
    monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "ops.db"))
    monkeypatch.setenv("AQUASCOPE_JWT_SECRET", "x" * 40)
    S.LIMITER.reset()
    for u, r in (("opa", "operator"), ("eng", "engineer"), ("adm", "admin")):
        S.create_user(u, PW, r)
    c = TestClient(app)

    def login(u, pw=PW):
        r = c.post("/api/auth/login", json={"username": u, "password": pw})
        return r, ({"Authorization": "Bearer " + r.json()["access_token"]} if r.status_code == 200 else {})
    c.login = login
    return c


def test_no_token_is_401_and_bad_token_is_401(ops):
    assert ops.get("/api/city/network").status_code == 401
    assert ops.get("/api/city/network", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    assert ops.get("/api/health").status_code == 200   # public


def test_passwords_are_argon2id_hashed_and_never_returned(ops):
    with sqlite3.connect(db.db_path()) as c:
        h = c.execute("SELECT password_hash FROM users WHERE username='opa'").fetchone()[0]
    assert h.startswith("$argon2id$") and PW not in h
    r, hd = ops.login("adm")
    assert PW not in r.text and "password" not in str(ops.get("/api/admin/users", headers=hd).json()).lower().replace("password_hash", "")
    assert "password_hash" not in ops.get("/api/admin/users", headers=hd).text


def test_short_password_and_bad_role_rejected(ops):
    with pytest.raises(ValueError):
        S.create_user("newuser", "short", "operator")
    with pytest.raises(ValueError):
        S.create_user("newuser", PW, "superuser")


def test_wrong_password_and_unknown_user_look_identical(ops):
    a = ops.login("opa", "wrong-password-123")[0]
    b = ops.login("nobody", "wrong-password-123")[0]
    assert a.status_code == b.status_code == 401 and a.json()["error"]["message"] == b.json()["error"]["message"]


def test_login_rate_limit_returns_429_with_retry_after(ops):
    codes = [ops.login("opa", "wrong-password-123")[0].status_code for _ in range(7)]
    assert codes[:5] == [401] * 5 and 429 in codes[5:]
    r = ops.post("/api/auth/login", json={"username": "opa", "password": "wrong-password-123"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_api_rate_limit_429(ops, monkeypatch):
    monkeypatch.setenv("AQUASCOPE_API_RATE_LIMIT", "5")
    hd = ops.login("opa")[1]
    codes = [ops.get("/api/auth/me", headers=hd).status_code for _ in range(8)]
    assert codes.count(200) == 5 and codes.count(429) == 3


# (method, path, body, {role: expected status}). 403 = authenticated but not permitted. 2xx/4xx other than 401/403 = authorised.
MATRIX = [
    ("GET", "/api/city/network", None, {"operator": 200, "engineer": 200, "admin": 200}),
    ("POST", "/api/city/scenarios", {"event_class": "nope"}, {"operator": 403, "engineer": 422, "admin": 422}),
    ("POST", "/api/city/live/sessions", {"scenario_id": "x"}, {"operator": 403, "engineer": 404, "admin": 404}),
    ("POST", "/api/city/scenarios/none/diagnose", None, {"operator": 404, "engineer": 404, "admin": 404}),
    ("POST", "/api/scenarios/run", {}, {"operator": 403}),
    ("POST", "/api/evaluation/run", {}, {"operator": 403}),
    ("POST", "/api/privileged/city/scenarios/x/reveal", {}, {"operator": 403}),
    ("GET", "/api/scenarios/x/ground_truth", None, {"operator": 403}),
    ("GET", "/api/admin/users", None, {"operator": 403, "engineer": 403, "admin": 200}),
    ("GET", "/api/admin/audit", None, {"operator": 403, "engineer": 403, "admin": 200}),
    ("POST", "/api/admin/users", {"username": "zed", "password": PW, "role": "operator"}, {"operator": 403, "engineer": 403}),
    ("POST", "/api/ops/crews", {"name": "C1"}, {"operator": 403}),
    ("GET", "/api/ops/alerts", None, {"operator": 200, "engineer": 200, "admin": 200}),
    ("POST", "/api/ops/alerts/AL-X/resolve", {"note": "n"}, {"operator": 403, "engineer": 404}),
    ("POST", "/api/ops/work-orders/WO-X/assign", {"crew_id": 1}, {"operator": 403, "engineer": 404}),
    ("POST", "/api/ops/work-orders/WO-X/verify", {"passed": True, "note": "n"}, {"operator": 403, "engineer": 404}),
    ("POST", "/api/ops/work-orders/WO-X/close", {}, {"operator": 403, "engineer": 404}),
    ("POST", "/api/ops/work-orders/WO-X/start", {}, {"operator": 404, "engineer": 404}),
    ("DELETE", "/api/ops/alerts/AL-X", None, {"operator": 403, "admin": 403}),   # unknown route/method: deny by default, even for admin
    ("PUT", "/api/city/network", {}, {"admin": 403}),
]


@pytest.mark.parametrize("method,path,body,expect", MATRIX)
def test_permission_matrix(ops, method, path, body, expect):
    for role, want in expect.items():
        hd = ops.login({"operator": "opa", "engineer": "eng", "admin": "adm"}[role])[1]
        r = ops.request(method, path, json=body, headers=hd)
        assert r.status_code == want, f"{role} {method} {path}: {r.status_code} {r.text[:120]}"


def test_forbidden_is_audited_with_request_id(ops):
    hd = ops.login("opa")[1]
    r = ops.get("/api/admin/audit", headers={**hd, "x-request-id": "req-12345678"})
    assert r.status_code == 403 and r.json()["error"]["request_id"] == "req-12345678"
    ev = S.audit_page(10, action="api.request")
    assert ev[0]["actor"] == "opa" and ev[0]["result"] == "denied" and ev[0]["request_id"] == "req-12345678"


def test_logout_revokes_token_and_disable_user_ends_session(ops):
    r, hd = ops.login("eng")
    assert ops.get("/api/auth/me", headers=hd).status_code == 200
    ops.post("/api/auth/logout", headers=hd)
    assert ops.get("/api/auth/me", headers=hd).status_code == 401
    hd2 = ops.login("opa")[1]
    uid = [u for u in ops.get("/api/admin/users", headers=ops.login("adm")[1]).json()["users"] if u["username"] == "opa"][0]["id"]
    assert ops.post(f"/api/admin/users/{uid}/disable", headers=ops.login("adm")[1]).status_code == 200
    assert ops.get("/api/auth/me", headers=hd2).status_code == 401
    assert ops.login("opa")[0].status_code == 401


def test_expired_token_rejected(ops, monkeypatch):
    monkeypatch.setenv("AQUASCOPE_TOKEN_TTL_MIN", "-1")
    hd = ops.login("opa")[1]
    assert ops.get("/api/auth/me", headers=hd).status_code == 401


def test_token_signed_with_other_secret_or_alg_none_rejected(ops):
    import jwt
    forged = jwt.encode({"sub": "3", "jti": "x", "iss": "aquascope", "iat": 1, "exp": 4102444800}, "y" * 40, algorithm="HS256")
    assert ops.get("/api/auth/me", headers={"Authorization": "Bearer " + forged}).status_code == 401
    none_tok = jwt.encode({"sub": "3"}, None, algorithm="none")
    assert ops.get("/api/auth/me", headers={"Authorization": "Bearer " + none_tok}).status_code == 401


def test_role_comes_from_database_not_token(ops):
    hd = ops.login("opa")[1]
    with sqlite3.connect(db.db_path()) as c:
        c.execute("UPDATE users SET role='admin' WHERE username='opa'"); c.commit()
    assert ops.get("/api/admin/users", headers=hd).status_code == 200   # promotion is honoured at once (and so would a demotion)


def test_mass_assignment_and_validation_rejected(ops):
    hd = ops.login("adm")[1]
    r = ops.post("/api/admin/users", json={"username": "bob", "password": PW, "role": "operator", "active": False, "id": 1}, headers=hd)
    assert r.status_code == 422
    assert ops.post("/api/admin/users", json={"username": "b o b", "password": PW, "role": "operator"}, headers=hd).status_code == 422
    assert ops.post("/api/admin/users", json={"username": "bob", "password": PW, "role": "root"}, headers=hd).status_code == 422
    assert ops.post("/api/auth/login", json={"username": "a" * 500, "password": "x"}).status_code == 422


def test_sql_injection_in_login_and_history_is_inert(ops):
    assert ops.login("' OR 1=1 --", "x' OR '1'='1")[0].status_code == 401
    hd = ops.login("opa")[1]
    r = ops.get("/api/ops/history/P1'%20OR%20'1'='1", headers=hd)
    assert r.status_code == 200 and r.json()["incidents"] == 0


def test_audit_log_is_append_only(ops):
    S.audit("x", "operator", "t.event", "y", "ok")
    with sqlite3.connect(db.db_path()) as c:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            c.execute("UPDATE audit_log SET actor='evil'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            c.execute("DELETE FROM audit_log")


def test_audit_never_contains_secrets(ops):
    ops.login("opa", "wrong-password-123")
    hd = ops.login("adm")[1]
    ops.post("/api/admin/users", json={"username": "carol", "password": PW, "role": "operator"}, headers=hd)
    S.audit("a", "admin", "x", "y", "ok", detail={"password": "hunter2hunter2", "nested": {"token": "tok-marker-9z"}, "ok": 1})
    dump = str(S.audit_page(500))
    assert PW not in dump and "hunter2" not in dump and "wrong-password-123" not in dump and "tok-marker-9z" not in dump   # (random hex request ids can contain short strings like "abc": use a unique marker)


def test_auth_off_mode_is_explicit(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_AUTH", "off")
    assert TestClient(app).get("/api/city/network").status_code == 200
    assert TestClient(app).get("/api/auth/me").json() == {"authenticated": False, "auth_enabled": False}


def test_jwt_secret_too_short_refused(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "x.db")); monkeypatch.setenv("AQUASCOPE_JWT_SECRET", "short")
    with pytest.raises(RuntimeError):
        S._secret()


def test_bootstrap_admin_only_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "b.db"))
    monkeypatch.delenv("AQUASCOPE_ADMIN_USERNAME", raising=False); monkeypatch.delenv("AQUASCOPE_ADMIN_PASSWORD", raising=False)
    assert S.bootstrap_admin() is None                      # no env -> no account: there are no default credentials
    monkeypatch.setenv("AQUASCOPE_ADMIN_USERNAME", "root1"); monkeypatch.setenv("AQUASCOPE_ADMIN_PASSWORD", PW)
    assert S.bootstrap_admin() == "root1" and S.bootstrap_admin() is None


def test_cli_creates_user_and_rejects_weak_password(monkeypatch, tmp_path, capsys):
    from aquascope.ops import cli
    monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "cli.db"))
    monkeypatch.setenv("AQUASCOPE_NEW_PASSWORD", PW)
    assert cli.main(["create-user", "clique", "engineer"]) == 0 and "created engineer clique" in capsys.readouterr().out
    assert S.authenticate("clique", PW)["role"] == "engineer"
    monkeypatch.setenv("AQUASCOPE_NEW_PASSWORD", "short")
    assert cli.main(["create-user", "weak", "operator"]) == 2 and "at least" in capsys.readouterr().err
    assert PW not in str(S.audit_page(50))
