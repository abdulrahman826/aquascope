"""Hydraulic model versions (docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md).

aquascope-hyd-2 (default) must make a leak scenario identical to the fault-free network until the leak starts, at
every mismatch level, and must leave every non-leak scenario byte-identical to the legacy model. aquascope-hyd-1
must keep reproducing the historical (defective) behaviour, because the frozen benchmark was generated with it.
"""
import json

import numpy as np
import pytest
from epanet_plus import EpanetConstants
from epyt_flow.simulation import ScenarioSimulator

from aquascope import config as C
from aquascope import simulation as S
from aquascope.remediation import simulate as RS

START = 144000


def _pre_post(model: str, pipe: str, mismatch: float):
    with S.using_hydraulic_model(model):
        free = S.hydraulic_run([], mismatch, mismatch_seed=7)
        leak = S.hydraulic_run(S.hydraulic_events("abrupt_leak", pipe, START, S.severity_params("abrupt_leak", 0.5)),
                               mismatch, mismatch_seed=7)
    pre = free["time"] < START
    d = np.array([np.abs(free["pressure"][j] - leak["pressure"][j]) for j in C.JUNCTIONS])
    return d[:, pre].max(), d[:, ~pre].max(), leak


def test_default_is_corrected():
    assert S.hydraulic_model() == S.HYD_CORRECTED


@pytest.mark.parametrize("pipe", ["10", "31", "121"])
@pytest.mark.parametrize("mismatch", [0.0, 0.15])
def test_corrected_leak_is_invisible_before_onset_and_active_after(pipe, mismatch):
    pre, post, leak = _pre_post(S.HYD_CORRECTED, pipe, mismatch)
    assert pre < 1e-3, f"pre-onset deviation {pre:.4f} m: the network changed before the leak started"
    assert post > 1.0, "the leak must change pressures after its start time"
    lf = np.asarray(leak["leak_flow"])
    t = leak["time"]
    assert np.abs(lf[t < START]).max() < 1e-6 and lf[t >= START].max() > 0.1


def test_legacy_model_still_reproduces_the_historical_split_defect():
    pre, _, _ = _pre_post(S.HYD_LEGACY, "31", 0.0)
    assert pre > 0.3   # 0.454 m at junction 32 (doubled pipe 31): kept only to reproduce the frozen benchmark


def test_corrected_split_halves_the_pipe_length():
    with S.using_hydraulic_model(S.HYD_CORRECTED), ScenarioSimulator(scenario_config=S._base_config()) as sim:
        api = sim.epanet_api
        L0 = api.getlinkvalue(api.get_link_idx("31"), EpanetConstants.EN_LENGTH)
        sim.add_leakage(S.leak_event("abrupt", link_id="31", diameter=0.02, start_time=START, end_time=C.SIM_DURATION))
        a = api.getlinkvalue(api.get_link_idx("31"), EpanetConstants.EN_LENGTH)
        b = api.getlinkvalue(api.get_link_idx("leak_pipe_31"), EpanetConstants.EN_LENGTH)
    assert a == pytest.approx(L0 / 2) and b == pytest.approx(L0 / 2)


@pytest.mark.parametrize("cls", ["normal", "valve_disturbance", "demand_anomaly", "sensor_drift", "pump_disturbance"])
def test_non_leak_scenarios_are_identical_under_both_models(cls):
    spec = S.ScenarioSpec(event_class=cls, seed=1234, severity=0.6, mismatch=0.15)
    out = []
    for m in S.HYDRAULIC_MODELS:
        with S.using_hydraulic_model(m):
            sc = S.run_scenario(spec)
        sc["metadata"].pop("runtime_s")
        sc["hidden_state"].pop("hydraulic_model")
        out.append(json.dumps(sc, sort_keys=True))
    assert out[0] == out[1]


def test_remediation_run_uses_the_same_corrected_true_network():
    spec = S.ScenarioSpec(event_class="abrupt_leak", location="121", seed=55, severity=0.5, mismatch=0.05)
    f = RS.fault_from_spec(spec)
    w = RS.run(f, RS.Intervention(), mismatch=0.05, seed=55)
    sc = S.run_scenario(spec)
    n = len(sc["telemetry"]["time"])
    for j in C.JUNCTIONS:       # the 96 h pressure-driven run is a different demand model: compare before onset only
        pre = np.asarray(sc["telemetry"]["time"]) < f.start_time
        assert np.allclose(np.asarray(sc["hidden_state"]["pressure"][j])[:n][pre], w["pressure"][j][:n][pre],
                           atol=0.6), j


def test_hidden_state_records_model_flows_and_leak_flow():
    sc = S.run_scenario(S.ScenarioSpec(event_class="abrupt_leak", location="31", seed=9, severity=0.5, mismatch=0.0))
    hs = sc["hidden_state"]
    assert hs["hydraulic_model"] == S.HYD_CORRECTED
    assert set(C.PIPES + [C.PUMP_ID]) <= set(hs["flow"]) and "leak_pipe_31" in hs["flow"]
    assert len(hs["leak_flow_L_s"]) == len(sc["telemetry"]["time"])
    normal = S.run_scenario(S.ScenarioSpec(event_class="normal", seed=9))
    assert normal["hidden_state"]["leak_flow_L_s"] is None


def test_unknown_model_is_refused(monkeypatch):
    monkeypatch.setenv("AQUASCOPE_HYDRAULIC_MODEL", "something-else")
    with pytest.raises(S.SimulationError):
        S.hydraulic_model()


def test_cached_scenario_from_another_model_is_refused(monkeypatch):
    from fastapi.testclient import TestClient
    from aquascope import api
    c = TestClient(api.app)
    spec = {"event_class": "abrupt_leak", "location": "31", "seed": 4242, "severity": 0.5}
    monkeypatch.setenv("AQUASCOPE_HYDRAULIC_MODEL", S.HYD_LEGACY)
    sid = c.post("/api/scenarios/run", json=spec).json()["scenario_id"]
    monkeypatch.setenv("AQUASCOPE_HYDRAULIC_MODEL", S.HYD_CORRECTED)
    r = c.post(f"/api/diagnosis/{sid}", json={})
    assert r.status_code == 409 and "hydraulic model" in r.json()["error"]["message"]
