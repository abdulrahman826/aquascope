import numpy as np
import pandas as pd
import pytest

from aquascope import config as C, models
from aquascope.diagnosis import decide, diagnose_scenario
from aquascope.features import extract, feature_names
from aquascope.simulation import ScenarioSpec, run_scenario


def _sc(cls, **kw):
    return run_scenario(ScenarioSpec(event_class=cls, seed=kw.pop("seed", 21), mismatch=kw.pop("mismatch", 0.0), **kw))


def test_feature_dimensions():
    x, f = extract(_sc("normal")["telemetry"])
    assert x.shape == (len(feature_names()),) and np.isfinite(x).all()
    assert list(f) == feature_names() or set(f) == set(feature_names())


def test_model_loads_and_schema_validated(monkeypatch):
    b = models.bundle()
    assert b["feature_names"] == feature_names() and b["classes"] == C.CLASSES
    monkeypatch.setattr(models, "_BUNDLE", None)
    monkeypatch.setattr(models, "feature_names", lambda: ["something_else"])
    with pytest.raises(RuntimeError, match="schema"):
        models.bundle()
    monkeypatch.setattr(models, "_BUNDLE", None)


def test_prediction_schema():
    d = diagnose_scenario(_sc("abrupt_leak", location="122", severity=0.8))
    assert d["status"] in {"CONFIDENT", "AMBIGUOUS_DIAGNOSIS", "INSUFFICIENT_EVIDENCE"}
    assert set(d["all_approaches"]) == {"physics", "random_forest", "hybrid"}
    for a, p in d["all_approaches"].items():
        assert abs(sum(p.values()) - 1) < 1e-3, a
    h = d["hypotheses"]
    assert [x["probability"] for x in h] == sorted([x["probability"] for x in h], reverse=True)
    for x in h:
        assert {"supporting_evidence", "contradicting_evidence", "candidate_locations"} <= set(x)


def test_missing_or_short_sensor_rejected():
    sc = _sc("normal")
    tel = {"time": sc["telemetry"]["time"], "pressure": dict(sc["telemetry"]["pressure"]), "flow": sc["telemetry"]["flow"]}
    del tel["pressure"]["22"]
    with pytest.raises(ValueError, match="missing pressure sensor '22'"):
        extract(tel)
    tel["pressure"]["22"] = [1.0] * 10
    with pytest.raises(ValueError, match="need"):
        extract(tel)


def _tel(sc):
    t = sc["telemetry"]
    return {"time": list(t["time"]), "pressure": {k: list(v) for k, v in t["pressure"].items()},
            "flow": {k: list(v) for k, v in t["flow"].items()}}


@pytest.mark.parametrize("kind,sensor,bad", [
    ("flow", "9", float("nan")), ("flow", "110", float("inf")), ("flow", "9", None),
    ("pressure", "22", None), ("pressure", "31", float("-inf"))])
def test_non_finite_reading_refused_not_imputed(kind, sensor, bad):
    # Before this check, inf in a flow series was diagnosed as if valid, and NaN was refused only by accident
    # (sklearn's stacker rejecting NaN). Unavailable readings must never be silently absorbed.
    from aquascope.features import TelemetryError
    tel = _tel(_sc("abrupt_leak", location="31", severity=0.5))
    tel[kind][sensor][120] = bad
    with pytest.raises(TelemetryError, match=f"non-finite {kind}.*'{sensor}'"):
        extract(tel)


@pytest.mark.parametrize("mutate", [
    lambda t: t.__setitem__("time", [x + C.DAY for x in t["time"]]),     # stale / shifted window
    lambda t: t.__setitem__("time", [0] * len(t["time"])),               # broken clock
    lambda t: t.__setitem__("time", t["time"][:100]),                    # truncated time axis
    lambda t: t.pop("time")])
def test_off_grid_time_axis_refused(mutate):
    from aquascope.features import TelemetryError
    tel = _tel(_sc("normal"))
    mutate(tel)
    with pytest.raises(TelemetryError, match="time axis"):
        extract(tel)


def test_frozen_flow_meter_refused_but_pump_off_zeros_accepted():
    # A stale pump-flow reading held from 54 h was diagnosed as incipient_leak in 503/600 fresh-test scenarios and led to
    # one unnecessary pipe isolation (scripts/sensor_dropout_study.py). Frozen pressure stays a diagnosable class.
    from aquascope.features import TelemetryError
    sc = _sc("normal")
    tel = _tel(sc)
    q = tel["flow"]["9"]
    assert sum(v == 0 for v in q) >= 6                       # the pump is off for long stretches: exact zeros are fine
    extract(tel)
    i = next(i for i in range(108, 140) if q[i] != 0)
    tel["flow"]["9"][i:] = [q[i]] * (len(q) - i)
    with pytest.raises(TelemetryError, match="flow sensor '9'.*frozen"):
        extract(tel)
    tel = _tel(sc)
    tel["pressure"]["22"][108:] = [tel["pressure"]["22"][108]] * (len(tel["pressure"]["22"]) - 108)
    _, f = extract(tel)                                       # frozen pressure -> features, not a refusal
    assert f["stuck_22"] > 0.3


@pytest.mark.parametrize("drop", [("pressure", "11"), ("flow", "110"), ("pressure", None), ("flow", None)])
def test_sensor_dropout_returns_422_on_every_decision_route(drop):
    from fastapi.testclient import TestClient
    from aquascope import api
    sc = _sc("abrupt_leak", location="31", severity=0.5)
    kind, sensor = drop
    sc["telemetry"] = _tel(sc)
    if sensor is None:
        sc["telemetry"][kind] = {}
    else:
        del sc["telemetry"][kind][sensor]
    sid = "dropout-test-" + kind + (sensor or "all")
    api._SCENARIOS[sid] = sc | {"scenario_id": sid}
    try:
        with TestClient(api.app, raise_server_exceptions=False) as c:
            for route in (f"/api/diagnosis/{sid}", f"/api/investigation/{sid}", f"/api/remediation/{sid}/confirm"):
                r = c.post(route, json={})
                assert r.status_code == 422, (route, r.status_code, r.text)
                assert r.json()["error"]["code"] == "invalid_telemetry"
            assert c.post(f"/api/remediation/{sid}/plan", json={}).status_code != 200   # nothing confirmed, no plan
    finally:
        api._SCENARIOS.pop(sid, None)


def test_abstention_logic():
    p = np.zeros(len(C.CLASSES))
    p[:3] = [0.9, 0.05, 0.05]
    assert decide(p, 0.8)[0] == "CONFIDENT"
    p[:3] = [0.5, 0.4, 0.1]
    assert decide(p, 0.8)[0] == "AMBIGUOUS_DIAGNOSIS"
    p = np.full(len(C.CLASSES), 1 / len(C.CLASSES))
    assert decide(p, 0.8)[0] == "INSUFFICIENT_EVIDENCE"


@pytest.mark.parametrize("cls,loc,family", [("sensor_bias", "22", "sensor"), ("abrupt_leak", "122", "leak"),
                                            ("sensor_stuck", "13", "sensor"), ("abrupt_leak", "31", "leak")])
def test_sensor_fault_vs_leak_family(cls, loc, family):
    d = diagnose_scenario(_sc(cls, location=loc, severity=0.9))
    assert d["hypotheses"][0]["family"] == family, d["hypotheses"][:2]


def test_selected_approach_matches_rule_output():
    import json
    from aquascope.diagnosis import SELECTION_PATH
    if not SELECTION_PATH.exists():
        pytest.skip("evaluation not run")
    sel = json.loads(SELECTION_PATH.read_text())
    expected = "hybrid" if all(sel["checks"].values()) else sel["best_single"]
    assert sel["selected"] == expected


def test_threshold_selection_uses_target():
    rng = np.random.default_rng(0)
    p = rng.dirichlet(np.ones(4), 400)
    y = p.argmax(1)  # always correct -> lowest threshold accepted
    assert models.choose_threshold(p, y) == 0.30
    assert models.choose_threshold(p, (y + 1) % 4) == 0.99  # always wrong -> abstain
