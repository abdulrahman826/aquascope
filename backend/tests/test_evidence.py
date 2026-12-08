import pytest
from pydantic import ValidationError

from aquascope.evidence import EvidenceRecord, canonical_sha256

READING = {"route": "/api/investigation/x/measure", "node": "32", "reading_m": 105.9,
           "resolved_event_class": "abrupt_leak", "resolved_location": "121", "consistent_with_a_hypothesis": True}
FINDING = {"inspection_id": "INS-1", "asset_id": "SW-7", "chainage_m": 12.5, "observation": "crack at crown"}


def rec(**kw):
    base = dict(domain="drinking_water", kind="gauge_reading", origin="simulated", source="t", subject="s",
                payload=READING, limitations=["Simulated measurement."])
    return EvidenceRecord(**(base | kw))


def test_valid_record_gets_id_hash_and_timestamp():
    r = rec()
    assert r.evidence_id and r.created_at.tzinfo is not None
    assert r.payload_sha256 == canonical_sha256(r.payload)
    assert r.payload["response_sha256"] is None


@pytest.mark.parametrize("kw", [
    {"domain": "sewer"},                                      # water kind filed under sewer
    {"domain": "sewer", "kind": "manual_finding"},            # sewer kind with a water payload
    {"kind": "manual_finding", "payload": FINDING, "origin": "manual"},   # sewer kind filed under water
    {"kind": "no_such_kind"},
    {"origin": "measured"},                                   # simulated reading cannot claim "measured"
    {"origin": "manual"},
    {"domain": "water"},
    {"payload": READING | {"extra": 1}},                      # strict payload
    {"payload": {k: v for k, v in READING.items() if k != "node"}},
    {"limitations": []},
    {"payload_sha256": "0" * 64},                             # tampered hash
    {"subject": ""},
])
def test_invalid_records_rejected(kw):
    with pytest.raises(ValidationError):
        rec(**kw)


def test_sewer_manual_finding():
    r = EvidenceRecord(domain="sewer", kind="manual_finding", origin="manual", source="inspector",
                       subject="INS-1", payload=FINDING, limitations=["Visible sewer defect.", "Human review required."])
    assert r.payload["defect_code"] is None
    with pytest.raises(ValidationError):
        EvidenceRecord(domain="sewer", kind="manual_finding", origin="model_generated", source="x", subject="INS-1",
                       payload=FINDING, limitations=["x"])
    with pytest.raises(ValidationError):
        EvidenceRecord(domain="sewer", kind="manual_finding", origin="manual", source="x", subject="INS-1",
                       payload=FINDING | {"chainage_m": -1}, limitations=["x"])


def test_hash_is_order_independent():
    assert canonical_sha256({"a": 1, "b": 2}) == canonical_sha256({"b": 2, "a": 1})
