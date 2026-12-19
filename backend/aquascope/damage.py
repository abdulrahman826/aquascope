"""Pipe damage record with explicit dimension provenance (Core is the only source of damage truth).

What the simulator really knows about a leak: the pipe, the instant it starts, and ONE number, the diameter of an equivalent circular
orifice (`physical_parameters.diameter_m`). EPANET turns that into an emitter, so the **opening area** (A = pi d^2/4) and the **position**
(the leak is modelled at the pipe midpoint, see simulation._SplitLengthFix) are simulation ground truth. A crack *shape* is not part of the
hydraulic model. When a scenario is generated with `damage_type`, the generator defines the shape as a rectangular equivalent of that same
area (L x W = A) using the documented aspect ratios below; those dimensions are then SIMULATION_GROUND_TRUTH *of the scenario definition*,
visual only, and the EPANET emitter stays the authoritative hydraulic model. Without `damage_type` the shape stays UNKNOWN: it is never invented.

Nothing in this module changes a hydraulic result. `orifice_check` is a cross-check against Core's own leak flow, not a second simulator.
"""
from __future__ import annotations

import math
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import config as C

SCHEMA_VERSION = "damage-1.0"
G = 9.80665
# Generator convention (documented assumption, not a measurement): length/width of the rectangular equivalent of the simulated opening.
ASPECT_RATIO = {"longitudinal_crack": 30.0, "transverse_crack": 30.0, "burst": 2.0}
DamageType = Literal["longitudinal_crack", "transverse_crack", "burst", "unclassified"]
GENERATED_TYPES = ("longitudinal_crack", "transverse_crack", "burst")


class Provenance(str, Enum):
    SIMULATION_GROUND_TRUTH = "SIMULATION_GROUND_TRUTH"
    MEASURED = "MEASURED"
    ESTIMATED = "ESTIMATED"
    UNKNOWN = "UNKNOWN"


class Dimension(BaseModel):
    """One physical quantity with its provenance. `value` is None exactly when the provenance is UNKNOWN."""
    model_config = ConfigDict(extra="forbid")
    value: Optional[float] = None
    unit: Literal["mm", "mm2", "fraction", "L/s", "deg"] = "mm"
    provenance: Provenance = Provenance.UNKNOWN
    uncertainty: Optional[tuple[float, float]] = None        # (low, high) in `unit`, only for ESTIMATED
    source: Optional[str] = None                             # measurement / estimation method, required for MEASURED and ESTIMATED

    @model_validator(mode="after")
    def _consistent(self):
        if self.provenance is Provenance.UNKNOWN:
            if self.value is not None or self.uncertainty is not None:
                raise ValueError("an UNKNOWN dimension must not carry a value or an interval")
            return self
        if self.value is None or not math.isfinite(self.value):
            raise ValueError(f"{self.provenance.value} dimension needs a finite value")
        if self.unit != "deg" and self.value < 0:
            raise ValueError("dimensions cannot be negative")
        if self.provenance in (Provenance.MEASURED, Provenance.ESTIMATED) and not self.source:
            raise ValueError(f"{self.provenance.value} dimension needs its source")
        if self.uncertainty is not None:
            lo, hi = self.uncertainty
            if self.provenance is not Provenance.ESTIMATED or not (lo <= self.value <= hi):
                raise ValueError("an uncertainty interval is only for ESTIMATED values and must contain the value")
        return self


def _gt(value: float, unit: str) -> Dimension:
    return Dimension(value=round(float(value), 4), unit=unit, provenance=Provenance.SIMULATION_GROUND_TRUTH)


UNKNOWN = Dimension()


class DamageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION
    damage_id: str
    scenario_id: str
    pipe_id: str
    damage_type: DamageType
    status: Literal["CONFIRMED_SIMULATED", "SUSPECTED_NOT_CONFIRMED", "UNKNOWN"]
    longitudinal_position: Dimension = UNKNOWN              # fraction of pipe length from the start node
    circumferential_position_deg: Dimension = UNKNOWN       # 0 = crown, clockwise looking downstream
    crack_length_mm: Dimension = UNKNOWN
    crack_width_mm: Dimension = UNKNOWN
    crack_depth_mm: Dimension = UNKNOWN
    effective_opening_area_mm2: Dimension = UNKNOWN
    leak_discharge_L_s: Dimension = UNKNOWN
    pipe_diameter_mm: Optional[float] = Field(None, gt=0)
    pipe_length_m: Optional[float] = Field(None, gt=0)
    evidence_source: str
    simulation_timestamp_s: Optional[int] = Field(None, ge=0)
    note: str = ""

    @model_validator(mode="after")
    def _geometry_fits_pipe(self):
        L, D = self.crack_length_mm.value, self.pipe_diameter_mm
        if L is not None and D is not None and self.damage_type == "transverse_crack" and L > 0.9 * math.pi * D:
            raise ValueError("a transverse crack cannot be longer than 90% of the circumference")
        if L is not None and self.pipe_length_m is not None and self.damage_type == "longitudinal_crack" and L > 1000 * self.pipe_length_m:
            raise ValueError("a longitudinal crack cannot be longer than the pipe")
        return self


def opening_area_mm2(diameter_m: float) -> float:
    if not diameter_m > 0:
        raise ValueError("orifice diameter must be positive")
    return math.pi * (diameter_m * 1000.0) ** 2 / 4.0


def rectangular_equivalent(area_mm2: float, damage_type: str) -> tuple[float, float]:
    """(length_mm, width_mm) with length x width = area and length/width = ASPECT_RATIO[type]."""
    if area_mm2 <= 0:
        raise ValueError("area must be positive")
    r = ASPECT_RATIO[damage_type]
    return math.sqrt(area_mm2 * r), math.sqrt(area_mm2 / r)


def orifice_discharge_L_s(area_mm2: float, head_m: float, cd: float = 0.6) -> float:
    """Q = Cd * A * sqrt(2 g H) for a sharp-edged orifice. A cross-check quantity only; Core's EPANET leak flow is authoritative."""
    if area_mm2 < 0 or head_m < 0 or not 0 < cd <= 1:
        raise ValueError("area and head must be non-negative and 0 < Cd <= 1")
    return cd * area_mm2 * 1e-6 * math.sqrt(2 * G * head_m) * 1000.0


def head_m_from_pipe_pressure(p: float) -> float:
    """Net1 pressure is psi (config.PRESSURE_UNIT): convert to metres of water for the orifice equation."""
    return p / C.PSI_PER_METRE_HEAD


def ground_truth_damage(sc: dict) -> Optional[DamageRecord]:
    """The authoritative damage record of a simulated leak scenario (reveal half only). None for non-leak scenarios."""
    gt = sc["ground_truth"]
    if gt["family"] != "leak" or not gt.get("location"):
        return None
    pipe = gt["location"]
    topo = _pipe(pipe)
    area = opening_area_mm2(float(gt["physical_parameters"]["diameter_m"]))
    dtype = sc["spec"].get("damage_type") or "unclassified"
    rec = dict(
        damage_id=f"DMG-{sc['scenario_id']}-{pipe}", scenario_id=sc["scenario_id"], pipe_id=pipe, damage_type=dtype,
        status="CONFIRMED_SIMULATED",
        longitudinal_position=_gt(0.5, "fraction"),      # the leak node splits the pipe in two equal halves
        effective_opening_area_mm2=_gt(area, "mm2"),
        pipe_diameter_mm=topo["diameter_mm"], pipe_length_m=topo["length_m"],
        simulation_timestamp_s=int(gt["start_time"]) if gt.get("start_time") is not None else None,
        evidence_source="scenario ground truth (aquascope.simulation.run_scenario)",
    )
    if dtype in GENERATED_TYPES:
        L, W = rectangular_equivalent(area, dtype)
        rec.update(crack_length_mm=_gt(L, "mm"), crack_width_mm=_gt(W, "mm"),
                   circumferential_position_deg=_gt(_circumferential_deg(sc), "deg"),
                   note=f"Rectangular equivalent of the simulated orifice (L x W = A, L/W = {ASPECT_RATIO[dtype]:g}); a visual "
                        "representation, the EPANET emitter remains the hydraulic truth.")
    else:
        rec["note"] = ("The simulator defines only an equivalent circular opening; crack length, width, depth and orientation "
                       "are not established for this scenario.")
    return DamageRecord(**rec)


def _circumferential_deg(sc: dict) -> float:
    """Generator-chosen, deterministic from the scenario seed (visual attribute of the scenario definition)."""
    return float((sc["spec"]["seed"] * 137) % 360)


def _pipe(pipe_id: str) -> dict:
    from .network import topology
    for l in topology()["links"]:
        if l["id"] == pipe_id:
            return {"diameter_mm": l.get("diameter_mm"), "length_m": l.get("length_m")}
    raise KeyError(f"unknown pipe '{pipe_id}'")


def orifice_check(rec: DamageRecord, core_leak_flow_L_s: Optional[float], head_m: Optional[float]) -> dict:
    """Consistency of the opening area with Core's authoritative leak flow. Reports the *implied* discharge coefficient of
    Q = Cd * A * sqrt(2 g H) and whether it lies in the physical range of a sharp-edged orifice; it never overrides Core."""
    area = rec.effective_opening_area_mm2.value
    if area is None or core_leak_flow_L_s is None or head_m is None or head_m <= 0 or area <= 0:
        return {"status": "not_available"}
    cd = (core_leak_flow_L_s / 1000.0) / (area * 1e-6 * math.sqrt(2 * G * head_m))
    return {"status": "computed", "implied_Cd": round(cd, 3), "plausible_Cd_range": [0.5, 1.0],
            "consistent": bool(0.5 <= cd <= 1.0), "core_leak_flow_L_s": round(float(core_leak_flow_L_s), 3), "head_m": round(float(head_m), 2),
            "authoritative": "core_leak_flow_L_s",
            "note": "Core's EPANET emitter is the hydraulic truth; this only checks that the displayed area is physically compatible with it."}


def truth_payload(sc: dict) -> Optional[dict]:
    """Reveal-half payload: the damage record plus the hydraulic consistency check. None when the scenario has no leak."""
    rec = ground_truth_damage(sc)
    if rec is None:
        return None
    import numpy as np
    from .network import topology
    hs = sc["hidden_state"]
    lf = np.asarray(hs.get("leak_flow_L_s") or [], dtype=float)
    check: dict = {"status": "not_available"}
    if lf.size and np.isfinite(lf).any():
        i = int(np.nanargmax(lf))
        link = next(l for l in topology()["links"] if l["id"] == rec.pipe_id)
        ps = [hs["pressure"][n][i] for n in (link["from"], link["to"]) if n in hs["pressure"]]
        if ps:
            check = orifice_check(rec, float(lf[i]), head_m_from_pipe_pressure(float(np.mean(ps))))
            rec = rec.model_copy(update={"leak_discharge_L_s": _gt(float(lf[i]), "L/s")})
    return {"record": rec.model_dump(mode="json"), "hydraulic_consistency": check}


def suspected_damage(sc_id: str, pipe_id: str, family: str, confidence: Optional[float], evidence_source: str) -> DamageRecord:
    """Operator-visible hypothesis. Every dimension is UNKNOWN: a model suspicion never yields invented geometry."""
    t = _pipe(pipe_id)
    return DamageRecord(
        damage_id=f"SUSPECT-{sc_id}-{pipe_id}", scenario_id=sc_id, pipe_id=pipe_id, damage_type="unclassified",
        status="SUSPECTED_NOT_CONFIRMED", pipe_diameter_mm=t["diameter_mm"], pipe_length_m=t["length_m"],
        evidence_source=evidence_source,
        note=f"Model hypothesis ({family}" + ("" if confidence is None else f", confidence {100 * confidence:.0f}%") +
             "): not confirmed damage; no dimensions are established.")
