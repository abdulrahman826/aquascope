import builtins
import json

import pytest
from fastapi.testclient import TestClient

from aquascope import api, audit
from aquascope.evidence import EvidenceRecord
from tests.test_route_snapshots import _canon

FINDING = {"inspection_id": "INS-1", "asset_id": "SW-7", "observation": "deposits"}


@pytest.fixture
def audit_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AQUASCOPE_AUDIT_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture(scope="module")
def client():
    with TestClient(api.app, raise_server_exceptions=False) as c:
        yield c


def _finding(subject="INS-1"):
    return EvidenceRecord(domain="sewer", kind="manual_finding", origin="manual", source="t", subject=subject,
                          payload=FINDING, limitations=["Human review required."])


def test_append_and_timeline(audit_dir):
    a, b = _finding(), _finding("other")
    assert audit.append(a).persisted and audit.append(b).persisted
    (audit_dir / "evidence.jsonl").open("a").write("{not json\n")
    t = audit.timeline("INS-1")
    assert [r["evidence_id"] for r in t["records"]] == [a.evidence_id]
    assert t["corrupt_lines"] == 1 and "UNRESOLVED" in t["retention_policy"]


def test_write_failure_is_reported_not_hidden(audit_dir, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(builtins, "open", boom)
    res = audit.append(_finding())
    monkeypatch.undo()
    assert res.persisted is False and "disk full" in res.error


def test_fsync_failure_is_reported(audit_dir, monkeypatch):
    monkeypatch.setattr(audit.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("io error")))
    assert audit.append(_finding()).persisted is False


def test_operator_ref_is_salted_pseudonym(audit_dir):
    r1 = audit.operator_ref("alice")
    assert r1 == audit.operator_ref(" alice ") and r1 != audit.operator_ref("bob") and len(r1) == 16
    assert "alice" not in r1 and (audit_dir / ".salt").exists()


# ---- routes
def test_manual_evidence_route(client, audit_dir):
    r = client.post("/api/audit/evidence", json={"domain": "sewer", "kind": "manual_finding", "source": "inspector",
                                                 "subject": "INS-9", "payload": FINDING, "operator_id": "alice",
                                                 "limitations": ["Visible sewer defect.", "Human review required."]})
    assert r.status_code == 200 and r.json()["persisted"] is True
    ev = r.json()["evidence"]
    assert ev["origin"] == "manual" and ev["operator_ref"] and "alice" not in json.dumps(ev)
    assert "alice" not in (audit_dir / "evidence.jsonl").read_text()
    assert [x["evidence_id"] for x in client.get("/api/audit/INS-9").json()["records"]] == [ev["evidence_id"]]


@pytest.mark.parametrize("body", [
    {"domain": "sewer", "kind": "gauge_reading"},           # water kind under sewer
    {"domain": "drinking_water", "kind": "manual_finding"},  # sewer kind under water
    {"domain": "drinking_water", "kind": "gauge_reading"},   # simulated kind cannot be filed manually
    {"domain": "sewer", "kind": "manual_finding", "origin": "measured"},   # origin is not client-settable
    {"domain": "sewer", "kind": "manual_finding", "payload": {"inspection_id": "x"}},
])
def test_invalid_manual_evidence_is_structured_422(client, audit_dir, body):
    full = {"source": "s", "subject": "INS-1", "payload": FINDING, "limitations": ["x"]} | body
    r = client.post("/api/audit/evidence", json=full)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert not (audit_dir / "evidence.jsonl").exists()


def test_manual_route_reports_write_failure(client, audit_dir, monkeypatch):
    monkeypatch.setattr(audit.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("io error")))
    r = client.post("/api/audit/evidence", json={"domain": "sewer", "kind": "manual_finding", "source": "s",
                                                 "subject": "INS-1", "payload": FINDING, "limitations": ["x"]})
    assert r.status_code == 503 and r.json()["error"]["code"] == "audit_write_failed"


def test_domain_a_journey_is_recorded_with_provenance(client, audit_dir):
    sid = client.post("/api/scenarios/run", json={"event_class": "abrupt_leak", "seed": 108, "severity": 0.5,
                                                  "mismatch": 0.05, "location": "121"})
    assert sid.headers["x-aquascope-audit"] == "persisted"
    sid = sid.json()["scenario_id"]
    for p in ("diagnosis", "investigation"):
        assert client.post(f"/api/{p}/{sid}", json={}).headers["x-aquascope-audit"] == "persisted"
    recs = {r["kind"]: r for r in client.get(f"/api/audit/{sid}").json()["records"]}
    assert set(recs) == {"scenario_run", "diagnosis", "investigation_recommendation"}
    assert all(r["domain"] == "drinking_water" for r in recs.values())
    assert recs["scenario_run"]["origin"] == "simulated"
    assert recs["diagnosis"]["origin"] == "model_generated"
    assert "Simulated on EPANET Net1." in recs["diagnosis"]["limitations"]
    assert "Advisory recommendation." in recs["investigation_recommendation"]["limitations"]
    assert "hidden_state" not in json.dumps(recs)


def test_operator_confirmation_is_pseudonymised(client, audit_dir):
    sid = client.post("/api/scenarios/run", json={"event_class": "normal", "seed": 1}).json()["scenario_id"]
    r = client.post(f"/api/remediation/{sid}/confirm",
                    json={"mode": "operator", "event_class": "normal", "operator_id": "op-alice"})
    assert r.status_code == 200 and r.headers["x-aquascope-audit"] == "persisted"
    rec = [x for x in client.get(f"/api/audit/{sid}").json()["records"] if x["kind"] == "confirmation"][0]
    assert rec["origin"] == "manual" and rec["operator_ref"] and rec["payload"]["response_sha256"] is None
    assert "op-alice" not in (audit_dir / "evidence.jsonl").read_text()


def test_failed_routes_are_not_recorded(client, audit_dir):
    r = client.post("/api/diagnosis/does-not-exist", json={})
    assert r.status_code == 404 and "x-aquascope-audit" not in r.headers


def test_audit_failure_visible_and_response_unchanged(client, audit_dir, monkeypatch):
    spec = {"event_class": "normal", "seed": 3}
    before = client.post("/api/scenarios/run", json=spec).json()
    monkeypatch.setattr(audit.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("io error")))
    r = client.post("/api/scenarios/run", json=spec)
    assert r.status_code == 200 and r.headers["x-aquascope-audit"] == "failed"
    assert _canon(r.json()) == _canon(before)   # ignores volatile timing fields only
