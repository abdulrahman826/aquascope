"""Safety invariants that P1+ work must never change, and the domain-separation boundary."""
import ast
from pathlib import Path

from aquascope import diagnosis
from aquascope.remediation import confirmation as K
from aquascope.remediation import config as RC
from aquascope.simulation import ScenarioSpec, run_scenario

PKG = Path(__file__).resolve().parents[1] / "aquascope"


def test_unlock_statuses_unchanged():
    assert RC.HYDRAULIC_UNLOCK_STATUSES == ("CONFIRMED_BY_INVESTIGATION", "OPERATOR_CONFIRMED")


def test_confirmation_thresholds_unchanged():
    assert RC.CONFIRMATION_MIN_POSTERIOR == 0.95


def test_from_diagnosis_never_unlocks():
    sc = run_scenario(ScenarioSpec(event_class="abrupt_leak", seed=108, severity=0.5, mismatch=0.0, location="121"))
    cd = K.from_diagnosis(diagnosis.diagnose_scenario(sc))
    assert cd.status not in RC.HYDRAULIC_UNLOCK_STATUSES and not cd.unlocks_hydraulic


def _imports(path: Path) -> set[str]:
    out = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom):
            out.add(("." * n.level) + (n.module or ""))
        elif isinstance(n, ast.Import):
            out.update(a.name for a in n.names)
    return out


def test_evidence_and_audit_do_not_touch_diagnosis_or_remediation():
    banned = ("diagnosis", "investigation", "remediation", "simulation", "physics", "models")
    for f in ("evidence.py", "audit.py", "audit_router.py"):
        bad = [m for m in _imports(PKG / f) if any(b in m for b in banned)]
        assert not bad, f"{f} imports {bad}"
