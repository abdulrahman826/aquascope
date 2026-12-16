"""Fixes after M4: telemetry pump-speed calibration, verification measurement, K-way confirmation, policy, fresh test set."""
import pandas as pd
import pytest

from aquascope.dataset import load
from aquascope.diagnosis import diagnose_scenario
from aquascope.investigation import _state_key, simulate_measurement
from aquascope.remediation import config as R
from aquascope.remediation import confirmation as K
from aquascope.remediation.evaluate import FRESH2_SEED_BASE, FRESH_SEED_BASE, fresh_test_rows
from aquascope.remediation.rank import estimate_pump_speed
from aquascope.remediation.select_policy import grid
from aquascope.investigation import recommend
from aquascope.remediation.verification import family_states, kway_posterior, verification_measurement
from aquascope.simulation import ScenarioSpec, run_scenario, using_hydraulic_model, valid_locations


@pytest.mark.parametrize("mm", [0.0, 0.05, 0.15])
@pytest.mark.parametrize("sev", [0.0, 0.6, 1.0])
def test_pump_speed_calibration(mm, sev):
    """Calibrated speed within 0.02 of truth (measured max error 0.012 across these 9 cases)."""
    sc = run_scenario(ScenarioSpec(event_class="pump_disturbance", seed=31, severity=sev, mismatch=mm))
    sp, note = estimate_pump_speed(sc["telemetry"], sc["ground_truth"]["start_time"])
    assert abs(sp - sc["ground_truth"]["physical_parameters"]["speed"]) < 0.02 and "calibrated" in note


def test_pump_speed_on_healthy_network_is_nominal():
    sc = run_scenario(ScenarioSpec(event_class="normal", seed=31, mismatch=0.0))
    sp, _ = estimate_pump_speed(sc["telemetry"], 36 * 3600)
    assert sp >= 0.99


@pytest.fixture(scope="module")
def confident_pump():
    sc = run_scenario(ScenarioSpec(event_class="pump_disturbance", seed=31, severity=0.6, mismatch=0.05))
    return sc, diagnose_scenario(sc)


def test_verification_measurement_equal_priors(confident_pump):
    sc, d = confident_pump
    v = verification_measurement(sc, d)
    assert len(v["hypotheses"]) == 2 and all(h["probability"] == 0.5 for h in v["hypotheses"])
    assert v["hypotheses"][0]["event_class"] == d["hypotheses"][0]["event_class"]
    seps = [c["separation"] for c in v["candidates"]]
    assert seps == sorted(seps, reverse=True)
    if v["recommended_node"]:
        m = simulate_measurement(sc, v, v["recommended_node"])
        cd = K.confirm_measurement(sc, d, v, m)
        assert cd.status in ("CONFIRMED_BY_INVESTIGATION", "INSUFFICIENT_EVIDENCE")


def test_kway_posterior_is_a_probability(confident_pump):
    sc, d = confident_pump
    win = _state_key({"event_class": "pump_disturbance", "location": "9"})
    k = kway_posterior(sc, d, "10", 100.0, win)
    assert 2 <= k["n_states"] <= 6 and 0.0 <= k["posterior"] <= 1.0
    assert kway_posterior(sc, d, "10", 100.0, ("leak", "nonexistent"))["posterior"] == 0.0


def test_policy_grid_and_configured_policy():
    s = pd.DataFrame([
        {"meas_route": "investigation", "meas_posterior": 0.999, "meas_abs_z_winner": 0.5, "meas_separation": 4.0,
         "meas_consistent": True, "meas_kway_posterior": 0.9, "meas_state_correct": True, "true_class": "abrupt_leak"},
        {"meas_route": "investigation", "meas_posterior": 0.999, "meas_abs_z_winner": 0.5, "meas_separation": 4.0,
         "meas_consistent": True, "meas_kway_posterior": 0.3, "meas_state_correct": False, "true_class": "abrupt_leak"},
    ])
    g = grid(s)
    row = g[(g.min_posterior == 0.95) & (g.max_z == 3.0) & (g.min_kway_posterior == 0.5)].iloc[0]
    assert row.n_confirmed == 1 and row.n_wrong == 0
    assert R.CONFIRMATION_MIN_KWAY_POSTERIOR == 0.5        # value selected on validation (docs/remediation_fixes.md)


def test_fresh_test_set_is_disjoint_and_reproducible():
    rows = fresh_test_rows()
    seeds = {r["seed"] for r in rows}
    assert len(rows) == 600 and len(seeds) == 600 and min(seeds) >= FRESH_SEED_BASE
    assert not seeds & set(load().seed)
    leak_locs = {r["location"] for r in rows if r["label"] in ("abrupt_leak", "incipient_leak")}
    assert leak_locs == {"112", "121", "31"}                   # held-out test pipes only
    assert rows == fresh_test_rows()


def test_fresh_test_2_is_disjoint_from_everything():
    rows = fresh_test_rows(seed_base=FRESH2_SEED_BASE, split="fresh_test_2")
    seeds = {r["seed"] for r in rows}
    assert len(seeds) == 600 and min(seeds) >= FRESH2_SEED_BASE
    assert not seeds & set(load().seed) and not seeds & {r["seed"] for r in fresh_test_rows()}
    assert {r["split"] for r in rows} == {"fresh_test_2"}


def test_family_states_cover_every_leak_location():
    sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=31, severity=0.6, mismatch=0.0, location="112"))
    d = diagnose_scenario(sc)
    fits = d["physics"]["location_fits"]["leak"]
    assert {f["location"] for f in fits} == set(valid_locations("abrupt_leak"))
    assert len(fits) == 11 and len(d["physics"]["localization"]["leak"]) == 5     # localisation output unchanged
    extra = family_states(d, ("leak", fits[0]["location"]), {("leak", fits[0]["location"])})
    assert {st["key"][1] for st in extra} == {f["location"] for f in fits[1:]}
    assert family_states(d, ("pump_disturbance", "9"), set()) == []
    assert family_states(d, ("nominal", ()), set()) == []


def test_pipe_112_leak_is_not_confirmed_as_pipe_21():
    """Regression (corrected model): one reading at junction 23 cannot separate leaks on pipes 21 and 112 (both end at
    junction 22). Before the complete-family K-way check this scenario was CONFIRMED as pipe 21 and pipe 21 isolated."""
    with using_hydraulic_model("aquascope-hyd-2"):
        sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=1000067, severity=0.5730758710669664,
                                       mismatch=0.0, location="112"))
        d = diagnose_scenario(sc)
        rec = recommend(sc, d)
        assert rec["recommended_node"] == "23"
        m = simulate_measurement(sc, rec, "23")
        assert m["resolved_location"] == "21"                 # the two-hypothesis reading still points at 21 ...
        cd = K.confirm_measurement(sc, d, rec, m)
    assert cd.status == "INSUFFICIENT_EVIDENCE" and "K-way" in cd.reason   # ... but the K-way check now blocks it


def test_second_reading_blocks_the_residual_112_case():
    """Regression (corrected model, fresh_test_2 case 03b48e8364): the first reading at junction 23 favours pipe 21
    (K-way 0.555). The second separating reading, at junction 21, fits pipe 112 and rejects pipe 21."""
    with using_hydraulic_model("aquascope-hyd-2"):
        sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=2000067, severity=0.9115497860292198,
                                       mismatch=0.0, location="112"))
        d = diagnose_scenario(sc)
        rec = recommend(sc, d)
        m = simulate_measurement(sc, rec, rec["recommended_node"])
        assert (m["node"], m["resolved_location"]) == ("23", "21")
        kw = kway_posterior(sc, d, m["node"], m["reading_m"], ("leak", "21"), followup=True)
        cd = K.confirm_measurement(sc, d, rec, m)
    assert kw["single_posterior"] >= 0.5                       # one reading alone would have confirmed pipe 21
    assert kw["followup"]["node"] == "21" and kw["followup"]["rival"] == ["leak", "112"]
    assert kw["posterior"] < 0.5 and abs(kw["followup"]["z_winner"]) > R.CONFIRMATION_MAX_Z
    assert cd.status == "INSUFFICIENT_EVIDENCE" and "second reading" in cd.reason


def test_demo_leak_is_still_confirmed_with_a_second_reading():
    """The guided-demo leak preset (pipe 121) is confirmed, and the second reading is reported in the evidence."""
    with using_hydraulic_model("aquascope-hyd-2"):
        sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=108, severity=0.5, mismatch=0.05,
                                       pressure_noise=0.05, location="121"))
        d = diagnose_scenario(sc)
        rec = recommend(sc, d)
        cd = K.confirm_measurement(sc, d, rec, simulate_measurement(sc, rec, rec["recommended_node"]))
    assert (cd.status, cd.location) == ("CONFIRMED_BY_INVESTIGATION", "121")
    assert any(e.startswith("second reading") for e in cd.evidence)


def test_single_reading_k_way_is_unchanged_without_followup(confident_pump):
    sc, d = confident_pump
    win = _state_key({"event_class": "pump_disturbance", "location": "9"})
    a = kway_posterior(sc, d, "10", 100.0, win)
    b = kway_posterior(sc, d, "10", 100.0, win, followup=True)
    assert a["followup"] is None and a["posterior"] == a["single_posterior"] == b["single_posterior"]
