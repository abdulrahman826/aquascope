"""
P2 Truth-Separation Tests.

Verifies that operator/ package files do not contain prohibited ground-truth
fields. Uses seed-3090 abrupt_leak as the regression scenario.

Run:
    cd backend && python -m pytest tests/test_truth_separation.py -v
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from export_package import export_package, validate_package
from fastapi.testclient import TestClient
from aquascope import api

SEED_3090_SPEC = {
    "event_class": "abrupt_leak",
    "seed": 3090,
    "severity": 0.11,
    "mismatch": 0.0,
    "location": "31",
}

PROHIBITED_OPERATOR_KEYS = [
    "all_junction_pressures_m",   # hidden EPANET state
    "hidden_state",               # raw scenario hidden field
    "per_step_event_active",      # label array
]

PROHIBITED_MANIFEST_SPEC_KEYS = [
    "event_class",   # ground-truth fault type
    "location",      # ground-truth fault location
    "severity",      # ground-truth severity
]


@pytest.fixture(scope="module")
def seed3090_package(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pkg")
    return export_package(SEED_3090_SPEC, tmp)


def _load_operator_files(pkg_dir: Path) -> dict[str, dict]:
    """Return {filename: parsed_json} for all operator/ files."""
    op_dir = pkg_dir / "operator"
    return {f.name: json.loads(f.read_bytes()) for f in sorted(op_dir.glob("*.json"))}


def test_manifest_integrity(seed3090_package):
    """root_hash must be valid after truth-separation changes."""
    assert validate_package(seed3090_package), "manifest root_hash validation failed"


def test_manifest_spec_no_ground_truth(seed3090_package):
    """manifest.spec must not expose event_class, location, or severity."""
    manifest = json.loads((seed3090_package / "manifest.json").read_bytes())
    spec = manifest.get("spec", {})
    for key in PROHIBITED_MANIFEST_SPEC_KEYS:
        assert key not in spec, (
            f"Ground-truth field '{key}' found in manifest.spec — "
            f"operator can read this before investigation."
        )


def test_manifest_spec_has_provenance_fields(seed3090_package):
    """manifest.spec must retain mismatch and seed for reproducibility."""
    manifest = json.loads((seed3090_package / "manifest.json").read_bytes())
    spec = manifest.get("spec", {})
    for key in ("seed", "mismatch"):
        assert key in spec, f"Provenance field '{key}' missing from manifest.spec"


def _contains_key_recursive(obj, key: str) -> bool:
    """Return True if `key` appears anywhere in a nested JSON structure."""
    if isinstance(obj, dict):
        return key in obj or any(_contains_key_recursive(v, key) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_key_recursive(v, key) for v in obj)
    return False


def test_operator_files_no_prohibited_keys(seed3090_package):
    """No operator/ file should contain prohibited keys at any nesting depth."""
    files = _load_operator_files(seed3090_package)
    violations = []
    for filename, payload in files.items():
        for key in PROHIBITED_OPERATOR_KEYS:
            if _contains_key_recursive(payload, key):
                violations.append(f"operator/{filename}: prohibited key '{key}' (at any depth)")
    assert not violations, "Truth-separation violations:\n" + "\n".join(violations)


def test_telemetry_no_hidden_state(seed3090_package):
    """operator/telemetry.json specifically must not have all_junction_pressures_m."""
    t = json.loads((seed3090_package / "operator" / "telemetry.json").read_bytes())
    assert "all_junction_pressures_m" not in t, (
        "operator/telemetry.json exposes all_junction_pressures_m (hidden EPANET state)"
    )


def test_reveal_section_has_ground_truth(seed3090_package):
    """reveal/ground_truth.json must exist and contain event_class + location."""
    gt_path = seed3090_package / "reveal" / "ground_truth.json"
    assert gt_path.exists(), "reveal/ground_truth.json missing"
    gt = json.loads(gt_path.read_bytes())
    assert "event_class" in gt, "reveal/ground_truth.json missing event_class"
    assert "location" in gt, "reveal/ground_truth.json missing location"
    assert gt["event_class"] == "abrupt_leak"
    assert gt["location"] == "31"


def test_scenario_id_is_opaque_hex(seed3090_package):
    """scenario_id must be a pure hex string with no semantic prefix.

    Previously the format was '{event_class}-{sha1_hex[:10]}', which leaked the
    fault class (e.g. 'abrupt_leak-a3f7b291c0'). Fixed in simulation.py:scenario_id()
    to return only the hash — no prefix, no encoded fault information.
    """
    import re
    manifest = json.loads((seed3090_package / "manifest.json").read_bytes())
    sid = manifest["scenario_id"]
    assert re.fullmatch(r"[0-9a-f]+", sid), (
        f"scenario_id '{sid}' is not pure hex — may encode fault class or location"
    )
    assert "_" not in sid and "-" not in sid, (
        f"scenario_id '{sid}' contains a separator that may prefix semantic data"
    )


def test_api_run_spec_no_ground_truth():
    """POST /api/scenarios/run response spec must not expose event_class, location, or severity."""
    with TestClient(api.app) as c:
        r = c.post("/api/scenarios/run", json=SEED_3090_SPEC)
    assert r.status_code == 200
    spec = r.json()["spec"]
    for key in PROHIBITED_MANIFEST_SPEC_KEYS:
        assert key not in spec, (
            f"Ground-truth field '{key}' in /api/scenarios/run spec response"
        )


def test_api_scenarios_list_spec_no_ground_truth():
    """GET /api/scenarios list items must not expose event_class, location, or severity."""
    with TestClient(api.app) as c:
        c.post("/api/scenarios/run", json=SEED_3090_SPEC)
        r = c.get("/api/scenarios")
    assert r.status_code == 200
    for item in r.json()["scenarios"]:
        spec = item.get("spec", {})
        for key in PROHIBITED_MANIFEST_SPEC_KEYS:
            assert key not in spec, (
                f"Ground-truth field '{key}' in GET /api/scenarios list spec"
            )
