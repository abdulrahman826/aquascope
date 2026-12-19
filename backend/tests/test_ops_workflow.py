"""R3: alerts (dedup, traceability, timing), work-order lifecycle (backend-enforced), fault history, monthly reports, restart persistence."""
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from aquascope.api import app
from aquascope.ops import db, security as S, service as V

PW = "correct-horse-battery-1"


def diag(family="leak", loc="P037", kind="pipe", action="INVESTIGATE", conf=62.0, state="models_disagree"):
    return {"family": family, "subtype": f"{family}_x", "confidence": {"percent": conf}, "uncertainty": {"state": state},
            "location": {"kind": kind, "candidates": [{"id": loc, "probability": .5}]}, "recommendation": {"action": action}}


@pytest.fixture()
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("AQUASCOPE_AUTH", "on"); monkeypatch.setenv("AQUASCOPE_DB", str(tmp_path / "ops.db"))
    monkeypatch.setenv("AQUASCOPE_JWT_SECRET", "x" * 40)
    S.LIMITER.reset()
    for u, r in (("opa", "operator"), ("eng", "engineer"), ("eng2", "engineer"), ("adm", "admin")):
        S.create_user(u, PW, r)
    return tmp_path


def _client(env):
    c, cache = TestClient(app), {}
    def h(u):   # one login per user (the login endpoint is rate-limited by design)
        if u not in cache:
            cache[u] = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": PW}).json()["access_token"]}
        return cache[u]
    return c, h


# ---------------------------------------------------------------- alerts
def test_normal_diagnosis_raises_no_alert_but_insufficient_data_does(env):
    assert V.record_diagnosis(diag("normal", action="ABSTAIN"), "s1") is None
    r = V.record_diagnosis(diag("normal", action="ABSTAIN", state="insufficient_data"), "s2")
    assert r and r["created"] and V.get_alert(r["alert_id"])["severity"] == "low"


def test_alert_is_traceable_and_timed_under_one_minute(env):
    t = time.time()
    r = V.record_diagnosis(diag(action="ACT-NOW"), "scn1", diag_done=t)
    a = V.get_alert(r["alert_id"])
    assert a["status"] == "NEW" and a["severity"] == "high" and a["scenario_id"] == "scn1" and a["location_id"] == "P037" and a["data_source"] == "SIMULATED"
    assert a["persist_latency_ms"] is not None and a["persist_latency_ms"] < 60_000
    assert len(a["diagnoses"]) == 1 and a["diagnoses"][0]["alert_id"] == a["id"]


def test_repeated_diagnoses_update_one_alert(env):
    ids = {V.record_diagnosis(diag(loc=l), "scn1")["alert_id"] for l in ("P037", "P037", "P099", "P037")}
    assert len(ids) == 1
    a = V.get_alert(ids.pop())
    assert a["occurrences"] == 4 and len(a["diagnoses"]) == 4 and a["location_id"] == "P037" and a["latest_location_id"] == "P037"
    assert len(V.list_alerts()) == 1
    assert V.history("P037")["incidents"] == 1 and V.history("P037")["diagnosis_events"] == 4   # counted once as a fault
    assert V.history("P099")["incidents"] == 0                                                    # wobble does not create a second fault


def test_severity_never_downgrades_and_different_families_are_separate_alerts(env):
    a = V.record_diagnosis(diag(action="ACT-NOW"), "s")["alert_id"]
    V.record_diagnosis(diag(action="INVESTIGATE"), "s")
    assert V.get_alert(a)["severity"] == "high"
    assert V.record_diagnosis(diag("sensor", loc="PS01", kind="sensor"), "s")["alert_id"] != a


def test_resolved_alert_allows_a_new_alert_for_a_recurrence(env):
    a = V.record_diagnosis(diag(), "s")["alert_id"]
    V.resolve(a, "eng", "false alarm")
    b = V.record_diagnosis(diag(), "s")
    assert b["created"] and b["alert_id"] != a


def test_alert_state_transitions(env):
    a = V.record_diagnosis(diag(), "s")["alert_id"]
    assert V.acknowledge(a, "opa")["status"] == "ACKNOWLEDGED" and V.get_alert(a)["acknowledged_by"] == "opa"
    with pytest.raises(V.Conflict):
        V.acknowledge(a, "opa")
    assert V.resolve(a, "eng", "ok")["status"] == "RESOLVED"
    with pytest.raises(V.Conflict):
        V.resolve(a, "eng", "again")
    with pytest.raises(V.NotFound):
        V.get_alert("AL-NOPE")


# ---------------------------------------------------------------- work orders
def _wo():
    a = V.record_diagnosis(diag(), "s")["alert_id"]
    crew = V.create_crew("Crew North")["id"]
    return a, V.create_work_order(a, "opa")["id"], crew


def test_full_lifecycle_create_assign_work_verify_close(env):
    a, w, crew = _wo()
    assert V.get_work_order(w)["status"] == "OPEN" and V.get_alert(a)["status"] == "ACKNOWLEDGED"
    assert V.assign(w, crew, "eng")["status"] == "ASSIGNED"
    assert V.start(w, "opa")["status"] == "IN_PROGRESS"
    assert V.complete(w, "opa", "Replaced 3 m of DN200 pipe")["status"] == "REPAIR_COMPLETED"
    assert V.get_alert(a)["status"] == "ACKNOWLEDGED"                                     # repair done != fault verified
    assert V.verify(w, "eng", True, "Pressure restored at J07; no flow imbalance")["status"] == "VERIFIED"
    done = V.close(w, "eng")
    assert done["status"] == "CLOSED" and done["closed_by"] == "eng" and V.get_alert(a)["status"] == "RESOLVED"
    assert [e["to_status"] for e in done["events"]] == ["OPEN", "ASSIGNED", "IN_PROGRESS", "REPAIR_COMPLETED", "VERIFIED", "CLOSED"]
    assert done["assignments"][0]["crew"] == "Crew North"


@pytest.mark.parametrize("steps", [["start"], ["complete"], ["verify"], ["close"], ["assign", "complete"], ["assign", "start", "verify"], ["assign", "start", "close"],
                                   ["assign", "start", "complete", "close"]])
def test_invalid_transitions_are_rejected_in_the_backend(env, steps):
    _, w, crew = _wo()
    fn = {"assign": lambda: V.assign(w, crew, "eng"), "start": lambda: V.start(w, "opa"), "complete": lambda: V.complete(w, "opa", "n"),
          "verify": lambda: V.verify(w, "eng", True, "n"), "close": lambda: V.close(w, "eng")}
    for s in steps[:-1]:
        fn[s]()
    with pytest.raises(V.Conflict, match="invalid transition"):
        fn[steps[-1]]()


def test_verifier_must_differ_from_completer_and_failed_verification_reopens(env):
    _, w, crew = _wo()
    V.assign(w, crew, "eng"); V.start(w, "eng"); V.complete(w, "eng", "fixed")
    with pytest.raises(V.Conflict, match="someone other"):
        V.verify(w, "eng", True, "looks fine")
    assert V.verify(w, "eng2", False, "still leaking at joint")["status"] == "IN_PROGRESS"
    V.complete(w, "eng", "re-sealed joint")
    assert V.verify(w, "eng2", True, "dry; pressure normal")["status"] == "VERIFIED"


def test_required_notes_and_crew(env):
    _, w, crew = _wo()
    with pytest.raises(V.NotFound):
        V.assign(w, 999, "eng")
    V.assign(w, crew, "eng"); V.start(w, "opa")
    for bad in ("", "   "):
        with pytest.raises(ValueError):
            V.complete(w, "opa", bad)
    V.complete(w, "opa", "ok")
    with pytest.raises(ValueError):
        V.verify(w, "eng", True, " ")


def test_one_active_work_order_per_alert_and_cancel_rules(env):
    a, w, crew = _wo()
    with pytest.raises(V.Conflict):
        V.create_work_order(a, "opa")
    with pytest.raises(ValueError):
        V.cancel(w, "eng", "")
    V.cancel(w, "eng", "duplicate of another job")
    assert V.get_work_order(w)["status"] == "CANCELLED"
    with pytest.raises(V.Conflict):
        V.assign(w, crew, "eng")                                   # terminal
    assert V.create_work_order(a, "opa")["id"] != w                  # alert can get a fresh order after cancellation


def test_reassign_keeps_assignment_history(env):
    _, w, c1 = _wo()
    c2 = V.create_crew("Crew South")["id"]
    V.assign(w, c1, "eng"); V.assign(w, c2, "eng")
    d = V.get_work_order(w)
    assert d["crew_id"] == c2 and [x["crew"] for x in d["assignments"]] == ["Crew North", "Crew South"]


def test_cannot_resolve_alert_with_active_work_order_or_create_from_resolved(env):
    a, w, _ = _wo()
    with pytest.raises(V.Conflict):
        V.resolve(a, "eng", "x")
    V.cancel(w, "eng", "n/a"); V.resolve(a, "eng", "x")
    with pytest.raises(V.Conflict):
        V.create_work_order(a, "opa")


# ---------------------------------------------------------------- history & reports
def _close_wo(loc, scenario, started, completed):
    a = V.record_diagnosis(diag(loc=loc), scenario)["alert_id"]
    crew = V.list_crews()[0]["id"] if V.list_crews() else V.create_crew("C")["id"]
    w = V.create_work_order(a, "opa")["id"]
    V.assign(w, crew, "eng"); V.start(w, "opa"); V.complete(w, "opa", "done"); V.verify(w, "eng", True, "ok"); V.close(w, "eng")
    with db.connect() as c:
        c.execute("UPDATE work_orders SET started_at=?, repair_completed_at=? WHERE id=?", (started, completed, w))
    return a, w


def test_history_per_element_and_repair_time(env):
    _close_wo("P010", "s1", "2026-01-05T08:00:00.000Z", "2026-01-05T11:30:00.000Z")
    h = V.history("P010")
    assert h["incidents"] == 1 and h["repairs"][0]["repair_seconds"] == 3.5 * 3600 and h["work_orders"][0]["status"] == "CLOSED"
    assert V.history("P011") == {**V.history("P011"), "incidents": 0, "work_orders": []}


def test_monthly_report_counts_stats_and_boundaries(env):
    for i, (loc, st, co) in enumerate([("P1", "2026-01-05T08:00:00.000Z", "2026-01-05T10:00:00.000Z"), ("P2", "2026-01-06T08:00:00.000Z", "2026-01-06T14:00:00.000Z")]):
        a, w = _close_wo(loc, f"s{i}", st, co)
    V.record_diagnosis(diag("sensor", loc="PS02", kind="sensor"), "s9")            # an open alert with no work order
    now = datetime.now(timezone.utc)
    r = V.monthly_report(now.year, now.month)
    assert r["total_faults"] == 3 and r["fault_categories"] == {"leak": 2, "sensor": 1} and r["alerts_raised"] == 3
    assert r["work_orders_created"] == 2 and r["work_orders_closed"] == 2
    assert r["affected_elements"] == ["P1", "P2", "PS02"] and r["outstanding_work_orders"] == []
    assert r["generated_at"].endswith("Z") and r["period"]["time_zone"] == "UTC"
    # repair-time stats use the forced Jan-2026 completion dates, so they appear in January, not now
    jan = V.monthly_report(2026, 1)
    assert jan["repair_time"]["count"] == 2 and jan["repair_time"]["mean_hours"] == 4.0 and jan["repair_time"]["median_hours"] == 4.0
    assert jan["total_faults"] == 0 and jan["incident_resolution_time"]["count"] == 0


def test_report_empty_month_outstanding_and_incomplete_repairs(env):
    e = V.monthly_report(2020, 2)
    assert e["total_faults"] == 0 and e["repair_time"]["mean_hours"] is None and e["outstanding_work_orders"] == [] and e["fault_categories"] == {}
    a, w, _ = _wo()
    now = datetime.now(timezone.utc)
    r = V.monthly_report(now.year, now.month)
    assert [o["id"] for o in r["outstanding_work_orders"]] == [w] and r["repair_time"]["count"] == 0   # incomplete repair is excluded from averages


def test_report_month_boundaries_and_time_zone(env):
    a = V.record_diagnosis(diag(), "s")["alert_id"]
    with db.connect() as c:                                    # 2026-02-01 03:00 UTC = 2026-01-31 22:00 in New York
        c.execute("UPDATE alerts SET created_at='2026-02-01T03:00:00.000Z' WHERE id=?", (a,))
    assert V.monthly_report(2026, 2, "UTC")["total_faults"] == 1 and V.monthly_report(2026, 1, "UTC")["total_faults"] == 0
    assert V.monthly_report(2026, 1, "America/New_York")["total_faults"] == 1 and V.monthly_report(2026, 2, "America/New_York")["total_faults"] == 0
    with db.connect() as c:                                    # exactly at the boundary belongs to the NEXT month
        c.execute("UPDATE alerts SET created_at='2026-03-01T00:00:00.000Z' WHERE id=?", (a,))
    assert V.monthly_report(2026, 2)["total_faults"] == 0 and V.monthly_report(2026, 3)["total_faults"] == 1
    assert V.monthly_report(2024, 12)["period"]["end_exclusive"].startswith("2025-01-01")
    for bad in ((2026, 13, "UTC"), (2026, 1, "Mars/Base")):
        with pytest.raises(ValueError):
            V.monthly_report(*bad)


def test_state_survives_restart(env):
    a, w, crew = _wo(); V.assign(w, crew, "eng")
    db._READY.clear()                                          # new process: schema re-opened from the file
    assert V.get_work_order(w)["status"] == "ASSIGNED" and V.get_alert(a)["occurrences"] == 1


# ---------------------------------------------------------------- HTTP end to end with a real diagnosis
def test_http_workflow_from_real_diagnosis_to_closed_work_order(env, monkeypatch):
    c, h = _client(env)
    sc = c.post("/api/city/scenarios", json={"event_class": "abrupt_leak", "seed": 4242, "severity": 0.6, "location": "P037"}, headers=h("eng"))
    assert sc.status_code == 200
    sid = sc.json()["scenario_id"]
    d1 = c.post(f"/api/city/scenarios/{sid}/diagnose?end=216", headers=h("opa")).json()
    d2 = c.post(f"/api/city/scenarios/{sid}/diagnose?end=216", headers=h("opa")).json()
    assert d1["alert"]["created"] is True and d2["alert"]["created"] is False and d1["alert"]["alert_id"] == d2["alert"]["alert_id"]
    assert d1["alert"]["persist_latency_ms"] < 60_000 and "ground_truth" not in str(d1)
    aid = d1["alert"]["alert_id"]
    assert c.post(f"/api/ops/alerts/{aid}/acknowledge", headers=h("opa")).json()["status"] == "ACKNOWLEDGED"
    wo = c.post(f"/api/ops/alerts/{aid}/work-orders", json={}, headers=h("opa"))
    assert wo.status_code == 201
    wid = wo.json()["id"]
    crew = c.post("/api/ops/crews", json={"name": "Crew A"}, headers=h("eng")).json()["id"]
    assert c.post(f"/api/ops/work-orders/{wid}/assign", json={"crew_id": crew}, headers=h("opa")).status_code == 403
    assert c.post(f"/api/ops/work-orders/{wid}/assign", json={"crew_id": crew}, headers=h("eng")).status_code == 200
    assert c.post(f"/api/ops/work-orders/{wid}/close", json={}, headers=h("eng")).status_code == 409          # cannot skip steps
    assert c.post(f"/api/ops/work-orders/{wid}/start", json={}, headers=h("opa")).status_code == 200
    assert c.post(f"/api/ops/work-orders/{wid}/complete", json={"repair_notes": "sealed"}, headers=h("opa")).status_code == 200
    assert c.post(f"/api/ops/work-orders/{wid}/verify", json={"passed": True, "note": "ok"}, headers=h("opa")).status_code == 403
    assert c.post(f"/api/ops/work-orders/{wid}/verify", json={"passed": True, "note": "pressure ok"}, headers=h("eng")).status_code == 200
    assert c.post(f"/api/ops/work-orders/{wid}/close", json={}, headers=h("eng")).json()["status"] == "CLOSED"
    assert c.get(f"/api/ops/alerts/{aid}", headers=h("opa")).json()["status"] == "RESOLVED"
    assert c.get("/api/ops/history/" + V.get_alert(aid)["location_id"], headers=h("opa")).json()["incidents"] == 1
    now = datetime.now(timezone.utc)
    rep = c.get(f"/api/ops/reports/monthly?year={now.year}&month={now.month}", headers=h("opa")).json()
    assert rep["work_orders_closed"] == 1 and rep["total_faults"] == 1
    acts = [e["action"] for e in c.get("/api/admin/audit?limit=200", headers=h("adm")).json()["events"]]
    assert {"auth.login", "workorder.create", "workorder.assign", "workorder.complete", "workorder.verify", "workorder.close", "alert.acknowledge"} <= set(acts)
