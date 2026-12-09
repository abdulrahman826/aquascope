"""/api/sewer/* (MANUAL-ONLY). Mounted only when AQUASCOPE_SEWER=1. No classifier exists: classification requests
return MODEL_UNAVAILABLE. Nothing here reads or writes drinking-water diagnosis state."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import audit
from ..evidence import DefectCode, EvidenceRecord
from . import aggregate, quality

router = APIRouter(prefix="/api/sewer")
SCOPE = ("Sewer inspection review only. Findings are visible defects for human review; they are not evidence of "
         "drinking-water leaks and never enter drinking-water diagnosis.")


class QualityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_base64: str = Field(min_length=1, max_length=12_000_000)


class FindingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    inspection_id: str = Field(min_length=1, max_length=100)
    asset_id: str = Field(min_length=1, max_length=100)
    chainage_m: Optional[float] = Field(None, ge=0)
    frame_index: Optional[int] = Field(None, ge=0)
    observation: str = Field(min_length=1, max_length=2000)
    defect_code: Optional[DefectCode] = None
    image_quality: Optional[Literal["ok", "abstain_quality"]] = None
    operator_id: Optional[str] = Field(None, max_length=100)


@router.get("/health")
def health():
    return {"status": "ok", "domain": "sewer", "mode": "MANUAL-ONLY", "classifier": "MODEL_UNAVAILABLE",
            "defect_codes": list(DefectCode.__args__), "scope": SCOPE, "retention_policy": audit.RETENTION_POLICY}


@router.post("/quality")
def check_quality(body: QualityIn):
    try:
        return quality.assess(body.image_base64)
    except quality.QualityInputError as e:
        raise HTTPException(422, str(e))


@router.post("/classify")
def classify():
    return {"status": "MODEL_UNAVAILABLE",
            "reason": "No sewer classifier is installed (dataset licence and owner approvals pending). Record a manual finding instead."}


@router.post("/findings")
def add_finding(body: FindingIn):
    payload = body.model_dump(exclude={"operator_id"})
    defect = body.defect_code not in (None, "none", "uncertain")
    limitations = (["Visible sewer defect."] if defect else []) + ["Human review required.",
                                                                     "Not evidence about drinking-water pipes."]
    if body.image_quality == "abstain_quality":
        limitations.append("Image failed the quality gate; finding excluded from the inspection summary.")
    try:
        rec = EvidenceRecord(domain="sewer", kind="manual_finding", origin="manual", source="sewer_workspace",
                             subject=body.inspection_id, payload=payload, limitations=limitations,
                             operator_ref=audit.operator_ref(body.operator_id) if body.operator_id else None)
    except ValidationError as e:
        raise HTTPException(422, "; ".join(er["msg"] for er in e.errors()))
    res = audit.append(rec)
    if not res.persisted:
        return JSONResponse(status_code=503, content={"error": {"code": "audit_write_failed", "message": res.error}})
    return {"persisted": True, "evidence": rec.model_dump(mode="json")}


@router.get("/inspections/{inspection_id}")
def inspection(inspection_id: str):
    t = audit.timeline(inspection_id)
    recs = [r for r in t["records"] if r.get("domain") == "sewer" and r.get("kind") == "manual_finding"]
    if not recs:
        raise HTTPException(404, f"no findings recorded for inspection '{inspection_id}'")
    return {"inspection_id": inspection_id, "scope": SCOPE, "corrupt_lines": t["corrupt_lines"], **aggregate.aggregate(recs)}
