"""Alerts, work orders, fault history and monthly reports (R3). All rules are enforced here (not in the UI).

Alert lifecycle:  NEW -> ACKNOWLEDGED -> RESOLVED.   Repeated diagnoses of the same incident update ONE alert (dedup key scenario+family).
Work-order lifecycle (backend-enforced):
  OPEN -> ASSIGNED -> IN_PROGRESS -> REPAIR_COMPLETED -> VERIFIED -> CLOSED      (OPEN/ASSIGNED -> CANCELLED; failed verification -> IN_PROGRESS)
Repair time = started_at -> repair_completed_at.  Incident resolution time = alert created_at -> work order closed_at.  They are reported separately.
"""
from __future__ import annotations

import json
import secrets
import statistics
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from . import db

SEVERITY = {"ACT-NOW": "high", "INVESTIGATE": "medium", "ABSTAIN": "low"}
PRIORITY = {"high": "P1", "medium": "P2", "low": "P3"}
TRANSITIONS = {"OPEN": {"ASSIGNED", "CANCELLED"}, "ASSIGNED": {"ASSIGNED", "IN_PROGRESS", "CANCELLED"}, "IN_PROGRESS": {"REPAIR_COMPLETED"},
               "REPAIR_COMPLETED": {"VERIFIED", "IN_PROGRESS"}, "VERIFIED": {"CLOSED"}, "CLOSED": set(), "CANCELLED": set()}
ACTIVE_WO = ("OPEN", "ASSIGNED", "IN_PROGRESS", "REPAIR_COMPLETED", "VERIFIED")


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def _id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


# ================================================================ alerts
def _location(d: dict) -> tuple[Optional[str], Optional[str]]:
    loc = d.get("location") or {}
    c = (loc.get("candidates") or [None])[0]
    return loc.get("kind"), (c or {}).get("id")


def record_diagnosis(diag: dict, scenario_id: str, data_source: str = "SIMULATED", diag_done: Optional[float] = None) -> Optional[dict]:
    """Persist the alert for one diagnosis. Returns {alert_id, created, persist_latency_ms} or None when nothing needs an alert
    (a normal diagnosis with sufficient data). `diag_done` is time.time() when the diagnosis finished; the latency recorded is
    diagnosis-finished -> alert-committed."""
    t_done = diag_done if diag_done is not None else time.time()
    family, unc = diag.get("family"), (diag.get("uncertainty") or {}).get("state")
    if family == "normal" and unc != "insufficient_data":
        return None
    kind, loc_id = _location(diag)
    action = (diag.get("recommendation") or {}).get("action")
    conf = (diag.get("confidence") or {}).get("percent")
    sev = SEVERITY.get(action, "low")
    key = f"{scenario_id}|{family}"
    diag_at = datetime.fromtimestamp(t_done, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    with db.connect() as c:
        a = c.execute("SELECT * FROM alerts WHERE incident_key=? AND status!='RESOLVED' ORDER BY created_at DESC LIMIT 1", (key,)).fetchone()
        now = db.utcnow()
        if a:
            aid, created = a["id"], False
            rank = {"low": 0, "medium": 1, "high": 2}
            c.execute("UPDATE alerts SET occurrences=occurrences+1, last_seen_at=?, latest_location_id=?, confidence_pct=?, action=?, severity=? WHERE id=?",
                      (now, loc_id, conf, action, sev if rank[sev] > rank[a["severity"]] else a["severity"], aid))
            lat = None
        else:
            aid, created = _id("AL"), True
            summary = f"{family}{'/' + diag['subtype'] if diag.get('subtype') else ''} suspected at {kind or 'unknown'} {loc_id or '-'} ({conf}% family confidence, {action})"
            lat = round((time.time() - t_done) * 1000, 1)
            c.execute("INSERT INTO alerts(id,incident_key,scenario_id,data_source,family,subtype,location_kind,location_id,latest_location_id,severity,action,"
                      "confidence_pct,status,occurrences,diagnosis_at,created_at,persist_latency_ms,last_seen_at,summary) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'NEW',1,?,?,?,?,?)",
                      (aid, key, scenario_id, data_source, family, diag.get("subtype"), kind, loc_id, loc_id, sev, action, conf, diag_at, now, lat, now, summary))
        c.execute("INSERT INTO diagnosis_events(alert_id,scenario_id,family,location_id,confidence_pct,action,diagnosis_at,recorded_at) VALUES(?,?,?,?,?,?,?,?)",
                  (aid, scenario_id, family, loc_id, conf, action, diag_at, now))
    return {"alert_id": aid, "created": created, "persist_latency_ms": lat}


def list_alerts(status: Optional[str] = None, limit: int = 100) -> list[dict]:
    q, a = "SELECT * FROM alerts", []
    if status:
        q += " WHERE status=?"; a.append(status)
    with db.connect() as c:
        return db.rows(c.execute(q + " ORDER BY created_at DESC LIMIT ?", (*a, min(max(limit, 1), 500))))


def get_alert(aid: str) -> dict:
    with db.connect() as c:
        a = c.execute("SELECT * FROM alerts WHERE id=?", (aid,)).fetchone()
        if not a:
            raise NotFound(f"alert {aid} not found")
        return {**dict(a), "diagnoses": db.rows(c.execute("SELECT * FROM diagnosis_events WHERE alert_id=? ORDER BY id", (aid,))),
                "work_orders": db.rows(c.execute("SELECT id,status,priority,crew_id,created_at FROM work_orders WHERE alert_id=? ORDER BY created_at", (aid,)))}


def acknowledge(aid: str, actor: str) -> dict:
    with db.connect() as c:
        a = c.execute("SELECT status FROM alerts WHERE id=?", (aid,)).fetchone()
        if not a:
            raise NotFound(f"alert {aid} not found")
        if a["status"] != "NEW":
            raise Conflict(f"alert is {a['status']}; only a NEW alert can be acknowledged")
        c.execute("UPDATE alerts SET status='ACKNOWLEDGED', acknowledged_by=?, acknowledged_at=? WHERE id=?", (actor, db.utcnow(), aid))
    return get_alert(aid)


def resolve(aid: str, actor: str, note: str) -> dict:
    with db.connect() as c:
        a = c.execute("SELECT status FROM alerts WHERE id=?", (aid,)).fetchone()
        if not a:
            raise NotFound(f"alert {aid} not found")
        if a["status"] == "RESOLVED":
            raise Conflict("alert is already RESOLVED")
        open_wo = c.execute("SELECT id FROM work_orders WHERE alert_id=? AND status IN ('OPEN','ASSIGNED','IN_PROGRESS','REPAIR_COMPLETED','VERIFIED')", (aid,)).fetchone()
        if open_wo:
            raise Conflict(f"work order {open_wo['id']} is still active; close or cancel it first")
        c.execute("UPDATE alerts SET status='RESOLVED', resolved_by=?, resolved_at=?, resolution_note=? WHERE id=?", (actor, db.utcnow(), note, aid))
    return get_alert(aid)


# ================================================================ crews
def create_crew(name: str) -> dict:
    name = name.strip()
    if not name:
        raise ValueError("crew name is required")
    with db.connect() as c:
        if c.execute("SELECT 1 FROM crews WHERE name=?", (name,)).fetchone():
            raise Conflict("crew already exists")
        cur = c.execute("INSERT INTO crews(name,created_at) VALUES(?,?)", (name, db.utcnow()))
        return {"id": cur.lastrowid, "name": name, "active": True}


def list_crews() -> list[dict]:
    with db.connect() as c:
        return db.rows(c.execute("SELECT id,name,active FROM crews ORDER BY name"))


# ================================================================ work orders
def create_work_order(aid: str, actor: str, description: Optional[str] = None, priority: Optional[str] = None) -> dict:
    with db.connect() as c:
        a = c.execute("SELECT * FROM alerts WHERE id=?", (aid,)).fetchone()
        if not a:
            raise NotFound(f"alert {aid} not found")
        if a["status"] == "RESOLVED":
            raise Conflict("alert is RESOLVED; a work order cannot be created from it")
        act = c.execute("SELECT id FROM work_orders WHERE alert_id=? AND status IN ('OPEN','ASSIGNED','IN_PROGRESS','REPAIR_COMPLETED','VERIFIED')", (aid,)).fetchone()
        if act:
            raise Conflict(f"alert already has an active work order ({act['id']})")
        wid, now = _id("WO"), db.utcnow()
        prio = priority or PRIORITY[a["severity"]]
        if prio not in ("P1", "P2", "P3"):
            raise ValueError("priority must be P1, P2 or P3")
        c.execute("INSERT INTO work_orders(id,alert_id,status,priority,location_kind,location_id,description,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (wid, aid, "OPEN", prio, a["location_kind"], a["location_id"], description or a["summary"], actor, now, now))
        c.execute("INSERT INTO work_order_events(wo_id,ts,actor,from_status,to_status,note) VALUES(?,?,?,?,?,?)", (wid, now, actor, None, "OPEN", "created from " + aid))
        if a["status"] == "NEW":
            c.execute("UPDATE alerts SET status='ACKNOWLEDGED', acknowledged_by=?, acknowledged_at=? WHERE id=?", (actor, now, aid))
    return get_work_order(wid)


def _wo(c, wid: str):
    w = c.execute("SELECT * FROM work_orders WHERE id=?", (wid,)).fetchone()
    if not w:
        raise NotFound(f"work order {wid} not found")
    return w


def _move(c, w, to: str, actor: str, note: Optional[str], **cols) -> None:
    if to not in TRANSITIONS[w["status"]]:
        raise Conflict(f"invalid transition {w['status']} -> {to}")
    now = db.utcnow()
    sets = ", ".join(f"{k}=?" for k in cols)
    c.execute(f"UPDATE work_orders SET status=?, updated_at=?{', ' + sets if sets else ''} WHERE id=?", (to, now, *cols.values(), w["id"]))
    c.execute("INSERT INTO work_order_events(wo_id,ts,actor,from_status,to_status,note) VALUES(?,?,?,?,?,?)", (w["id"], now, actor, w["status"], to, note))


def assign(wid: str, crew_id: int, actor: str) -> dict:
    with db.connect() as c:
        w = _wo(c, wid)
        crew = c.execute("SELECT * FROM crews WHERE id=?", (crew_id,)).fetchone()
        if not crew or not crew["active"]:
            raise NotFound(f"crew {crew_id} not found or inactive")
        now = db.utcnow()
        _move(c, w, "ASSIGNED", actor, f"assigned to crew {crew['name']}", crew_id=crew_id, assigned_at=now)
        c.execute("INSERT INTO assignment_history(wo_id,crew_id,assigned_by,ts) VALUES(?,?,?,?)", (wid, crew_id, actor, now))
    return get_work_order(wid)


def start(wid: str, actor: str, note: Optional[str] = None) -> dict:
    with db.connect() as c:
        w = _wo(c, wid)
        if w["status"] == "ASSIGNED" and not w["crew_id"]:
            raise Conflict("no crew assigned")
        _move(c, w, "IN_PROGRESS", actor, note or ("rework after failed verification" if w["status"] == "REPAIR_COMPLETED" else "work started"),
              **({"started_at": db.utcnow()} if w["status"] == "ASSIGNED" else {}))
    return get_work_order(wid)


def complete(wid: str, actor: str, repair_notes: str) -> dict:
    if not repair_notes or not repair_notes.strip():
        raise ValueError("repair notes are required to complete a repair")
    with db.connect() as c:
        w = _wo(c, wid)
        _move(c, w, "REPAIR_COMPLETED", actor, repair_notes.strip(), repair_completed_at=db.utcnow(), repair_completed_by=actor, repair_notes=repair_notes.strip())
    return get_work_order(wid)


def verify(wid: str, actor: str, passed: bool, note: str) -> dict:
    """Independent physical verification. The verifier must differ from the person who recorded the repair as complete."""
    if not note or not note.strip():
        raise ValueError("a verification note (what was checked) is required")
    with db.connect() as c:
        w = _wo(c, wid)
        if w["status"] != "REPAIR_COMPLETED":
            raise Conflict(f"invalid transition {w['status']} -> {'VERIFIED' if passed else 'IN_PROGRESS'}")
        if w["repair_completed_by"] == actor:
            raise Conflict("verification must be done by someone other than the user who completed the repair")
        if passed:
            _move(c, w, "VERIFIED", actor, note.strip(), verified_by=actor, verified_at=db.utcnow(), verification_note=note.strip())
        else:
            _move(c, w, "IN_PROGRESS", actor, "verification FAILED: " + note.strip())
    return get_work_order(wid)


def close(wid: str, actor: str, note: Optional[str] = None) -> dict:
    with db.connect() as c:
        w = _wo(c, wid)
        now = db.utcnow()
        _move(c, w, "CLOSED", actor, note or "closed", closed_by=actor, closed_at=now)
        c.execute("UPDATE alerts SET status='RESOLVED', resolved_by=?, resolved_at=?, resolution_note=? WHERE id=? AND status!='RESOLVED'",
                  (actor, now, f"closed via work order {wid}", w["alert_id"]))
    return get_work_order(wid)


def cancel(wid: str, actor: str, note: str) -> dict:
    if not note or not note.strip():
        raise ValueError("a reason is required to cancel")
    with db.connect() as c:
        w = _wo(c, wid)
        _move(c, w, "CANCELLED", actor, note.strip())
    return get_work_order(wid)


def get_work_order(wid: str) -> dict:
    with db.connect() as c:
        w = _wo(c, wid)
        return {**dict(w), "events": db.rows(c.execute("SELECT * FROM work_order_events WHERE wo_id=? ORDER BY id", (wid,))),
                "assignments": db.rows(c.execute("SELECT a.*, cr.name AS crew FROM assignment_history a JOIN crews cr ON cr.id=a.crew_id WHERE wo_id=? ORDER BY a.id", (wid,)))}


def list_work_orders(status: Optional[str] = None, limit: int = 100) -> list[dict]:
    q, a = "SELECT w.*, c.name AS crew FROM work_orders w LEFT JOIN crews c ON c.id=w.crew_id", []
    if status:
        q += " WHERE w.status=?"; a.append(status)
    with db.connect() as c:
        return db.rows(c.execute(q + " ORDER BY w.created_at DESC LIMIT ?", (*a, min(max(limit, 1), 500))))


# ================================================================ history
def history(element_id: str) -> dict:
    """Fault history of one pipe/node/sensor/zone/pump. `incidents` counts ALERTS (one per ongoing fault), never raw diagnoses."""
    with db.connect() as c:
        alerts = db.rows(c.execute("SELECT * FROM alerts WHERE location_id=? ORDER BY created_at DESC", (element_id,)))
        wos = db.rows(c.execute("SELECT * FROM work_orders WHERE location_id=? ORDER BY created_at DESC", (element_id,)))
        ids = [a["id"] for a in alerts]
        ev = db.rows(c.execute(f"SELECT * FROM diagnosis_events WHERE alert_id IN ({','.join('?' * len(ids))}) ORDER BY id", ids)) if ids else []
        wev = db.rows(c.execute(f"SELECT e.* FROM work_order_events e JOIN work_orders w ON w.id=e.wo_id WHERE w.location_id=? ORDER BY e.id", (element_id,)))
    repairs = [w for w in wos if w["repair_completed_at"]]
    return {"element_id": element_id, "incidents": len(alerts), "diagnosis_events": len(ev), "alerts": alerts, "work_orders": wos,
            "repairs": [{"work_order_id": w["id"], "started_at": w["started_at"], "repair_completed_at": w["repair_completed_at"], "verified_at": w["verified_at"],
                         "closed_at": w["closed_at"], "repair_seconds": _secs(w["started_at"], w["repair_completed_at"])} for w in repairs],
            "diagnosis_timeline": ev, "work_order_events": wev}


def _secs(a: Optional[str], b: Optional[str]) -> Optional[float]:
    return round((db.parse(b) - db.parse(a)).total_seconds(), 1) if a and b else None


# ================================================================ monthly report
def monthly_report(year: int, month: int, tz: str = "UTC") -> dict:
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        raise ValueError("year/month out of range")
    try:
        zone = ZoneInfo(tz)
    except Exception:
        raise ValueError(f"unknown time zone {tz!r}")
    start = datetime(year, month, 1, tzinfo=zone)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=zone)
    s_utc, e_utc = (x.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z") for x in (start, end))
    with db.connect() as c:
        alerts = db.rows(c.execute("SELECT * FROM alerts WHERE created_at>=? AND created_at<?", (s_utc, e_utc)))
        wo_created = db.rows(c.execute("SELECT * FROM work_orders WHERE created_at>=? AND created_at<?", (s_utc, e_utc)))
        wo_done = db.rows(c.execute("SELECT * FROM work_orders WHERE repair_completed_at>=? AND repair_completed_at<?", (s_utc, e_utc)))
        closed = db.rows(c.execute("SELECT w.*, a.created_at AS alert_created FROM work_orders w JOIN alerts a ON a.id=w.alert_id WHERE closed_at>=? AND closed_at<?", (s_utc, e_utc)))
        outstanding = db.rows(c.execute("SELECT id,status,priority,location_id,created_at FROM work_orders WHERE status IN ('OPEN','ASSIGNED','IN_PROGRESS','REPAIR_COMPLETED','VERIFIED') AND created_at<?", (e_utc,)))
    rep = [x for x in (_secs(w["started_at"], w["repair_completed_at"]) for w in wo_done) if x is not None]
    res = [_secs(w["alert_created"], w["closed_at"]) for w in closed]
    stat = lambda v: {"count": len(v), "mean_hours": round(statistics.mean(v) / 3600, 3), "median_hours": round(statistics.median(v) / 3600, 3)} if v else {"count": 0, "mean_hours": None, "median_hours": None}
    cats: dict[str, int] = {}
    for a in alerts:
        cats[a["family"]] = cats.get(a["family"], 0) + 1
    return {"period": {"year": year, "month": month, "time_zone": tz, "start": start.isoformat(), "end_exclusive": end.isoformat(), "start_utc": s_utc, "end_utc": e_utc},
            "generated_at": db.utcnow(), "data_source_note": "Counts are alerts (one per ongoing fault), not diagnoses. Data are SIMULATED unless an alert says otherwise.",
            "total_faults": len(alerts), "fault_categories": cats,
            "affected_elements": sorted({a["location_id"] for a in alerts if a["location_id"]}),
            "alerts_raised": len(alerts), "work_orders_created": len(wo_created), "work_orders_repair_completed": len(wo_done), "work_orders_closed": len(closed),
            "repair_time": {"definition": "work started -> repair recorded complete", **stat(rep), "incomplete_excluded": sum(1 for w in wo_done if not w["started_at"])},
            "incident_resolution_time": {"definition": "alert created -> work order closed", **stat([x for x in res if x is not None])},
            "outstanding_work_orders": outstanding}
