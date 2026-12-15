"""Remediation REST endpoints (M5). Mounted by aquascope.api with a single include_router line.

  POST /api/remediation/{sid}/confirm   {"mode": "auto"} or {"mode": "operator", event_class, location, operator_id, note}
  POST /api/remediation/{sid}/plan      candidate actions, simulated ranking, explanation (uses the stored confirmation)
  POST /api/remediation/{sid}/verify    apply the recommendation to the hidden true simulated network; before/after

All outputs are simulation results on EPANET Net1 — never operational instructions; there is no control interface.
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import engine as E
from . import confirmation as K

router = APIRouter(prefix="/api/remediation", tags=["remediation"])


def _ctx():
    from ..api import SIM_LOCK, _get      # lazy: shared scenario store and EPANET lock of the main API
    return SIM_LOCK, _get


class ConfirmRequest(BaseModel):
    mode: Literal["auto", "operator"] = "auto"
    event_class: Optional[str] = None
    location: Optional[str] = None
    operator_id: Optional[str] = None
    note: str = ""


@router.post("/{sid}/confirm")
def confirm(sid: str, req: ConfirmRequest = ConfirmRequest()):
    lock, get = _ctx()
    sc = get(sid)
    with lock:
        d = E.diagnosis(sc)
        if req.mode == "operator":
            try:
                cd = K.operator_confirmed(req.event_class or "", req.location, req.operator_id or "", req.note)
            except ValueError as e:
                raise HTTPException(422, str(e))
            path = "operator"
            sc["_remediation"] = {"confirmation": cd, "route": path}
        else:
            # Reuses the investigation route's cached recommendation if available (engine.confirm_auto).
            cd, path = E.confirm_auto(sc, d)
    return {"scenario_id": sid} | E.confirmation_payload(cd, path, d)


@router.post("/{sid}/plan")
def plan(sid: str):
    lock, get = _ctx()
    sc = get(sid)
    if sc.get("_remediation") is None:
        raise HTTPException(409, "run POST /api/remediation/{id}/confirm first")
    with lock:
        E.plan(sc, E.diagnosis(sc))
    return {"scenario_id": sid} | E.plan_payload(sc)


@router.post("/{sid}/verify")
def verify(sid: str):
    lock, get = _ctx()
    sc = get(sid)
    state = sc.get("_remediation")
    if state is None or "plan" not in state:
        raise HTTPException(409, "run /confirm and /plan before /verify")
    with lock:
        return {"scenario_id": sid} | E.verify_recommended(sc)
