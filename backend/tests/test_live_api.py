"""Live session API (contract 2.0 §9): validation, security, ownership, lifecycle, recovery and isolation."""
import hashlib
import json
import time

import pytest
from fastapi.testclient import TestClient

from aquascope import api
from aquascope import config as C
from aquascope.contract import package as P
from aquascope.contract.canonical import parse
from aquascope.live import security as SEC
from aquascope.live import sessions as L

LEAK = {"event_class": "abrupt_leak", "location": "121", "severity": 0.7, "seed": 7000101}


@pytest.fixture()
def c():
    with TestClient(api.app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture(autouse=True)
def _fresh_store(monkeypatch):
    monkeypatch.setattr(L, "STORE", L.SessionStore())
    yield


def wait(c, sid, H, states, limit=120.0):
    t0 = time.time()
    while time.time() - t0 < limit:
        s = c.get(f"/api/live/sessions/{sid}", headers=H).json()
        if s.get("job") is None and s.get("state") in states:
            return s
        time.sleep(0.1)
    raise AssertionError(f"session stuck: {s}")


def start(c, spec=LEAK):
    r = c.post("/api/live/sessions", json=spec)
    assert r.status_code == 202, r.text
    j = r.json()
    return j["session_id"], {"Authorization": f"Bearer {j['session_token']}"}


def to_decision(c, spec=LEAK):
    sid, H = start(c, spec)
    wait(c, sid, H, ("observed",))
    assert c.post(f"/api/live/sessions/{sid}/investigate", headers=H, json={}).status_code == 202
    return sid, H, wait(c, sid, H, ("decision_ready",))


# ------------------------------------------------------------------ health, readiness, capabilities
def test_health_ready_capabilities(c):
    h = c.get("/api/live/health").json()
    assert h["status"] == "ok" and h["contract"] == "2.0.0" and len(h["instance_id"]) == 16
    r = c.get("/api/live/ready")
    assert r.status_code == 200 and r.json()["ready"] is True
    cap = c.get("/api/live/capabilities").json()
    assert cap["seed_range"] == list(P.DEMO_SEED_RANGE) and "121" in next(
        x for x in cap["classes"] if x["id"] == "abrupt_leak")["locations"]
    assert cap["hydraulic_model"] == "aquascope-hyd-2"


# ------------------------------------------------------------------ strict request validation
@pytest.mark.parametrize("body,code", [
    ({"event_class": "volcano"}, 422),
    ({"event_class": "abrupt_leak", "location": "110"}, 422),           # tank riser: not a leak location
    ({"event_class": "abrupt_leak", "location": "999"}, 422),
    ({"event_class": "abrupt_leak", "severity": 1.5}, 422),
    ({"event_class": "abrupt_leak", "mismatch": 0.3}, 422),             # only the benchmark mismatch levels
    ({"event_class": "abrupt_leak", "seed": 108}, 422),                 # benchmark seed
    ({"event_class": "abrupt_leak", "start_time": 1000}, 422),
    ({"event_class": "abrupt_leak", "start_time": 120001}, 422),        # off the report step
    ({"event_class": "abrupt_leak", "extra": 1}, 422),                  # unknown field
])
def test_invalid_requests_are_rejected(c, body, code):
    r = c.post("/api/live/sessions", json=body)
    assert r.status_code == code and r.json()["error"]["code"] == "invalid_request"
    assert r.headers["cache-control"] == "no-store"


def test_body_size_content_type_host_and_loopback_guards(c):
    big = {"event_class": "normal", "pad": "x" * (SEC.MAX_BODY_BYTES + 10)}
    assert c.post("/api/live/sessions", json=big).status_code == 413
    assert c.post("/api/live/sessions", content=json.dumps(LEAK), headers={"content-type": "text/plain"}).status_code == 415
    assert c.post("/api/live/sessions", json=LEAK, headers={"host": "evil.example"}).status_code == 403
    with TestClient(api.app, client=("10.1.2.3", 5000)) as remote:
        r = remote.get("/api/live/health")
        assert r.status_code == 403 and r.json()["error"]["code"] == "loopback_only"


def test_privileged_route_needs_the_reveal_key(c):
    sid = c.post("/api/scenarios/run", json={"event_class": "normal", "seed": 7000123}).json()["scenario_id"]
    assert c.get(f"/api/privileged/hidden_state/{sid}").status_code == 403
    r = c.get(f"/api/privileged/hidden_state/{sid}", headers={"X-AquaScope-Reveal-Key": SEC.reveal_key()})
    assert r.status_code == 200 and "all_junction_pressures_m" in r.json()


# ------------------------------------------------------------------ the journey, ownership and the reveal
def test_full_journey_with_authorised_reveal(c):
    before = sorted(p.name for p in C.SCENARIO_DIR.glob("*.json"))
    cached = set(api._SCENARIOS)
    sid, H = start(c)
    s = wait(c, sid, H, ("observed",))
    assert s["truth_commitment"]["alg"] == "sha256" and s["decision"] is None
    obs = c.get(f"/api/live/sessions/{sid}/observation", headers=H).json()["files"]
    assert sorted(obs) == ["network.json", "nominal.json", "observed.json"]
    for name, text in obs.items():
        P.assert_no_truth(parse(text.encode()), (), name)
    assert c.post(f"/api/live/sessions/{sid}/investigate", headers=H, json={}).status_code == 202
    s = wait(c, sid, H, ("decision_ready",))
    files = c.get(f"/api/live/sessions/{sid}/operator", headers=H).json()["files"]
    op = {k: v.encode() for k, v in files.items()}
    P.verify_files(op)
    dec = parse(op["decisions.json"])["data"]
    assert dec["decision"]["kind"] in ("act_now", "investigate", "abstain")
    # no reveal before a decision; a second token cannot read the session
    assert c.post(f"/api/live/sessions/{sid}/reveal", headers=H, json={}).status_code == 409
    assert c.get(f"/api/live/sessions/{sid}", headers={"Authorization": "Bearer nope"}).status_code == 403
    assert c.get(f"/api/live/sessions/{sid}").status_code == 403
    # only interventions Main evaluated as eligible can be approved
    bad = c.post(f"/api/live/sessions/{sid}/decision", headers=H,
                 json={"action": "approve", "intervention": {"kind": "isolate_pipe", "target": "113"}})
    assert bad.status_code == 422
    choice = next((x for x in s["supported_interventions"] if x["kind"] != "none"), None)
    body = {"action": "approve", "intervention": choice} if choice else {"action": "abstain"}
    assert c.post(f"/api/live/sessions/{sid}/decision", headers=H, json=body).status_code == 202
    assert c.post(f"/api/live/sessions/{sid}/decision", headers=H, json={"action": "abstain"}).status_code == 409
    wait(c, sid, H, ("verified",))
    out = c.get(f"/api/live/sessions/{sid}/outcome", headers=H).json()
    assert out["verdict"] in ("resolved", "not_resolved", "no_action", "not_applicable")
    P.assert_no_truth(out, (), "outcome")
    assert '"fault"' not in json.dumps(out) and "leak_pipe_" not in json.dumps(out)   # regression: metrics leaked it
    # the reveal: wrong key refused and logged, right key returns bytes matching the commitments
    assert c.post(f"/api/live/sessions/{sid}/reveal", headers={**H, "X-AquaScope-Reveal-Key": "wrong-key-123456"},
                  json={}).status_code == 403
    rv = c.post(f"/api/live/sessions/{sid}/reveal", headers={**H, "X-AquaScope-Reveal-Key": SEC.reveal_key()},
                json={}).json()
    truth = rv["files"]["truth.json"].encode()
    inner = hashlib.sha256(truth).hexdigest()
    assert hashlib.sha256(f"aquascope.truth.v1:{rv['truth_nonce']}:{inner}".encode()).hexdigest() == \
        s["truth_commitment"]["value"]
    P.verify_files(op, {k: v.encode() for k, v in rv["files"].items()})
    assert parse(truth)["data"]["ground_truth"]["location"] == "121"
    # isolation: the live run touched neither the REST scenario cache nor its files
    assert sorted(p.name for p in C.SCENARIO_DIR.glob("*.json")) == before and set(api._SCENARIOS) == cached
    assert c.delete(f"/api/live/sessions/{sid}", headers=H).status_code == 200
    assert c.get(f"/api/live/sessions/{sid}", headers=H).status_code == 404


def test_reveal_locks_after_repeated_failures(c):
    sid, H, _ = to_decision(c)
    c.post(f"/api/live/sessions/{sid}/decision", headers=H, json={"action": "reject"})
    wait(c, sid, H, ("verified",))
    for _ in range(L.MAX_REVEAL_FAILURES):
        assert c.post(f"/api/live/sessions/{sid}/reveal", headers={**H, "X-AquaScope-Reveal-Key": "x" * 20},
                      json={}).status_code == 403
    r = c.post(f"/api/live/sessions/{sid}/reveal", headers={**H, "X-AquaScope-Reveal-Key": SEC.reveal_key()}, json={})
    assert r.status_code == 429


def test_operator_confirmation_is_recorded_and_unlocks_only_through_main(c):
    sid, H, s = to_decision(c, {"event_class": "abrupt_leak", "location": "31", "severity": 0.7, "seed": 7000105})
    r = c.post(f"/api/live/sessions/{sid}/operator-confirmation", headers=H,
               json={"event_class": "abrupt_leak", "location": "31", "operator_id": "", "note": ""})
    assert r.status_code == 422
    r = c.post(f"/api/live/sessions/{sid}/operator-confirmation", headers=H,
               json={"event_class": "abrupt_leak", "location": "31", "operator_id": "op-7", "note": "crew report"})
    assert r.status_code == 202
    wait(c, sid, H, ("decision_ready",))
    dec = parse(c.get(f"/api/live/sessions/{sid}/operator", headers=H).json()["files"]["decisions.json"].encode())["data"]
    assert dec["confirmation"]["status"] == "OPERATOR_CONFIRMED" and dec["operator_confirmation"]["operator_id"] == "op-7"
    assert "automatic" in dec


def test_wrong_state_requests_are_refused(c):
    sid, H = start(c)
    wait(c, sid, H, ("observed",))
    assert c.post(f"/api/live/sessions/{sid}/decision", headers=H, json={"action": "abstain"}).status_code == 409
    assert c.get(f"/api/live/sessions/{sid}/operator", headers=H).status_code == 409
    assert c.get(f"/api/live/sessions/{sid}/outcome", headers=H).status_code == 409
    assert c.post(f"/api/live/sessions/{sid}/decision", headers=H, json={"action": "approve"}).status_code == 422


# ------------------------------------------------------------------ recovery: failure, timeout, cancellation, expiry
def test_simulation_failure_is_reported_not_papered_over(c, monkeypatch):
    from aquascope.simulation import SimulationError

    def boom(spec):
        raise SimulationError("EPANET simulation failed: test")
    monkeypatch.setattr(L, "run_scenario", boom)
    sid, H = start(c)
    s = wait(c, sid, H, ("failed",))
    assert s["error"]["code"] == "simulation_failed" and s["available"]["observation"] is False
    assert c.get(f"/api/live/sessions/{sid}/observation", headers=H).status_code == 409


def test_timeout_discards_a_late_result(c, monkeypatch):
    real = L.run_scenario

    def slow(spec):
        time.sleep(1.5)
        return real(spec)
    monkeypatch.setattr(L, "run_scenario", slow)
    monkeypatch.setitem(L.JOB_TIMEOUT_S, "simulate", 0.5)
    sid, H = start(c)
    time.sleep(0.7)
    s = wait(c, sid, H, ("timeout",))
    assert s["error"]["code"] == "timeout"
    time.sleep(1.5)                       # the worker finishes later: its result must not appear
    s = c.get(f"/api/live/sessions/{sid}", headers=H).json()
    assert s["state"] == "timeout" and s["available"]["observation"] is False


def test_cancellation_and_capacity(c, monkeypatch):
    monkeypatch.setattr(L, "MAX_SESSIONS", 2)
    a, Ha = start(c)
    b, Hb = start(c)
    r = c.post("/api/live/sessions", json=LEAK)
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_sessions"
    assert c.delete(f"/api/live/sessions/{a}", headers=Ha).status_code == 200
    assert c.get(f"/api/live/sessions/{a}", headers=Ha).status_code == 404
    assert c.post("/api/live/sessions", json=LEAK).status_code == 202


def test_idle_sessions_expire(c, monkeypatch):
    sid, H = start(c)
    wait(c, sid, H, ("observed",))
    monkeypatch.setattr(L, "IDLE_TTL_S", 0)
    time.sleep(0.05)
    r = c.get(f"/api/live/sessions/{sid}", headers=H)
    assert r.status_code == 404 and r.json()["error"]["code"] == "session_not_found"


def test_every_live_response_is_not_cacheable(c):
    for r in (c.get("/api/live/health"), c.get("/api/live/capabilities"), c.get("/api/live/sessions/ls-x"),
              c.post("/api/live/sessions", json={"event_class": "nope"})):
        assert r.headers["cache-control"] == "no-store"
