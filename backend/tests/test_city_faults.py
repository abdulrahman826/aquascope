"""R1.2 / R1.3: four fault families on the City network; sensor faults live in the measurement layer only; units and missing values."""
import numpy as np
import pytest

from aquascope.city import config as K, network as N
from aquascope.city.sim import ScenarioSpec, run_scenario, valid_locations

FAMILIES = {"leak": ["abrupt_leak", "incipient_leak"], "sensor": ["sensor_bias", "sensor_drift", "sensor_stuck", "sensor_dropout"],
            "pump": ["pump_outage", "pump_degraded"], "demand": ["demand_increase", "demand_decrease", "demand_local"]}
_cache: dict = {}


def run(cls, seed=11, sev=0.7, **kw):
    key = (cls, seed, sev, tuple(sorted(kw.items())))
    if key not in _cache:
        _cache[key] = run_scenario(ScenarioSpec(event_class=cls, seed=seed, severity=sev, **kw))
    return _cache[key]


def obs_hid(r):
    """Observed (faulty) and true hidden series of the faulted sensor, pressure or flow."""
    sid = r["ground_truth"]["location"]; cfg = N.sensors_by_id()[sid]
    if cfg["type"] == "pressure":
        return np.asarray(r["telemetry"]["pressure"][sid], float), np.asarray(r["hidden_state"]["pressure"][cfg["node"]], float)
    return np.asarray(r["telemetry"]["flow"][sid], float), np.asarray(r["hidden_state"]["flow"][cfg["link"]], float)


def test_four_families_cover_all_twelve_classes():
    assert {f: [c for c in K.CLASSES if K.CLASS_FAMILY[c] == f] for f in FAMILIES} == FAMILIES
    assert len(K.CLASSES) == 12 and K.CLASSES[0] == "normal"


@pytest.mark.parametrize("cls", [c for cs in FAMILIES.values() for c in cs])
def test_every_scenario_carries_the_required_record_fields(cls):
    r = run(cls)
    gt = r["ground_truth"]
    assert r["scenario_id"] and r["model_id"] == K.MODEL_ID and r["telemetry_ref"].startswith("city/scenarios/")
    assert gt["family"] == K.CLASS_FAMILY[cls] and gt["subtype"] == cls
    assert gt["location"] in valid_locations(cls) and gt["severity"] == pytest.approx(0.7) and gt["start_time"] >= K.EVENT_START_MIN
    assert r["spec"]["seed"] == 11
    assert sum(gt["per_step_event_active"]) > 0


def test_scenarios_are_reproducible_and_seed_sensitive():
    a, b = run("abrupt_leak", seed=4), run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=4, severity=0.7))
    assert a["scenario_id"] == b["scenario_id"] and a["ground_truth"]["location"] == b["ground_truth"]["location"]
    assert np.array_equal(a["telemetry"]["pressure"]["PS01"], b["telemetry"]["pressure"]["PS01"], equal_nan=True)
    assert run("abrupt_leak", seed=5)["scenario_id"] != a["scenario_id"]


@pytest.mark.parametrize("cls", FAMILIES["sensor"])
def test_sensor_faults_do_not_change_hydraulic_state(cls):
    """Measurement-layer faults: the hidden hydraulic state equals the fault-free run for the same seed/mismatch."""
    r = run(cls)
    base = run("normal", seed=11, sev=0.7)
    for k, v in r["hidden_state"]["pressure"].items():
        assert np.allclose(v, base["hidden_state"]["pressure"][k], atol=1e-6)
    t0 = r["ground_truth"]["start_time"] // K.REPORT_STEP + 8
    obs, hid = obs_hid(r)
    assert np.nanmax(np.abs(obs[t0:] - hid[t0:])) > 0.1 or cls == "sensor_dropout"       # the faulty reading differs from the true state


def test_sensor_dropout_stays_missing_not_zero():
    r = run("sensor_dropout", sev=1.0)
    x, _ = obs_hid(r)
    assert np.isnan(x).sum() > 20 and not (x == 0).any()


def test_sensor_stuck_is_frozen_and_drift_grows():
    s = run("sensor_stuck"); x, _ = obs_hid(s)
    t0 = s["ground_truth"]["start_time"] // K.REPORT_STEP + 4
    assert np.ptp(x[t0:t0 + 40]) < 1e-9
    d = run("sensor_drift"); y, h = obs_hid(d)
    e = np.abs(y - h)
    assert e[-8:].mean() > e[d["ground_truth"]["start_time"] // K.REPORT_STEP + 4:][:8].mean()


def test_leak_pump_and_demand_change_hydraulic_state():
    n = run("normal", seed=11, sev=0.7)["hidden_state"]
    for cls in ("abrupt_leak", "pump_outage", "pump_degraded", "demand_increase", "demand_decrease", "demand_local"):
        h = run(cls)["hidden_state"]
        dev = max(float(np.max(np.abs(np.asarray(h["pressure"][k]) - np.asarray(n["pressure"][k])))) for k in h["pressure"])
        assert dev > 0.5, cls


def test_pump_outage_drives_pump_flow_to_zero_and_degraded_reduces_it():
    r = run("pump_outage"); p = r["ground_truth"]["location"]
    t1 = r["ground_truth"]["start_time"] // K.REPORT_STEP + 4
    assert np.nanmax(np.abs(np.asarray(r["hidden_state"]["flow"][p])[t1:])) < 1e-6
    d = run("pump_degraded"); q = d["ground_truth"]["location"]; n = run("normal", seed=11, sev=0.7)
    t2 = d["ground_truth"]["start_time"] // K.REPORT_STEP + 4
    assert np.mean(np.asarray(d["hidden_state"]["flow"][q])[t2:]) < np.mean(np.asarray(n["hidden_state"]["flow"][q])[t2:])


def test_demand_increase_raises_and_decrease_lowers_consumption():
    n = run("normal", seed=11, sev=0.7)["hidden_state"]["flow"]
    sup = lambda f: sum(np.asarray(f[p]) for p in N.pumps())
    t = lambda r: r["ground_truth"]["start_time"] // K.REPORT_STEP + 8
    up, dn = run("demand_increase"), run("demand_decrease")
    assert sup(up["hidden_state"]["flow"])[t(up):t(up) + 24].mean() > sup(n)[t(up):t(up) + 24].mean()
    assert sup(dn["hidden_state"]["flow"])[t(dn):t(dn) + 24].mean() < sup(n)[t(dn):t(dn) + 24].mean()


def test_units_are_metres_and_litres_per_second_and_timestamps_regular():
    r = run("abrupt_leak"); t = np.asarray(r["telemetry"]["time"])
    assert r["sensor_config"]["units"]["pressure"] == "m" and r["sensor_config"]["units"]["flow"] == "L/s"
    assert (np.diff(t) == K.REPORT_STEP).all() and len(t) == K.N_SAMPLES
    assert set(r["telemetry"]["pressure"]) == {s["id"] for s in N.pressure_sensors()}
    assert set(r["telemetry"]["flow"]) == {s["id"] for s in N.flow_sensors()}


def test_invalid_specs_are_rejected():
    with pytest.raises(Exception):
        ScenarioSpec(event_class="meteor", seed=1, severity=0.5)
    with pytest.raises(Exception):
        ScenarioSpec(event_class="abrupt_leak", seed=1, severity=0.5, location="P999")
    with pytest.raises(Exception):
        ScenarioSpec(event_class="abrupt_leak", seed=1, severity=2.0)
