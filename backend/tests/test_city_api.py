"""R1.4 / R1.5 / API contract city-1.0.0: static endpoints, validated inputs, live 10 s cursor, hidden-truth isolation, facilitator reveal."""
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from aquascope.api import app
from aquascope.city import api as CA, config as K
from aquascope.live import security as SEC

c = TestClient(app)
TRUTH_WORDS = ("ground_truth", "event_class", "hidden_state", "per_step_event_active", "leak_flow", "physical_parameters", "family", "subtype")


@pytest.fixture(scope="module")
def sc():
    r = c.post("/api/city/scenarios", json={"event_class": "abrupt_leak", "seed": 21, "severity": 0.7})
    assert r.status_code == 200
    return r.json()


def test_health_and_contract_and_clocks():
    h = c.get("/api/city/health").json()
    assert h["contract_version"] == "city-1.0.0" and h["model_id"] == "aquascope-city-v1" and h["network"]["junctions"] == 74
    assert h["clocks"] == {"hydraulic_step_s": 900, "sample_interval_s": 900, "dashboard_refresh_s": 10}


def test_network_has_typed_ids_units_and_sensor_links():
    n = c.get("/api/city/network").json()
    assert n["units"]["pressure"] == "m" and len(n["nodes"]) == 79 and len(n["links"]) == 108
    assert sum(1 for x in n["nodes"] if x["pressure_sensor"]) == 16 and sum(1 for x in n["links"] if x["flow_sensor"]) == 8
    assert all("from" in l and "to" in l for l in n["links"])


def test_sensor_positions_come_from_core_configuration_not_the_frontend():
    s = c.get("/api/city/sensors").json()
    assert len(s["sensors"]) == 24 and s["pressure_unit"] == "m" and s["flow_unit"] == "L/s"
    for x in s["sensors"]:
        assert x["id"] and x["type"] in ("pressure", "flow") and x["unit"] and (x["node"] or x["link"]) and x["x"] is not None
    assert {x["id"] for x in s["sensors"]} == set(json.loads(K.CITY_SENSORS.read_text())["pressure"] and [y["id"] for k in ("pressure", "flow") for y in json.loads(K.CITY_SENSORS.read_text())[k]])


def test_fault_catalog_lists_four_families():
    f = c.get("/api/city/fault-catalog").json()
    assert set(f["families"]) == {"leak", "sensor", "pump", "demand"}


def test_operator_views_never_contain_ground_truth(sc):
    blobs = [json.dumps(sc), c.get(f"/api/city/scenarios/{sc['scenario_id']}").text, c.get(f"/api/city/scenarios/{sc['scenario_id']}/telemetry").text]
    live = c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"], "confirm_replace": True}).json()
    blobs.append(json.dumps(live)); blobs.append(c.get(f"/api/city/live/sessions/{live['session_id']}/frame").text)
    for b in blobs:
        for w in TRUTH_WORDS:
            assert w not in b, w
    c.delete(f"/api/city/live/sessions/{live['session_id']}")


def test_invalid_inputs_are_rejected_with_structured_errors():
    assert c.post("/api/city/scenarios", json={"event_class": "meteor", "seed": 1, "severity": 0.5}).status_code in (400, 422)
    assert c.post("/api/city/scenarios", json={"event_class": "abrupt_leak", "seed": 1, "severity": 5}).status_code in (400, 422)
    assert c.post("/api/city/scenarios", json={"event_class": "abrupt_leak", "seed": 1, "severity": .5, "location": "P999"}).status_code in (400, 422)
    assert c.post("/api/city/scenarios", json={"event_class": "abrupt_leak", "seed": 1, "severity": .5, "junk": 1}).status_code in (400, 422)
    assert c.get("/api/city/scenarios/nope").status_code == 404
    assert c.get("/api/city/scenarios/../x").status_code in (404, 422)
    assert c.get("/api/city/live/sessions/L1/frame").status_code == 404
    assert c.post("/api/city/live/sessions", json={"scenario_id": "zzz"}).status_code == 404


def test_telemetry_is_incremental_and_keeps_missing_as_null():
    r = c.post("/api/city/scenarios", json={"event_class": "sensor_dropout", "seed": 8, "severity": 1.0}).json()
    t = c.get(f"/api/city/scenarios/{r['scenario_id']}/telemetry").json()
    assert len(t["time_s"]) == 288 and t["units"]["pressure"] == "m"
    flat = [v for series in list(t["pressure"].values()) + list(t["flow"].values()) for v in series]
    assert any(v is None for v in flat) and not any(isinstance(v, float) and np.isnan(v) for v in flat if v is not None)
    part = c.get(f"/api/city/scenarios/{r['scenario_id']}/telemetry?since=100&end=110").json()
    assert part["time_s"] == t["time_s"][100:110] and part["pressure"]["PS01"] == t["pressure"]["PS01"][100:110]
    assert c.get(f"/api/city/scenarios/{r['scenario_id']}/telemetry?since=10&end=5").status_code == 422
    assert c.get(f"/api/city/scenarios/{r['scenario_id']}/telemetry?end=999").status_code == 422


def test_live_stream_advances_every_10_seconds_and_never_leaks_the_future(sc, monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(CA, "_now", lambda: clock["t"])
    s = c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"], "start_sample": 100, "steps_per_tick": 4, "confirm_replace": True}).json()
    sid = s["session_id"]
    assert s["refresh_interval_s"] == 10
    f0 = c.get(f"/api/city/live/sessions/{sid}/frame").json()
    clock["t"] += 9.9
    f1 = c.get(f"/api/city/live/sessions/{sid}/frame").json()
    clock["t"] += 0.2                                               # 10.1 s since start: exactly one tick
    f2 = c.get(f"/api/city/live/sessions/{sid}/frame").json()
    assert (f0["cursor"], f1["cursor"], f2["cursor"]) == (100, 100, 104) and f2["tick"] == 1
    assert len(f2["series"]["time_s"]) == f2["cursor"] - f2["series"]["since"]       # nothing beyond the cursor is returned
    assert max(f2["series"]["time_s"]) == (f2["cursor"] - 1) * K.REPORT_STEP
    assert len(f2["sensors"]) == 24 and all(x["unit"] and x["last_updated_utc"] and x["status"] for x in f2["sensors"])
    inc = c.get(f"/api/city/live/sessions/{sid}/frame?since=102").json()
    assert inc["series"]["since"] == 102 and len(inc["series"]["time_s"]) == 2
    clock["t"] += 10_000
    assert c.get(f"/api/city/live/sessions/{sid}/frame").json()["finished"] is True
    assert c.delete(f"/api/city/live/sessions/{sid}").status_code == 200
    assert c.get(f"/api/city/live/sessions/{sid}/frame").status_code == 404


def test_replacing_a_live_session_needs_confirmation(sc):
    a = c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"], "confirm_replace": True}).json()
    assert c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"]}).status_code == 409
    b = c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"], "confirm_replace": True}).json()
    assert c.get(f"/api/city/live/sessions/{a['session_id']}/frame").status_code == 404
    c.delete(f"/api/city/live/sessions/{b['session_id']}")


def test_live_diagnosis_is_refused_before_enough_history(sc, monkeypatch):
    monkeypatch.setattr(CA, "_now", lambda: 5.0)
    s = c.post("/api/city/live/sessions", json={"scenario_id": sc["scenario_id"], "start_sample": 120, "confirm_replace": True}).json()
    assert c.post(f"/api/city/live/sessions/{s['session_id']}/diagnose").status_code == 409
    assert c.post(f"/api/city/scenarios/{sc['scenario_id']}/diagnose?end=100").status_code == 422
    c.delete(f"/api/city/live/sessions/{s['session_id']}")


def test_reveal_requires_the_facilitator_key_and_returns_truth(sc):
    url = f"/api/privileged/city/scenarios/{sc['scenario_id']}/reveal"
    assert c.post(url).status_code in (401, 403)
    assert c.post(url, headers={"X-AquaScope-Reveal-Key": "wrong"}).status_code in (401, 403)
    r = c.post(url, headers={"X-AquaScope-Reveal-Key": SEC.reveal_key()})
    assert r.status_code == 200 and r.json()["ground_truth"]["family"] == "leak" and r.json()["ground_truth"]["location"].startswith("P")
