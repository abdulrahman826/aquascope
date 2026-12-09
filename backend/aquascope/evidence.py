"""Shared evidence record (P1).

One provenance structure for both domains. The two domains share only this envelope: each (domain, kind)
pair has its own strict payload model and its own allowed origins, so a drinking-water kind can never be
filed under "sewer" (or the reverse), and a simulated reading can never be labelled "measured".
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

Domain = Literal["drinking_water", "sewer"]
Origin = Literal["measured", "simulated", "model_generated", "manual"]

SIMULATED_NET1 = "Simulated on EPANET Net1."
ADVISORY = "Advisory recommendation."
SIMULATED_MEASUREMENT = "Simulated measurement."
HUMAN_REVIEW = "Human review required."


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _RoutePayload(_Payload):
    route: str
    response_sha256: Optional[str] = None   # hash of the full route response; None when it held personal data


# ---- Domain A: drinking water (Net1 simulation)
class ScenarioRun(_RoutePayload):
    event_class: str
    location: Optional[str] = None
    mismatch: float
    seed: Optional[int] = None


class Diagnosis(_RoutePayload):
    approach: str
    status: str
    top_event_class: str
    top_probability: float = Field(ge=0, le=1)


class InvestigationRecommendation(_RoutePayload):
    method: str
    recommended_node: Optional[str] = None
    n_candidates: int = Field(ge=0)


class GaugeReading(_RoutePayload):
    node: str
    reading_m: float
    resolved_event_class: Optional[str] = None
    resolved_location: Optional[str] = None
    consistent_with_a_hypothesis: bool


class Confirmation(_RoutePayload):
    status: str
    event_class: Optional[str] = None
    location: Optional[str] = None
    hydraulic_interventions_unlocked: bool


class RemediationPlan(_RoutePayload):
    recommendation_kind: str
    recommendation_target: Optional[str] = None
    execution_status: str


class Verification(_RoutePayload):
    applicable: bool
    diagnosis_matched_truth: Optional[bool] = None
    leak_stopped: Optional[bool] = None


# ---- Domain B: sewer inspection (manual only in P1)
# Visible-defect vocabulary for manual review (generic names, not tied to any dataset's label set). "none" = inspected,
# nothing visible; "uncertain" = the reviewer could not decide. None of these is evidence of a drinking-water leak.
DefectCode = Literal["none", "uncertain", "crack", "deformation", "root_intrusion", "deposits", "infiltration",
                     "joint_displacement", "obstacle", "surface_damage"]


class SewerManualFinding(_Payload):
    inspection_id: str = Field(min_length=1, max_length=100)
    asset_id: str = Field(min_length=1, max_length=100)
    chainage_m: Optional[float] = Field(None, ge=0)
    observation: str = Field(min_length=1, max_length=2000)
    defect_code: Optional[DefectCode] = None
    frame_index: Optional[int] = Field(None, ge=0)
    image_quality: Optional[Literal["ok", "abstain_quality"]] = None    # from /api/sewer/quality, if an image was checked


KINDS: dict[tuple[str, str], tuple[type[_Payload], frozenset[str]]] = {
    ("drinking_water", "scenario_run"): (ScenarioRun, frozenset({"simulated"})),
    ("drinking_water", "diagnosis"): (Diagnosis, frozenset({"model_generated"})),
    ("drinking_water", "investigation_recommendation"): (InvestigationRecommendation, frozenset({"model_generated"})),
    ("drinking_water", "gauge_reading"): (GaugeReading, frozenset({"simulated"})),
    ("drinking_water", "confirmation"): (Confirmation, frozenset({"model_generated", "manual"})),
    ("drinking_water", "remediation_plan"): (RemediationPlan, frozenset({"model_generated"})),
    ("drinking_water", "verification"): (Verification, frozenset({"simulated"})),
    ("sewer", "manual_finding"): (SewerManualFinding, frozenset({"manual"})),
}


def canonical_sha256(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode()).hexdigest()


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    domain: Domain
    kind: str
    origin: Origin
    source: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    observed_at: Optional[datetime] = None
    payload: dict
    payload_sha256: str = ""
    limitations: list[str] = Field(min_length=1)
    operator_ref: Optional[str] = None   # pseudonymous (salted hash); raw operator ids are never stored

    @model_validator(mode="after")
    def _check(self):
        spec = KINDS.get((self.domain, self.kind))
        if spec is None:
            raise ValueError(f"kind '{self.kind}' is not defined for domain '{self.domain}'")
        model, origins = spec
        if self.origin not in origins:
            raise ValueError(f"origin '{self.origin}' not allowed for {self.domain}/{self.kind} "
                             f"(allowed: {sorted(origins)})")
        self.payload = model.model_validate(self.payload).model_dump(mode="json")
        digest = canonical_sha256(self.payload)
        if self.payload_sha256 and self.payload_sha256 != digest:
            raise ValueError("payload_sha256 does not match the payload")
        self.payload_sha256 = digest
        return self
