"""Route-payload regression snapshot (P1 safety net).

Runs the 4 guided-demo presets through every existing route with FastAPI's TestClient and compares a
hash of each response (status + canonical JSON, volatile timing fields removed, floats rounded to
9 significant figures) with tests/snapshots/route_payloads.json.

One snapshot per hydraulic model (simulation.HYDRAULIC_MODELS):
  route_payloads_hyd1.json  legacy model. Re-recorded 2026-12-15 after verifying, by a field-by-field diff of the full
                            payloads, that the refactored code returns exactly what the unmodified 4f87b6e returned (the
                            previous snapshot predated 541a68b's intended scenario-id / spec-redaction change).
  route_payloads.json       corrected model aquascope-hyd-2 (the default). Recorded 2026-12-15; every difference from the
                            legacy payloads is in the leak preset or follows from the corrected leak signatures
                            (docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md).
  Both re-recorded 2026-12-16 for the complete-family K-way confirmation check (docs/audit/PIPE_112_CONFIRMATION_FIX.md).
  Verified by hashing the new payloads with the added physics.location_fits field removed: under hyd-2 every payload is
  otherwise identical; under hyd-1 only the leak preset's confirm/plan/verify differ (the stricter check no longer
  confirms pipe 121 there, so the plan is investigate_first).
  Both re-recorded again 2026-12-16 for the second separating reading. Verified by comparing the confirm and plan payloads
  with the second reading switched off and on, under both models: every status, location and plan is identical; the
  only change is one added "second reading ..." line in confirmation.evidence (echoed in plan.confirmation) of the
  abrupt_leak (hyd-2 only), pump_disturbance and sensor_bias presets.
Re-record ONLY when a payload change is intended and approved:  AQUASCOPE_RECORD_SNAPSHOTS=1 pytest tests/test_route_snapshots.py
"""
import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aquascope import api

SNAPSHOTS = {"aquascope-hyd-2": Path(__file__).parent / "snapshots" / "route_payloads.json",
             "aquascope-hyd-1": Path(__file__).parent / "snapshots" / "route_payloads_hyd1.json"}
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


@pytest.mark.parametrize("model", sorted(SNAPSHOTS))
def test_route_payloads_unchanged(model, monkeypatch):
    monkeypatch.setenv("AQUASCOPE_HYDRAULIC_MODEL", model)
    snapshot = SNAPSHOTS[model]
    got = _collect()
    if os.environ.get("AQUASCOPE_RECORD_SNAPSHOTS") == "1":
        snapshot.parent.mkdir(exist_ok=True)
        snapshot.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
        pytest.skip("snapshot recorded")
    assert snapshot.exists(), "route snapshot missing; it must be recorded on reviewed code"
    want = json.loads(snapshot.read_text())
    changed = sorted(k for k in want.keys() | got.keys() if want.get(k) != got.get(k))
    assert not changed, f"route payloads changed under {model}: {changed}"
