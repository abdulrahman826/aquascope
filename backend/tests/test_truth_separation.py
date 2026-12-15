"""Truth-separation tests (P2), ported to AquaScope Package Contract 2.0.

The operator half of a package must contain no simulator truth and no scenario identifier (R2): not the internal
scenario id (opaque or not), not the seed or start time, not the hidden network state. The reveal half carries the
truth, bound to the operator half by the commitment. The REST routes keep their P1 redaction of the run spec.
"""
from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

from aquascope import api
from aquascope.contract import package as P
from aquascope.contract.canonical import parse
from aquascope.simulation import ScenarioSpec

SPEC = {"event_class": "abrupt_leak", "seed": 7000001, "severity": 0.5, "mismatch": 0.0, "location": "31"}
PROHIBITED_OPERATOR_KEYS = ["all_junction_pressures_m", "hidden_state", "per_step_event_active", "ground_truth",
                            "scenario_id", "seed", "start_time", "true_fault", "diagnosis_matched_truth", "spec"]
PROHIBITED_SPEC_KEYS = ["event_class", "location", "severity"]


@pytest.fixture(scope="module")
def built():
    r = P.run_pipeline(ScenarioSpec(**SPEC))
    return r["scenario"]["scenario_id"], P.package_from_pipeline(
        r, package_id="truth-sep", display_label="Truth separation test", created_utc="2026-12-15T00:00:00Z")


def _has_key(obj, key: str) -> bool:
    if isinstance(obj, dict):
        return key in obj or any(_has_key(v, key) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_key(v, key) for v in obj)
    return False


def test_package_integrity(built):
    _, b = built
    assert P.verify_files(b["operator"], b["reveal"])["reveal"] == "verified"


def test_operator_files_no_prohibited_keys(built):
    _, b = built
    bad = [f"operator/{n}: {k}" for n, raw in b["operator"].items() for k in PROHIBITED_OPERATOR_KEYS
           if _has_key(parse(raw), k)]
    assert not bad, "truth-separation violations:\n" + "\n".join(bad)


def test_operator_files_never_contain_the_scenario_id(built):
    sid, b = built
    for n, raw in b["operator"].items():
        assert sid.encode() not in raw, n


def test_operator_manifest_carries_no_spec_and_a_random_package_id(built):
    _, b = built
    core = parse(b["operator"]["manifest.core.json"])
    assert "spec" not in core["source"] and not _has_key(core, "seed")
    live_ids = {P.package_from_pipeline(P.run_pipeline(ScenarioSpec(**SPEC)), package_id=f"live-{i:016x}",
                                        display_label="x", created_utc="2026-12-15T00:00:00Z")["roots"]["reveal_commitment"]
                for i in range(2)}
    assert len(live_ids) == 2      # a fresh nonce per package: the commitment cannot be matched to a known truth


def test_reveal_has_the_ground_truth(built):
    _, b = built
    gt = parse(b["reveal"]["truth.json"])["data"]["ground_truth"]
    assert gt["event_class"] == "abrupt_leak" and gt["location"] == "31"


def test_internal_scenario_id_is_opaque_hex(built):
    sid, _ = built
    assert re.fullmatch(r"[0-9a-f]{10}", sid)


def test_api_run_spec_no_ground_truth():
    with TestClient(api.app) as c:
        r = c.post("/api/scenarios/run", json=SPEC)
    assert r.status_code == 200
    for key in PROHIBITED_SPEC_KEYS:
        assert key not in r.json()["spec"]


def test_api_scenarios_list_spec_no_ground_truth():
    with TestClient(api.app) as c:
        c.post("/api/scenarios/run", json=SPEC)
        r = c.get("/api/scenarios")
    assert r.status_code == 200
    for item in r.json()["scenarios"]:
        for key in PROHIBITED_SPEC_KEYS:
            assert key not in item.get("spec", {})


def test_rest_telemetry_has_no_hidden_state():
    with TestClient(api.app) as c:
        sid = c.post("/api/scenarios/run", json=SPEC).json()["scenario_id"]
        t = c.get(f"/api/telemetry/{sid}").json()
    assert "all_junction_pressures_m" not in t and "hidden_state" not in json.dumps(t)
