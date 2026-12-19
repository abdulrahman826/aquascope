"""Ingestion boundary for real-world telemetry (SCADA historian export, IoT gateway, CSV import).

STATUS: the validating, persisting boundary is implemented and tested. There is NO live SCADA/IoT connector in this repository, and
the diagnosis engine still reads only the simulator's telemetry: ingested readings are stored and their data-source state is reported,
but they are not yet fed to the diagnosis (that needs the real network's EPANET model, sensor mapping and re-validation).

Payload (JSON, POST /api/ops/ingest/readings, <= 500 per request):
  {"readings": [{"sensor_id": "PS03", "quantity": "pressure"|"flow", "value": 42.1, "unit": "m", "timestamp": "2026-12-19T10:00:00Z",
                 "source_id": "gateway-7", "source_type": "LIVE_DEVICE"|"IMPORTED"}]}
Units are converted to the platform's SI-like units (pressure m of head, flow L/s). Timestamps must be timezone-aware UTC ('Z') or carry an offset.
Rejected (per reading, with reasons): unknown sensor, quantity/sensor mismatch, unknown unit, non-finite value, out-of-range value, timestamp in the
future (> 60 s) or unparsable, SIMULATED claimed by a client, duplicate (sensor, timestamp, source).
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from . import db
from ..city import network as N

UNITS = {"pressure": {"m": 1.0, "mH2O": 1.0, "kPa": 0.101972, "bar": 10.1972, "psi": 0.703070},
         "flow": {"L/s": 1.0, "m3/h": 1 / 3.6, "CMH": 1 / 3.6, "m3/s": 1000.0}}
RANGE_SI = {"pressure": (-5.0, 300.0), "flow": (-1000.0, 1000.0)}
CLIENT_SOURCES = ("LIVE_DEVICE", "IMPORTED")          # a client may not claim SIMULATED
MAX_BATCH, FUTURE_TOL_S = 500, 60


def stale_after_s() -> int:
    return int(os.environ.get("AQUASCOPE_STALE_AFTER_S", "300"))


def _ts(v) -> datetime:
    t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timestamp must include a time zone (use UTC 'Z')")
    return t.astimezone(timezone.utc)


def validate(r: dict, sensors: dict, now: datetime) -> tuple[Optional[dict], list[str]]:
    why: list[str] = []
    sid, q, unit, st = r.get("sensor_id"), r.get("quantity"), r.get("unit"), r.get("source_type")
    s = sensors.get(sid)
    if not s:
        why.append("unknown sensor_id")
    if q not in UNITS:
        why.append("quantity must be 'pressure' or 'flow'")
    elif s and s["type"] != q:
        why.append(f"sensor {sid} measures {s['type']}, not {q}")
    if q in UNITS and unit not in UNITS[q]:
        why.append(f"unit must be one of {sorted(UNITS[q])}")
    if st not in CLIENT_SOURCES:
        why.append(f"source_type must be one of {CLIENT_SOURCES}")
    if not r.get("source_id") or len(str(r["source_id"])) > 64:
        why.append("source_id is required (<= 64 chars)")
    try:
        v = float(r.get("value"))
        if not math.isfinite(v):
            raise ValueError
    except (TypeError, ValueError):
        v = None; why.append("value must be a finite number")
    try:
        t = _ts(r.get("timestamp"))
        if t > now + timedelta(seconds=FUTURE_TOL_S):
            why.append("timestamp is in the future (clock drift?)")
    except (TypeError, ValueError) as e:
        t = None; why.append(f"bad timestamp: {e}")
    if why:
        return None, why
    si = v * UNITS[q][unit]
    lo, hi = RANGE_SI[q]
    if not lo <= si <= hi:
        return None, [f"value {si:.2f} out of plausible range [{lo}, {hi}] after unit conversion"]
    return {"sensor_id": sid, "quantity": q, "value": v, "unit": unit, "value_si": round(si, 6), "ts": t.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "source_id": str(r["source_id"]), "source_type": st}, []


def ingest(readings: list[dict]) -> dict:
    if len(readings) > MAX_BATCH:
        raise ValueError(f"at most {MAX_BATCH} readings per request")
    sensors, now = N.sensors_by_id(), datetime.now(timezone.utc)
    accepted, rejected = 0, []
    with db.connect() as c:
        for i, r in enumerate(readings):
            ok, why = validate(r, sensors, now)
            if not ok:
                rejected.append({"index": i, "reasons": why}); continue
            cur = c.execute("INSERT OR IGNORE INTO readings(sensor_id,quantity,value,unit,value_si,ts,received_at,source_id,source_type) VALUES(?,?,?,?,?,?,?,?,?)",
                            (ok["sensor_id"], ok["quantity"], ok["value"], ok["unit"], ok["value_si"], ok["ts"], db.utcnow(), ok["source_id"], ok["source_type"]))
            if cur.rowcount:
                accepted += 1
            else:
                rejected.append({"index": i, "reasons": ["duplicate (sensor, timestamp, source)"]})
    return {"accepted": accepted, "rejected": rejected}


def status(now: Optional[datetime] = None) -> dict:
    """Per configured sensor: the latest ingested reading and its data-source state: LIVE_DEVICE / IMPORTED when fresh, STALE when older than
    AQUASCOPE_STALE_AFTER_S, UNAVAILABLE when nothing was ever ingested. (The simulator's own stream is labelled SIMULATED in the live frame.)"""
    now = now or datetime.now(timezone.utc)
    out = []
    with db.connect() as c:
        for sid in N.sensor_ids():
            r = c.execute("SELECT * FROM readings WHERE sensor_id=? ORDER BY ts DESC LIMIT 1", (sid,)).fetchone()
            if not r:
                out.append({"sensor_id": sid, "state": "UNAVAILABLE", "last": None}); continue
            age = (now - db.parse(r["ts"])).total_seconds()
            out.append({"sensor_id": sid, "state": "STALE" if age > stale_after_s() else r["source_type"], "age_s": round(age, 1),
                        "last": {"value_si": r["value_si"], "ts": r["ts"], "source_id": r["source_id"], "source_type": r["source_type"]}})
    counts: dict[str, int] = {}
    for o in out:
        counts[o["state"]] = counts.get(o["state"], 0) + 1
    return {"stale_after_s": stale_after_s(), "counts": counts, "sensors": out,
            "consumed_by_diagnosis": False,   # explicit: stored readings are NOT an input of the diagnosis pipeline (simulator telemetry only)
            "note": "No live connector exists; ingested readings are validated and stored only."}
