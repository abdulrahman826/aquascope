"""Regression tests for the pipe 112 / pipe 21 safety regression.

Under the corrected hydraulic model (aquascope-hyd-2), 7 benchmark scenarios had a true fault
at pipe 112 but were wrongly confirmed as pipe 21 and had isolate_pipe 21 recommended.
None of these 7 may be confirmed as pipe 21. They may remain at CONFIDENT_BUT_UNVERIFIED or receive
investigate_first.

Root cause: the K-way check weighed only the top three leak locations, so pipe 112 was never considered, and a
reading at junction 23 barely separates pipes 21 and 112 (both end at junction 22). Fixed by the complete-family
K-way check (612929a, docs/audit/PIPE_112_CONFIRMATION_FIX.md). These tests were added with the neighbour-separation
gate (f1695c9), which was later removed; they still pass without it.
"""
import os
import pytest

os.environ.setdefault("AQUASCOPE_HYDRAULIC_MODEL", "aquascope-hyd-2")

from fastapi.testclient import TestClient
from aquascope.api import app, _SCENARIOS
from aquascope.remediation.confirmation import confirm_measurement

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

