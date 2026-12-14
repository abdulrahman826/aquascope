"""Audit routes and the recording middleware (P1).

Domain A events are recorded by AuditMiddleware, which observes the existing POST routes and appends an
EvidenceRecord for every 200 response. Response bodies are passed through byte-for-byte; the only addition
is an `x-aquascope-audit: persisted|failed` header, so an audit failure is visible on the response itself.
No existing route handler is modified.
"""
from __future__ import annotations

import json
import re
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from . import audit
from .evidence import (ADVISORY, SIMULATED_MEASUREMENT, SIMULATED_NET1, Domain, EvidenceRecord,
                       canonical_sha256)

SOURCE = "aquascope-api"
_SID = r"([^/]+)"
_ROUTES = [  # (path regex, kind, origin, extra limitations)
    (re.compile(r"^/api/scenarios/run$"), "scenario_run", "simulated", []),
    (re.compile(rf"^/api/diagnosis/{_SID}$"), "diagnosis", "model_generated", [ADVISORY]),
    (re.compile(rf"^/api/investigation/{_SID}$"), "investigation_recommendation", "model_generated", [ADVISORY]),
    (re.compile(rf"^/api/investigation/{_SID}/v2$"), "investigation_recommendation", "model_generated",
     [ADVISORY, "Experimental method."]),
    (re.compile(rf"^/api/investigation/{_SID}/measure$"), "gauge_reading", "simulated", [SIMULATED_MEASUREMENT]),
    (re.compile(rf"^/api/remediation/{_SID}/confirm$"), "confirmation", "model_generated", []),
    (re.compile(rf"^/api/remediation/{_SID}/plan$"), "remediation_plan", "model_generated", [ADVISORY]),
    (re.compile(rf"^/api/remediation/{_SID}/verify$"), "verification", "simulated",
     ["Checked against hidden simulator ground truth; not real-world validation."]),
]


def _summary(kind: str, r: dict, req: dict | None = None) -> dict:
    if kind == "scenario_run":
        # Ground-truth fields come from the request spec (not the redacted API response).
        s = req or {}
        return {"event_class": s.get("event_class"), "location": s.get("location"),
                "mismatch": s.get("mismatch"), "seed": s.get("seed")}
    if kind == "diagnosis":
        top = r["hypotheses"][0]
        return {"approach": r["approach"], "status": r["status"], "top_event_class": top["event_class"],
                "top_probability": top["probability"]}
    if kind == "investigation_recommendation":
        return {"method": r["method"], "recommended_node": r.get("recommended_node"),
                "n_candidates": len(r.get("candidates") or [])}
    if kind == "gauge_reading":
        return {k: r.get(k) for k in ("node", "reading_m", "resolved_event_class", "resolved_location",
                                      "consistent_with_a_hypothesis")}
    if kind == "confirmation":
        return {k: r.get(k) for k in ("status", "event_class", "location", "hydraulic_interventions_unlocked")}
    if kind == "remediation_plan":
        rec = r["recommendation"]
        return {"recommendation_kind": rec["kind"], "recommendation_target": rec.get("target"),
                "execution_status": r["execution_status"]}
    return {k: r.get(k) for k in ("applicable", "diagnosis_matched_truth", "leak_stopped")}   # verification


def record_route(path: str, request_body: bytes, response_body: bytes) -> Optional[audit.AuditResult]:
    """Build and append the evidence record for one successful route call. None if the path is not audited."""
    for rx, kind, origin, extra in _ROUTES:
        m = rx.match(path)
        if m:
            break
    else:
        return None
    try:
        resp = json.loads(response_body)
        req = json.loads(request_body) if request_body.strip() else {}
        subject = resp["scenario_id"] if kind == "scenario_run" else m.group(1)
        payload = {"route": path, "response_sha256": canonical_sha256(resp), **_summary(kind, resp, req)}
        limitations, op_ref = [SIMULATED_NET1, *extra], None
        if kind == "confirmation" and isinstance(req, dict) and req.get("mode") == "operator":
            origin = "manual"
            op_ref = audit.operator_ref(str(req.get("operator_id") or ""))
            payload["response_sha256"] = None   # the response embeds the raw operator id
            limitations.append("Operator assertion; not verified by AquaScope.")
        rec = EvidenceRecord(domain="drinking_water", kind=kind, origin=origin, source=SOURCE, subject=subject,
                             payload=payload, limitations=limitations, operator_ref=op_ref)
    except Exception as e:  # malformed response or schema drift: report, never crash the route
        return audit.AuditResult(False, "", f"record build failed: {type(e).__name__}: {e}")
    return audit.append(rec)


class AuditMiddleware:
    """Pure ASGI middleware: buffers the (single-chunk JSON) response, records it, then forwards it unchanged."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or not any(
                rx.match(scope["path"]) for rx, *_ in _ROUTES):
            return await self.app(scope, receive, send)
        req_chunks, body, start = [], [], {}

        async def recv():
            msg = await receive()
            if msg["type"] == "http.request":
                req_chunks.append(msg.get("body", b""))
            return msg

        async def snd(msg):
            if msg["type"] == "http.response.start":
                start.update(msg)
                return
            if msg["type"] != "http.response.body":
                return await send(msg)
            body.append(msg.get("body", b""))
            if msg.get("more_body"):
                return
            headers = list(start.get("headers", []))
            if start.get("status") == 200:
                res = await run_in_threadpool(record_route, scope["path"], b"".join(req_chunks), b"".join(body))
                if res is not None:
                    headers.append((b"x-aquascope-audit", b"persisted" if res.persisted else b"failed"))
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": b"".join(body)})

        await self.app(scope, recv, snd)


router = APIRouter(prefix="/api/audit", tags=["audit"])


class ManualEvidenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    domain: Domain
    kind: str
    source: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    observed_at: Optional[str] = None
    payload: dict
    limitations: list[str] = Field(min_length=1)
    operator_id: Optional[str] = Field(None, max_length=100)


@router.post("/evidence")
def add_manual_evidence(body: ManualEvidenceIn):
    """Manual evidence only: clients cannot file records as simulated, measured or model-generated."""
    try:
        rec = EvidenceRecord(domain=body.domain, kind=body.kind, origin="manual", source=body.source,
                             subject=body.subject, observed_at=body.observed_at, payload=body.payload,
                             limitations=body.limitations,
                             operator_ref=audit.operator_ref(body.operator_id) if body.operator_id else None)
    except ValidationError as e:
        raise HTTPException(422, "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}"
                                           for er in e.errors()))
    res = audit.append(rec)
    if not res.persisted:
        return JSONResponse(status_code=503, content={"error": {"code": "audit_write_failed", "message": res.error}})
    return {"persisted": True, "evidence": rec.model_dump(mode="json")}


@router.get("/{subject}")
def get_timeline(subject: str):
    if len(subject) > 200:
        raise HTTPException(422, "subject too long")
    return audit.timeline(subject)
