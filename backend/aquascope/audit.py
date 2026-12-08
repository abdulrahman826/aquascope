"""Append-only audit history (P1): one JSONL file, one lock, fsync per record.

append() never reports persisted=True unless the line was written and fsynced. Failures are returned to
the caller (and logged), never swallowed.

Retention policy: UNRESOLVED (owner decision). Nothing is deleted or rotated automatically.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import config as C
from .evidence import EvidenceRecord

log = logging.getLogger("aquascope.audit")
_LOCK = threading.Lock()   # ponytail: one process-wide lock; a real DB if multiple workers ever write
RETENTION_POLICY = "UNRESOLVED (owner decision); records are kept until deleted manually"


def audit_dir() -> Path:
    return Path(os.environ.get("AQUASCOPE_AUDIT_DIR") or C.DATA_DIR / "audit")


def log_path() -> Path:
    return audit_dir() / "evidence.jsonl"


@dataclass
class AuditResult:
    persisted: bool
    evidence_id: str
    error: Optional[str] = None


def append(rec: EvidenceRecord) -> AuditResult:
    line = rec.model_dump_json() + "\n"
    try:
        with _LOCK:
            p = log_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
    except Exception as e:  # any failure must be visible to the caller
        log.error("audit write failed for %s: %s", rec.evidence_id, e)
        return AuditResult(False, rec.evidence_id, f"{type(e).__name__}: {e}")
    return AuditResult(True, rec.evidence_id)


def timeline(subject: str) -> dict:
    """All records for one subject, oldest first. Unreadable lines are counted, not hidden."""
    records, corrupt = [], 0
    p = log_path()
    if p.exists():
        with _LOCK:
            lines = p.read_text(encoding="utf-8").splitlines()
        for ln in lines:
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except json.JSONDecodeError:
                corrupt += 1
                continue
            if r.get("subject") == subject:
                records.append(r)
    records.sort(key=lambda r: r.get("created_at", ""))
    return {"subject": subject, "records": records, "corrupt_lines": corrupt, "retention_policy": RETENTION_POLICY}


def operator_ref(operator_id: str) -> str:
    """Pseudonymous operator reference: sha256(per-install salt + id), first 16 hex chars."""
    salt_file = audit_dir() / ".salt"
    with _LOCK:
        if not salt_file.exists():
            salt_file.parent.mkdir(parents=True, exist_ok=True)
            salt_file.write_text(secrets.token_hex(16))
        salt = salt_file.read_text().strip()
    return hashlib.sha256((salt + operator_id.strip()).encode()).hexdigest()[:16]
