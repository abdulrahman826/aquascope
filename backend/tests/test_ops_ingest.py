"""Ingestion boundary: validation, unit conversion, duplicates, data-source states (STALE / UNAVAILABLE), permissions."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from aquascope.api import app
from aquascope.ops import ingest as G, security as S

PW = "correct-horse-battery-1"
NOW = lambda d=0: (datetime.now(timezone.utc) + timedelta(seconds=d)).strftime("%Y-%m-%dT%H:%M:%SZ")


def rd(**k):
    return {"sensor_id": "PS01", "quantity": "pressure", "value": 42.0, "unit": "m", "timestamp": NOW(-5), "source_id": "gw-1", "source_type": "LIVE_DEVICE", **k}


@pytest.fixture()
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_AUTH", "on"); monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "i.db")); monkeypatch.setenv("AQUASCOPE_JWT_SECRET", "x" * 40)
    S.LIMITER.reset(); S.create_user("eng", PW, "engineer"); S.create_user("opa", PW, "operator")


def test_valid_reading_is_converted_and_stored(env):
    r = G.ingest([rd(value=60.0, unit="psi", timestamp=NOW(-1))])
    assert r["accepted"] == 1 and not r["rejected"]
    s = {x["sensor_id"]: x for x in G.status()["sensors"]}["PS01"]
    assert s["state"] == "LIVE_DEVICE" and abs(s["last"]["value_si"] - 60 * 0.70307) < 1e-3


@pytest.mark.parametrize("bad,why", [({"sensor_id": "ZZ99"}, "unknown sensor"), ({"quantity": "flow"}, "measures pressure"), ({"unit": "furlong"}, "unit must"),
    ({"value": float("nan")}, "finite"), ({"value": "abc"}, "finite"), ({"value": 9999.0}, "out of plausible range"), ({"timestamp": NOW(3600)}, "future"),
    ({"timestamp": "2026-01-01T00:00:00"}, "time zone"), ({"timestamp": "yesterday"}, "bad timestamp"), ({"source_type": "SIMULATED"}, "source_type"), ({"source_id": ""}, "source_id")])
def test_invalid_readings_are_rejected_with_reasons(env, bad, why):
    r = G.ingest([rd(**bad)])
    assert r["accepted"] == 0 and any(why in x for x in r["rejected"][0]["reasons"])


def test_duplicates_rejected_and_batch_limit(env):
    G.ingest([rd()])
    assert "duplicate" in G.ingest([rd()])["rejected"][0]["reasons"][0]
    with pytest.raises(ValueError):
        G.ingest([rd()] * 501)


def test_states_unavailable_live_stale(env, monkeypatch):
    st = G.status(); assert st["counts"] == {"UNAVAILABLE": 24}
    G.ingest([rd()])
    assert G.status()["counts"]["LIVE_DEVICE"] == 1
    assert G.status(datetime.now(timezone.utc) + timedelta(seconds=G.stale_after_s() + 60))["counts"]["STALE"] == 1


def test_http_permissions_and_payload_validation(env):
    c = TestClient(app)
    tok = lambda u: {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": PW}).json()["access_token"]}
    assert c.post("/api/ops/ingest/readings", json={"readings": [rd()]}, headers=tok("opa")).status_code == 403
    ok = c.post("/api/ops/ingest/readings", json={"readings": [rd(), rd(sensor_id="NOPE")]}, headers=tok("eng"))
    assert ok.status_code == 200 and ok.json()["accepted"] == 1 and len(ok.json()["rejected"]) == 1
    assert c.post("/api/ops/ingest/readings", json={"readings": [rd()], "extra": 1}, headers=tok("eng")).status_code == 422
    assert c.get("/api/ops/ingest/status", headers=tok("opa")).json()["counts"]["LIVE_DEVICE"] == 1


def test_health_labels_data_source_and_reports_missing_fusion_config(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("AQUASCOPE_AUTH", "off")
    assert TestClient(app).get("/api/city/health").json()["data_source"] == "SIMULATED"
    from aquascope.city import diagnosis as D
    monkeypatch.setattr(D, "FUSION_PATH", tmp_path / "missing.json")
    with caplog.at_level("ERROR"):
        cfg = D.fusion_config()
    assert cfg["abstention_threshold"] == 0.9 and "UNCALIBRATED" in caplog.text   # loud, not silent


def test_ingested_readings_do_not_influence_diagnosis(env):
    """LIVE_DEVICE readings are stored but NOT consumed by the diagnosis: same simulator telemetry -> identical diagnosis before/after ingestion."""
    from aquascope.city import api as CA, diagnosis as D, sim
    sc = sim.run_scenario(sim.ScenarioSpec(event_class="abrupt_leak", seed=4242, severity=0.7, mismatch=0.05))
    strip = lambda d: {k: v for k, v in d.items() if k != "latency_ms"}
    before = strip(D.diagnose_telemetry(CA._telemetry(sc, 216), end=216))
    G.ingest([rd(value=-4.0, timestamp=NOW(-k)) for k in range(1, 30)])          # extreme values on a real sensor id
    assert strip(D.diagnose_telemetry(CA._telemetry(sc, 216), end=216)) == before
    st = G.status()
    assert st["consumed_by_diagnosis"] is False and st["counts"]["LIVE_DEVICE"] == 1
