"""Route-payload regression snapshot (P1 safety net).

Runs the 4 guided-demo presets through every existing route with FastAPI's TestClient and compares a
hash of each response (status + canonical JSON, volatile timing fields removed, floats rounded to
9 significant figures) with tests/snapshots/route_payloads.json.

The snapshot was recorded on the unmodified checkout before any P1 code existed. Re-record ONLY when a
payload change is intended and approved:  AQUASCOPE_RECORD_SNAPSHOTS=1 pytest tests/test_route_snapshots.py
"""
import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aquascope import api

SNAPSHOT = Path(__file__).parent / "snapshots" / "route_payloads.json"
VOLATILE = {"created", "latency_ms", "runtime_s"}

# Same specs as frontend GuidedDemo.tsx and scripts/sweep_journey.py DEMO_PRESETS.
PRESETS = {
    "abrupt_leak": {"event_class": "abrupt_leak", "seed": 108, "severity": 0.5, "mismatch": 0.05,
                    "pressure_noise": 0.05, "location": "121"},
    "pump_disturbance": {"event_class": "pump_disturbance", "seed": 5000, "severity": 0.6, "mismatch": 0.0,
                         "pressure_noise": 0.05, "location": None},
    "sensor_bias": {"event_class": "sensor_bias", "seed": 5002, "severity": 0.6, "mismatch": 0.05,
                    "pressure_noise": 0.05, "location": "22"},
    "normal": {"event_class": "normal", "seed": 5000, "severity": 0.6, "mismatch": 0.05,
               "pressure_noise": 0.05, "location": None},
}


def _canon(o):
    if isinstance(o, dict):
        return {k: _canon(v) for k, v in sorted(o.items()) if k not in VOLATILE}
    if isinstance(o, list):
        return [_canon(v) for v in o]
    if isinstance(o, float):
        return float(f"{o:.9g}")
    return o


def _digest(r) -> str:
    body = json.dumps([r.status_code, _canon(r.json())], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def _journey(c: TestClient, spec: dict) -> dict:
    out = {}
    r = c.post("/api/scenarios/run", json=spec)
    out["run"] = r
    sid = r.json()["scenario_id"]
    out["telemetry"] = c.get(f"/api/telemetry/{sid}")
    out["ground_truth"] = c.get(f"/api/scenarios/{sid}/ground_truth")
    out["diagnosis"] = c.post(f"/api/diagnosis/{sid}", json={})
    out["diagnosis_physics"] = c.post(f"/api/diagnosis/{sid}", json={"approach": "physics"})
    inv = c.post(f"/api/investigation/{sid}", json={})
    out["investigation"] = inv
    node = inv.json().get("recommended_node") or "12"
    out["measure"] = c.post(f"/api/investigation/{sid}/measure", json={"node": node})
    out["confirm"] = c.post(f"/api/remediation/{sid}/confirm", json={"mode": "auto"})
    out["plan"] = c.post(f"/api/remediation/{sid}/plan", json={})
    out["verify"] = c.post(f"/api/remediation/{sid}/verify", json={})
    return out


def _collect() -> dict:
    with TestClient(api.app, raise_server_exceptions=False) as c:
        got = {f"static/{k}": _digest(c.get(p)) for k, p in
               [("health", "/api/health"), ("network", "/api/network"), ("options", "/api/options")]}
        for name, spec in PRESETS.items():
            got.update({f"{name}/{k}": _digest(r) for k, r in _journey(c, spec).items()})
    return got


def test_route_payloads_unchanged():
    got = _collect()
    if os.environ.get("AQUASCOPE_RECORD_SNAPSHOTS") == "1":
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
        pytest.skip("snapshot recorded")
    assert SNAPSHOT.exists(), "route snapshot missing; it must be recorded on the unmodified code"
    want = json.loads(SNAPSHOT.read_text())
    changed = sorted(k for k in want.keys() | got.keys() if want.get(k) != got.get(k))
    assert not changed, f"route payloads changed: {changed}"
