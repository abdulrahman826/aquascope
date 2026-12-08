import copy

import numpy as np
import pytest
from fastapi.testclient import TestClient

from aquascope import api, investigation_v2 as V2
from aquascope.diagnosis import diagnose_scenario
from aquascope.simulation import ScenarioSpec, run_scenario

CFG = V2.CONFIG | {"gate_aware": False}


@pytest.fixture(scope="module")
def leak():
    sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=108, severity=0.5, mismatch=0.05, location="121"))
    return sc, diagnose_scenario(sc)


def _U(K, lw=4.0, ld=0.5):
    U = np.full((K + 1, K + 1), -lw)
    np.fill_diagonal(U[:K, :K], 1.0)
    U[K, :] = -ld
    return U


def test_value_of_perfect_and_useless_information():
    p = np.array([0.5, 0.5, 0.0])
    V0 = float((_U(2) @ p).max())                                  # abstain (-0.5) beats a coin-flip action (-1.5)
    V_sep, eig_sep = V2._node_value(np.array([0.0, 50.0, 25.0]), np.array([0.1, 0.1, 3.0]), p, _U(2), CFG, 2)
    V_same, eig_same = V2._node_value(np.array([0.0, 0.0, 0.0]), np.array([0.1, 0.1, 3.0]), p, _U(2), CFG, 2)
    assert V_sep == pytest.approx(1.0, abs=1e-6) and eig_sep == pytest.approx(1.0, abs=1e-3)
    assert V_same == pytest.approx(V0, abs=1e-9) and eig_same == pytest.approx(0.0, abs=1e-9)


def test_information_gain_is_not_decision_value():
    # one state certain: a reading cannot change the decision (EVSI 0) yet entropy can still fall for a tiny competitor
    p = np.array([0.98, 0.02, 0.0])
    V0 = float((_U(2) @ p).max())
    V, eig = V2._node_value(np.array([0.0, 50.0, 25.0]), np.array([0.1, 0.1, 3.0]), p, _U(2), CFG, 2)
    assert eig > 0.1 and V - V0 == pytest.approx(0.02 * (1 + 4.0), abs=1e-6)


def test_plan_is_deterministic_and_rule_is_consistent(leak):
    sc, d = leak
    a, b = V2.plan(sc, d), V2.plan(sc, d)
    assert a == b and a["status"] == "EXPERIMENTAL" and "Experimental method." in a["limitations"]
    best = max(a["candidates"], key=lambda c: c["net_value"])
    if a["decision"] == "measure":
        assert a["recommended_node"] == best["node"] and best["evsi"] > best["cost_utility"]
    else:
        assert all(c["evsi"] <= c["cost_utility"] for c in a["candidates"][:1])
    assert all("expected_information_gain_bits_diagnostic_only" in c for c in a["candidates"])


def test_planner_never_reads_hidden_state(leak):
    sc, d = leak
    blind = copy.deepcopy(sc)
    blind.pop("hidden_state"); blind.pop("ground_truth", None)
    for ov in ({"gate_aware": False}, {"gate_aware": True}):
        assert V2.plan(blind, d, ov) == V2.plan(sc, d, ov)


def test_higher_cost_never_makes_measuring_more_attractive(leak):
    sc, d = leak
    lo, hi = V2.plan(sc, d, {"cost_multiplier": 0.5}), V2.plan(sc, d, {"cost_multiplier": 2.0})
    nv = lambda p: {c["node"]: c["net_value"] for c in p["candidates"]}
    assert all(nv(hi)[n] <= nv(lo)[n] for n in nv(lo))


def test_adapter_goes_through_existing_gate(leak, monkeypatch):
    from aquascope.remediation import confirmation as K
    sc, d = leak
    real, calls = K.confirm_measurement, []
    def spy(*a):
        calls.append(real(*a)); return calls[-1]
    monkeypatch.setattr(K, "confirm_measurement", spy)
    p = V2.plan(sc, d, {"gate_aware": True})
    m = V2.measure_and_confirm(sc, d, p)
    if m["advisory_only"]:
        assert not m["confirmation"].unlocks_hydraulic and not calls
    else:
        assert len(calls) == 1 and m["confirmation"] is calls[0]      # the unchanged gate decided, nothing else


def test_v2_route_is_advisory_and_audited():
    with TestClient(api.app) as c:
        sid = c.post("/api/scenarios/run", json={"event_class": "abrupt_leak", "seed": 108, "severity": 0.5,
                                                 "mismatch": 0.05, "location": "121"}).json()["scenario_id"]
        r = c.post(f"/api/investigation/{sid}/v2")
        assert r.status_code == 200 and r.headers["x-aquascope-audit"] == "persisted"
        body = r.json()
        assert body["status"] == "EXPERIMENTAL" and "Advisory recommendation." in body["limitations"]
        assert "hidden_state" not in r.text and "ground_truth" not in r.text
        rec = [x for x in c.get(f"/api/audit/{sid}").json()["records"] if x["payload"]["route"].endswith("/v2")][0]
        assert rec["origin"] == "model_generated" and "Experimental method." in rec["limitations"]
