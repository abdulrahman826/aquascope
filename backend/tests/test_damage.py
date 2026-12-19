"""Pipe damage record: provenance, validation, units, hydraulic consistency and operator/facilitator truth separation."""
import json
import math

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from aquascope import config as C, damage as D
from aquascope.api import app
from aquascope.contract import package as P
from aquascope.simulation import ScenarioSpec, run_scenario, scenario_id

c = TestClient(app)
LEAK = dict(event_class="abrupt_leak", seed=5, severity=0.6)
_cache: dict = {}


def scen(**kw):
    key = json.dumps(kw, sort_keys=True)
    if key not in _cache:
        _cache[key] = run_scenario(ScenarioSpec(**kw))
    return _cache[key]


# ---------------------------------------------------------------- dimension model
def test_unknown_dimension_has_no_value_and_is_never_zero():
    u = D.Dimension()
    assert u.value is None and u.provenance is D.Provenance.UNKNOWN
    with pytest.raises(ValidationError):
        D.Dimension(value=0.0, provenance=D.Provenance.UNKNOWN)


def test_negative_dimensions_are_rejected():
    with pytest.raises(ValidationError):
        D.Dimension(value=-1.0, provenance=D.Provenance.SIMULATION_GROUND_TRUTH)
    with pytest.raises(ValueError):
        D.opening_area_mm2(-0.01)
    with pytest.raises(ValueError):
        D.rectangular_equivalent(-5, "burst")


def test_measured_and_estimated_need_a_source_and_estimates_may_carry_an_interval():
    with pytest.raises(ValidationError):
        D.Dimension(value=3.0, provenance=D.Provenance.MEASURED)
    m = D.Dimension(value=3.0, provenance=D.Provenance.MEASURED, source="calibrated inspection image 17")
    e = D.Dimension(value=3.0, provenance=D.Provenance.ESTIMATED, source="width model v0", uncertainty=(2.0, 5.0))
    assert m.provenance.value == "MEASURED" and e.provenance.value == "ESTIMATED" and e.uncertainty == (2.0, 5.0)
    with pytest.raises(ValidationError):                         # an interval is meaningless for ground truth / must contain the value
        D.Dimension(value=3.0, provenance=D.Provenance.SIMULATION_GROUND_TRUTH, uncertainty=(2.0, 5.0))
    with pytest.raises(ValidationError):
        D.Dimension(value=9.0, provenance=D.Provenance.ESTIMATED, source="x", uncertainty=(2.0, 5.0))


def test_area_and_rectangular_equivalent_are_exact():
    assert D.opening_area_mm2(0.0228) == pytest.approx(math.pi * 22.8 ** 2 / 4)
    for t, r in D.ASPECT_RATIO.items():
        L, W = D.rectangular_equivalent(400.0, t)
        assert L * W == pytest.approx(400.0) and L / W == pytest.approx(r)


def test_unit_conversions_net1_pressure_is_psi_and_head_is_metres():
    assert C.PRESSURE_UNIT == "psi"
    assert D.head_m_from_pipe_pressure(14.223343) == pytest.approx(10.0, rel=1e-6)    # 14.22 psi = 10 m of water
    assert D.orifice_discharge_L_s(1000.0, 10.0, cd=1.0) == pytest.approx(1000e-6 * math.sqrt(2 * 9.80665 * 10) * 1000)
    with pytest.raises(ValueError):
        D.orifice_discharge_L_s(100.0, -1.0)


def test_geometry_must_fit_the_pipe():
    rec = D.ground_truth_damage(scen(**LEAK, damage_type="transverse_crack"))
    bad = rec.model_dump(mode="json")
    bad["crack_length_mm"] = {"value": 0.95 * math.pi * rec.pipe_diameter_mm, "unit": "mm", "provenance": "SIMULATION_GROUND_TRUTH"}
    with pytest.raises(ValidationError):
        D.DamageRecord(**bad)


# ---------------------------------------------------------------- ground truth derivation
@pytest.mark.parametrize("dtype", ["longitudinal_crack", "transverse_crack", "burst"])
def test_generated_damage_is_ground_truth_with_matching_area_position_and_pipe(dtype):
    sc = scen(**LEAK, damage_type=dtype)
    rec = D.ground_truth_damage(sc)
    assert rec.pipe_id == sc["ground_truth"]["location"] and rec.damage_type == dtype and rec.status == "CONFIRMED_SIMULATED"
    for f in ("crack_length_mm", "crack_width_mm", "effective_opening_area_mm2", "longitudinal_position"):
        assert getattr(rec, f).provenance is D.Provenance.SIMULATION_GROUND_TRUTH
    assert rec.crack_length_mm.value * rec.crack_width_mm.value == pytest.approx(rec.effective_opening_area_mm2.value, rel=2e-3)
    assert rec.effective_opening_area_mm2.value == pytest.approx(D.opening_area_mm2(sc["ground_truth"]["physical_parameters"]["diameter_m"]), rel=1e-4)
    assert rec.longitudinal_position.value == 0.5
    assert rec.crack_depth_mm.provenance is D.Provenance.UNKNOWN          # depth is not simulated: never invented


def test_legacy_leak_without_damage_type_has_unknown_shape_but_known_area():
    rec = D.ground_truth_damage(scen(**LEAK))
    assert rec.damage_type == "unclassified"
    assert rec.crack_length_mm.value is None and rec.crack_width_mm.value is None
    assert rec.crack_length_mm.provenance is D.Provenance.UNKNOWN and rec.effective_opening_area_mm2.value > 0


def test_non_leak_scenarios_have_no_damage_record():
    assert D.ground_truth_damage(scen(event_class="normal", seed=5)) is None
    assert D.ground_truth_damage(scen(event_class="sensor_bias", seed=5, severity=0.5)) is None
    with pytest.raises(ValueError):
        ScenarioSpec(event_class="sensor_bias", damage_type="burst")


def test_existing_scenario_ids_are_unchanged_by_the_new_optional_field():
    assert scenario_id(ScenarioSpec(**LEAK)) == scenario_id(ScenarioSpec(**LEAK, damage_type=None))
    assert scenario_id(ScenarioSpec(**LEAK, damage_type="burst")) != scenario_id(ScenarioSpec(**LEAK))
    assert "damage_type" not in scen(**LEAK)["spec"] and scen(**LEAK, damage_type="burst")["spec"]["damage_type"] == "burst"


def test_hydraulic_consistency_is_reported_against_core_leak_flow_and_never_overrides_it():
    p = D.truth_payload(scen(**LEAK, damage_type="longitudinal_crack"))
    chk = p["hydraulic_consistency"]
    assert chk["status"] == "computed" and chk["authoritative"] == "core_leak_flow_L_s"
    assert chk["consistent"] and 0.5 <= chk["implied_Cd"] <= 1.0
    rec = p["record"]
    assert rec["leak_discharge_L_s"]["value"] == pytest.approx(chk["core_leak_flow_L_s"], abs=1e-3)   # the Core number, not a recomputation
    assert rec["leak_discharge_L_s"]["unit"] == "L/s"


# ---------------------------------------------------------------- operator / facilitator separation
def test_suspected_damage_never_carries_dimensions_or_confirmed_status():
    rec = D.suspected_damage("abc", "21", "leak", 0.76, "diagnosis")
    assert rec.status == "SUSPECTED_NOT_CONFIRMED" and rec.damage_type == "unclassified"
    for f in ("crack_length_mm", "crack_width_mm", "crack_depth_mm", "effective_opening_area_mm2", "leak_discharge_L_s", "longitudinal_position"):
        assert getattr(rec, f).value is None


def test_operator_routes_do_not_contain_hidden_truth():
    sid = c.post("/api/scenarios/run", json={**LEAK, "damage_type": "burst"}).json()["scenario_id"]
    blobs = [c.get(f"/api/scenarios/{sid}").text, c.get("/api/scenarios").text, c.get(f"/api/scenarios/{sid}/damage").text,
             c.get(f"/api/telemetry/{sid}").text]
    for b in blobs:
        for word in ("crack_length_mm\":{\"value\":1", "SIMULATION_GROUND_TRUTH", "CONFIRMED_SIMULATED", "burst", "longitudinal_crack", "transverse_crack"):
            assert word not in b, word
    for b in blobs[:2] + blobs[3:]:                     # the spec / list / telemetry views never mention the damage definition at all
        assert "damage_type" not in b and "crack_" not in b
    d = c.get(f"/api/scenarios/{sid}/damage").json()
    assert d["provenance"] == "model_output" and "NOT CONFIRMED" in d["label"]
    for rec in d["suspected"]:
        assert rec["status"] == "SUSPECTED_NOT_CONFIRMED" and rec["crack_length_mm"]["value"] is None


def test_operator_package_has_no_damage_and_reveal_half_has_it():
    r = P.run_pipeline(ScenarioSpec(**{**LEAK, "seed": 7000123}, damage_type="transverse_crack"))
    built = P.package_from_pipeline(r, package_id="dmg-pkg", display_label="Damage test", nonce="cd" * 32, created_utc="2026-12-19T00:00:00Z")
    for name, data in built["operator"].items():
        text = data.decode() if isinstance(data, bytes) else str(data)
        assert "crack_length" not in text and "transverse_crack" not in text and "CONFIRMED_SIMULATED" not in text, name
    truth = json.loads(built["reveal"]["truth.json"])["data"]
    dmg = truth["damage"]["record"]
    assert dmg["damage_type"] == "transverse_crack" and dmg["crack_length_mm"]["provenance"] == "SIMULATION_GROUND_TRUTH"
    assert dmg["pipe_id"] == truth["ground_truth"]["location"]
    P.verify_files(built["operator"], built["reveal"])               # the existing commitment / verification still holds


def test_non_leak_truth_has_no_damage_key_so_existing_exports_are_unchanged():
    r = P.run_pipeline(ScenarioSpec(event_class="normal", seed=7000124))
    built = P.package_from_pipeline(r, package_id="n-pkg", display_label="Normal", nonce="ef" * 32, created_utc="2026-12-19T00:00:00Z")
    assert "damage" not in json.loads(built["reveal"]["truth.json"])["data"]
