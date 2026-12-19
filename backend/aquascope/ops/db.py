"""SQLite persistence for the operations layer. One short-lived connection per call (safe across FastAPI worker threads).

Times are stored as UTC ISO-8601 strings with a trailing 'Z'. The audit table is append-only: triggers reject UPDATE and DELETE.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .. import config as C

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('operator','engineer','admin')), active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL, last_login_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  jti TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), issued_at TEXT NOT NULL, expires_at TEXT NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, request_id TEXT, actor TEXT, role TEXT, action TEXT NOT NULL, target TEXT,
  result TEXT NOT NULL, detail TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit_log is append-only'); END;
CREATE TABLE IF NOT EXISTS crews(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts(
  id TEXT PRIMARY KEY, incident_key TEXT NOT NULL, scenario_id TEXT, data_source TEXT NOT NULL, family TEXT NOT NULL, subtype TEXT,
  location_kind TEXT, location_id TEXT, latest_location_id TEXT, severity TEXT NOT NULL, action TEXT, confidence_pct REAL,
  status TEXT NOT NULL CHECK(status IN ('NEW','ACKNOWLEDGED','RESOLVED')), occurrences INTEGER NOT NULL DEFAULT 1,
  diagnosis_at TEXT NOT NULL, created_at TEXT NOT NULL, persist_latency_ms REAL, last_seen_at TEXT NOT NULL,
  acknowledged_by TEXT, acknowledged_at TEXT, resolved_by TEXT, resolved_at TEXT, resolution_note TEXT, summary TEXT);
CREATE INDEX IF NOT EXISTS ix_alert_key ON alerts(incident_key, status);
CREATE INDEX IF NOT EXISTS ix_alert_loc ON alerts(location_id);
CREATE TABLE IF NOT EXISTS diagnosis_events(
  id INTEGER PRIMARY KEY, alert_id TEXT NOT NULL REFERENCES alerts(id), scenario_id TEXT, family TEXT, location_id TEXT, confidence_pct REAL,
  action TEXT, diagnosis_at TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS work_orders(
  id TEXT PRIMARY KEY, alert_id TEXT NOT NULL REFERENCES alerts(id), status TEXT NOT NULL, priority TEXT NOT NULL,
  location_kind TEXT, location_id TEXT, description TEXT NOT NULL, crew_id INTEGER REFERENCES crews(id),
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, assigned_at TEXT, started_at TEXT, repair_completed_at TEXT, repair_completed_by TEXT,
  repair_notes TEXT, verified_by TEXT, verified_at TEXT, verification_note TEXT, closed_by TEXT, closed_at TEXT, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_wo_loc ON work_orders(location_id);
CREATE TABLE IF NOT EXISTS work_order_events(id INTEGER PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(id), ts TEXT NOT NULL,
  actor TEXT NOT NULL, from_status TEXT, to_status TEXT NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS readings(
  id INTEGER PRIMARY KEY, sensor_id TEXT NOT NULL, quantity TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, value_si REAL NOT NULL,
  ts TEXT NOT NULL, received_at TEXT NOT NULL, source_id TEXT NOT NULL, source_type TEXT NOT NULL CHECK(source_type IN ('LIVE_DEVICE','IMPORTED','SIMULATED')),
  UNIQUE(sensor_id, ts, source_id));
CREATE INDEX IF NOT EXISTS ix_read_sensor ON readings(sensor_id, ts);
CREATE TABLE IF NOT EXISTS assignment_history(id INTEGER PRIMARY KEY, wo_id TEXT NOT NULL REFERENCES work_orders(id),
  crew_id INTEGER NOT NULL REFERENCES crews(id), assigned_by TEXT NOT NULL, ts TEXT NOT NULL);
"""


def db_path() -> Path:
    return Path(os.environ.get("AQUASCOPE_DB") or C.DATA_DIR / "ops" / "aquascope.db")


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


_READY: set[str] = set()


@contextmanager
def connect():
    p = db_path()
    if str(p) not in _READY:
        p.parent.mkdir(parents=True, exist_ok=True)
        c0 = sqlite3.connect(p)
        c0.execute("PRAGMA journal_mode=WAL"); c0.executescript(SCHEMA); c0.commit(); c0.close()
        _READY.add(str(p))
    c = sqlite3.connect(p, timeout=10, isolation_level=None)   # explicit BEGIN/COMMIT below
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise
    finally:
        c.close()


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]
