"""R2: every diagnosis shows confidence and traceable evidence; disagreement and missing data are preserved; nothing is executed."""
import copy

import numpy as np
import pytest
from fastapi.testclient import TestClient

from aquascope.api import app
from aquascope.city import config as K, diagnosis as DG
from aquascope.city.features import END_MIN, TelemetryError
from aquascope.city.sim import ScenarioSpec, run_scenario

pytestmark = pytest.mark.skipif(not (K.CITY_ARTIFACTS / "fusion.json").exists(), reason="City models not trained (run models + nn_train + evaluate --split val)")
CASES = [("abrupt_leak", 31), ("pump_outage", 32), ("demand_increase", 33), ("sensor_bias", 34), ("normal", 35)]
_sc: dict = {}


def scenario(cls, seed):
    if (cls, seed) not in _sc:
        _sc[(cls, seed)] = run_scenario(ScenarioSpec(event_class=cls, seed=seed, severity=0.8))
    return _sc[(cls, seed)]


def tel(sc, end=252):
    t = sc["telemetry"]
    return {"time": np.asarray(t["time"])[:end], "pressure": {k: np.asarray(v)[:end] for k, v in t["pressure"].items()},
            "flow": {k: np.asarray(v)[:end] for k, v in t["flow"].items()}}


@pytest.mark.parametrize("cls,seed", CASES)
def test_every_diagnosis_has_confidence_evidence_alternatives_and_a_confirmed_action(cls, seed):
    d = DG.diagnose_telemetry(tel(scenario(cls, seed)), end=252)
    assert 0 <= d["confidence"]["percent"] <= 100 and "validation" in d["confidence"]["method"]
    assert abs(sum(d["confidence"]["family_probabilities"].values()) - 1) < 1e-3
    assert d["uncertainty"]["state"] in ("confident", "models_disagree", "low_confidence", "insufficient_data")
    assert d["recommendation"]["action"] in ("ACT-NOW", "INVESTIGATE", "ABSTAIN", "NO_ACTION")
    assert d["recommendation"]["operator_confirmation_required"] is True            # nothing is executed automatically
    assert d["evidence"] and all(e["source"] and e["text"] for e in d["evidence"])   # every item is traceable
    assert {m["id"] for m in d["models"]} == {"physics", "random_forest", "gnn_gru"} # each expert's own answer is preserved
    assert d["diagnosis_time"]["sample"] == 252 and "alternatives" in d


def test_the_diagnosis_does_not_read_samples_after_its_end():
    sc = scenario("pump_outage", 32)
    a = DG.diagnose_telemetry(tel(sc, 252), end=252)
    t = tel(sc, 288)
    for k in ("pressure", "flow"):
        for s in t[k]:
            t[k][s] = t[k][s].copy(); t[k][s][252:] = 999.0
    b = DG.diagnose_telemetry(t, end=252)
    assert a["family"] == b["family"] and a["confidence"]["percent"] == b["confidence"]["percent"]


def test_expert_disagreement_is_a_separate_uncertainty_state(monkeypatch):
    real = DG.expert_probas

    def split(feats, telemetry, use_nn=True, end=K.N_SAMPLES):
        probs, prov, nn = real(feats, telemetry, use_nn, end)
        probs = copy.deepcopy(probs)
        pump = np.full(len(K.CLASSES), 1e-4); pump[K.CLASSES.index("pump_outage")] = 1.0
        probs["gnn_gru"] = pump / pump.sum()
        return probs, prov, nn
    monkeypatch.setattr(DG, "expert_probas", split)
    d = DG.diagnose_telemetry(tel(scenario("abrupt_leak", 31)), end=252)
    assert d["uncertainty"]["state"] == "models_disagree" and d["uncertainty"]["experts_agree"] is False
    assert d["recommendation"]["action"] != "ACT-NOW"
    assert {m["id"]: m["family"] for m in d["models"]}["gnn_gru"] == "pump"          # the dissent is kept visible


def test_too_many_missing_sensors_abstain_instead_of_guessing():
    t = tel(scenario("abrupt_leak", 31))
    ids = list(t["pressure"]) + list(t["flow"])
    for s in ids[: int(0.6 * len(ids))]:
        k = "pressure" if s in t["pressure"] else "flow"
        t[k][s] = np.full_like(t[k][s], np.nan, dtype=float)
    d = DG.diagnose_telemetry(t, end=252)
    assert d["uncertainty"]["state"] == "insufficient_data" and d["recommendation"]["action"] == "ABSTAIN"


def test_diagnosis_requires_enough_history():
    with pytest.raises(TelemetryError):
        DG.diagnose_telemetry(tel(scenario("abrupt_leak", 31), END_MIN - 40), end=END_MIN - 40)


def test_diagnosis_endpoint_returns_the_same_schema():
    c = TestClient(app)
    sid = c.post("/api/city/scenarios", json={"event_class": "pump_outage", "seed": 32, "severity": 0.8}).json()["scenario_id"]
    r = c.post(f"/api/city/scenarios/{sid}/diagnose?end=252")
    assert r.status_code == 200 and r.json()["evidence"] and "truth" not in r.text and "ground_truth" not in r.text
