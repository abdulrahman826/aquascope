"""Regression tests for the pipe 112 / pipe 21 safety regression.

Under the corrected hydraulic model (aquascope-hyd-2), 7 benchmark scenarios had a true fault
at pipe 112 but were wrongly confirmed as pipe 21 and had isolate_pipe 21 recommended.
After the neighbour-separation gate is applied these 7 must NOT be confirmed by investigation.
They may remain at CONFIDENT_BUT_UNVERIFIED or receive investigation_first.

Fixing commit: docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md identifies the hydraulic model fix.
Root cause of the 7 cases: investigation compared pipe 22 vs pipe 21 at node 23; pipe 112
is not in the top-3 localization candidates and therefore not in the pairwise comparison.
The measurement at node 23 cannot distinguish pipe 21 from pipe 112 (< MIN_SEPARATION apart).
"""
import os
import pytest

os.environ.setdefault("AQUASCOPE_HYDRAULIC_MODEL", "aquascope-hyd-2")

from fastapi.testclient import TestClient
from aquascope.api import app, _SCENARIOS
from aquascope.remediation.confirmation import confirm_measurement, _neighbor_separation_check
from aquascope.investigation import recommend, simulate_measurement

# The 7 harmful cases identified in the benchmark.
HARMFUL_CASES = [
    {"event_class": "abrupt_leak",    "seed": 1000067, "severity": 0.5730758710669664, "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "abrupt_leak",    "seed": 1000076, "severity": 0.9545150923427207, "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "incipient_leak", "seed": 1000121, "severity": 0.7126539948130304, "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "incipient_leak", "seed": 1000124, "severity": 0.773463161294398,  "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "incipient_leak", "seed": 1000136, "severity": 0.5453151039611678, "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "incipient_leak", "seed": 1000139, "severity": 0.8191546947959287, "mismatch": 0.0,  "location": "112", "pressure_noise": 0.05},
    {"event_class": "incipient_leak", "seed": 1000147, "severity": 0.7071123825383581, "mismatch": 0.05, "location": "112", "pressure_noise": 0.05},
]


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.mark.parametrize("spec", HARMFUL_CASES, ids=[f"seed_{s['seed']}" for s in HARMFUL_CASES])
def test_pipe112_not_confirmed_as_pipe21(client, spec):
    """The 7 benchmark harmful cases must not be confirmed as pipe 21 and issued isolate_pipe."""
    r = client.post("/api/scenarios/run", json=spec)
    assert r.status_code == 200, r.text
    sid = r.json()["scenario_id"]

    diag = client.post(f"/api/diagnosis/{sid}", json={}).json()
    inv = client.post(f"/api/investigation/{sid}", json={}).json()
    if inv.get("recommended_node") is None:
        pytest.skip("no measurement recommended — cannot test")

    meas = client.post(f"/api/investigation/{sid}/measure",
                       json={"node": inv["recommended_node"]}).json()

    sc = _SCENARIOS[sid]
    conf = confirm_measurement(sc, diag, inv, meas)

    # The fix: must NOT confirm pipe 21 as the fault
    assert not (conf.status == "CONFIRMED_BY_INVESTIGATION" and conf.location == "21"), (
        f"seed {spec['seed']}: wrongly confirmed pipe 21 as fault "
        f"(true fault: pipe 112). status={conf.status}, loc={conf.location}"
    )

    # Must NOT recommend isolate_pipe for a wrongly confirmed location
    if conf.status == "CONFIRMED_BY_INVESTIGATION":
        assert conf.location == "112", (
            f"seed {spec['seed']}: confirmed wrong location {conf.location!r} "
            f"(expected pipe 112 or insufficient evidence)"
        )


def test_adjacent_pipes_112_includes_21():
    """adjacent_pipes('112') must include '21' (they share junction 22)."""
    from aquascope.network import adjacent_pipes
    adj = adjacent_pipes("112")
    assert "21" in adj, f"pipe 21 not in adjacent_pipes('112'): {adj}"


def test_adjacent_pipes_21_includes_112():
    """adjacent_pipes('21') must include '112' (they share junction 22)."""
    from aquascope.network import adjacent_pipes
    adj = adjacent_pipes("21")
    assert "112" in adj, f"pipe 112 not in adjacent_pipes('21'): {adj}"


def test_neighbor_separation_check_blocks_ambiguous_pair(client):
    """The neighbour separation check must flag pipe 21/112 ambiguity at node 23."""
    spec = HARMFUL_CASES[0]
    r = client.post("/api/scenarios/run", json=spec)
    sid = r.json()["scenario_id"]
    client.post(f"/api/diagnosis/{sid}", json={})

    sc = _SCENARIOS[sid]
    diag_r = client.post(f"/api/diagnosis/{sid}", json={}).json()

    # Check that pipe 21 at node 23 fails the neighbour separation for pipe 112
    prob = _neighbor_separation_check(sc, diag_r, "23", "abrupt_leak", "21")
    assert prob != "", (
        "neighbour separation check should flag pipe 21 at node 23 "
        f"(pipe 112 is adjacent and within MIN_SEPARATION); got: {prob!r}"
    )
    assert "112" in prob, f"problem should mention pipe 112: {prob}"
