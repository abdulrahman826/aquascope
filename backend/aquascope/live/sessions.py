"""Live sessions: one operator journey on one freshly simulated scenario (docs/integration/AQUASCOPE_CONTRACT_2.0.md §9).

    create ──simulate──▶ observed ──investigate──▶ decision_ready ──decide──▶ decided ──intervene──▶ verified
       any running stage may end in: failed | timeout | cancelled;  any session expires (idle or absolute TTL)

* Main simulates, diagnoses, investigates, decides and evaluates; nothing is computed by the client.
* Privileged truth (the spec, ground truth, hidden state, scenario id) stays in `Session._private`. At the end of the
  simulation Main publishes a commitment to the truth section; the authorised reveal returns the bytes that match it.
* EPANET runs on ONE worker thread and under the API's global EPANET lock, so live sessions never run concurrently
  with each other or with the REST routes. Each job has a deadline; a job past it is reported as `timeout` and its late
  result is discarded. Cancellation is cooperative (checked between pipeline steps).
* Live scenarios never touch backend/data/scenarios or the benchmark: seeds come from a reserved range outside every
  benchmark seed range, and nothing is written except the privileged audit log data/live/audit.jsonl.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from .. import config as C
from .. import engine as E
from ..contract import package as P
from ..contract.canonical import encode, sha256
from ..remediation.evaluate import TrueNetwork
from ..remediation.simulate import Intervention
from ..simulation import ScenarioSpec, resolve, run_scenario
from . import security as SEC

log = logging.getLogger("aquascope.live")

INSTANCE_ID = secrets.token_hex(8)          # changes on every Main start: clients detect a restart
STARTED_UTC = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


IDLE_TTL_S = _env_int("AQUASCOPE_LIVE_IDLE_TTL_S", 30 * 60)
ABSOLUTE_TTL_S = _env_int("AQUASCOPE_LIVE_ABSOLUTE_TTL_S", 2 * 3600)
MAX_SESSIONS = _env_int("AQUASCOPE_LIVE_MAX_SESSIONS", 16)
MAX_PENDING_JOBS = _env_int("AQUASCOPE_LIVE_MAX_PENDING", 4)
JOB_TIMEOUT_S = {"simulate": _env_int("AQUASCOPE_LIVE_TIMEOUT_SIMULATE_S", 60),
                 "investigate": _env_int("AQUASCOPE_LIVE_TIMEOUT_INVESTIGATE_S", 120),
                 "operator_confirm": _env_int("AQUASCOPE_LIVE_TIMEOUT_INVESTIGATE_S", 120),
                 "intervene": _env_int("AQUASCOPE_LIVE_TIMEOUT_INTERVENE_S", 120)}
MAX_REVEAL_FAILURES = 5
AUDIT_LOG = SEC.LIVE_DIR / "audit.jsonl"

TERMINAL = ("failed", "timeout", "cancelled", "expired")


class LiveError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Cancelled(Exception):
    pass


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def audit(event: str, sid: str, **kw) -> None:
    """Privileged, local, append-only event log (may contain truth; never served to clients)."""
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": now_utc(), "instance": INSTANCE_ID, "session": sid, "event": event, **kw},
                               default=str) + "\n")
    except OSError:
        log.exception("live audit log write failed")


@dataclass
class Session:
    id: str
    owner_hash: str
    created: float
    request: dict                                   # operator-safe echo of the request (no truth)
    last_access: float = 0.0
    state: str = "simulating"
    job: Optional[str] = None                      # running job name
    job_id: Optional[str] = None
    job_deadline: float = 0.0
    steps: list = field(default_factory=list)
    error: Optional[dict] = None
    cancel: threading.Event = field(default_factory=threading.Event)
    lock: threading.RLock = field(default_factory=threading.RLock)
    # operator-visible results (canonical section bytes / JSON payloads)
    observation: Optional[dict[str, bytes]] = None
    operator_package: Optional[dict[str, bytes]] = None
    decision: Optional[dict] = None
    outcome: Optional[dict] = None
    truth_commitment: Optional[dict] = None
    reveal_failures: int = 0
    revealed: bool = False
    # privileged: never serialised to a client except through the authorised reveal
    _private: dict = field(default_factory=dict, repr=False)

    def touch(self) -> None:
        self.last_access = time.monotonic()

    def expired(self, now: float) -> bool:
        return now - self.last_access > IDLE_TTL_S or now - self.created > ABSOLUTE_TTL_S

    def public(self) -> dict:
        running = self.job is not None
        return {
            "session_id": self.id, "instance_id": INSTANCE_ID, "state": self.state,
            "job": {"name": self.job, "deadline_s": max(0.0, round(self.job_deadline - time.monotonic(), 1))}
            if running else None,
            "steps": list(self.steps), "error": self.error, "request": self.request,
            "created_utc": self.request.get("created_utc"),
            "expires_in_s": round(max(0.0, min(IDLE_TTL_S - (time.monotonic() - self.last_access),
                                                 ABSOLUTE_TTL_S - (time.monotonic() - self.created))), 1),
            "available": {"observation": self.observation is not None,
                          "operator_package": self.operator_package is not None,
                          "outcome": self.outcome is not None,
                          "reveal": self.decision is not None and self.operator_package is not None},
            "truth_commitment": self.truth_commitment,
            "decision": self.decision,
            "supported_interventions": self._private.get("supported"),
        }


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aquascope-live")
        self._pending = 0
        self._janitor = threading.Thread(target=self._janitor_loop, name="aquascope-live-janitor", daemon=True)
        self._janitor.start()

    # -------------------------------------------------------------- bookkeeping
    def _janitor_loop(self) -> None:
        while True:
            time.sleep(30)
            try:
                self.sweep()
            except Exception:
                log.exception("live janitor failed")

    def sweep(self) -> None:
        now = time.monotonic()
        with self._lock:
            dead = [s for s in self._sessions.values() if s.expired(now)]
            for s in dead:
                s.cancel.set()
                del self._sessions[s.id]
        for s in dead:
            audit("expired", s.id)
            log.info("live session %s expired", s.id)
        for s in list(self._sessions.values()):       # deadline watchdog
            with s.lock:
                if s.job is not None and time.monotonic() > s.job_deadline:
                    self._fail(s, "timeout", "timeout",
                               f"Main did not finish '{s.job}' within {JOB_TIMEOUT_S[s.job]} s; the result, if it "
                               "arrives later, will be discarded")

    def stats(self) -> dict:
        with self._lock:
            n = len(self._sessions)
            active = sum(1 for s in self._sessions.values() if s.job is not None)
        return {"sessions": n, "max_sessions": MAX_SESSIONS, "running_jobs": active, "pending_jobs": self._pending,
                "max_pending_jobs": MAX_PENDING_JOBS, "worker_alive": not self._pool._shutdown}

    def get(self, sid: str, token: Optional[str]) -> Session:
        self.sweep()
        s = self._sessions.get(sid)
        if s is None:
            raise LiveError(404, "session_not_found",
                            "no such live session on this Main instance (it may have expired, been deleted, or Main "
                            "may have restarted)")
        if not SEC.token_matches(token, s.owner_hash):
            audit("access_denied", sid)
            raise LiveError(403, "forbidden", "this session belongs to another client (missing or wrong token)")
        s.touch()
        return s

    # -------------------------------------------------------------- jobs
    def _submit(self, s: Session, name: str, fn: Callable[[Session, str], None]) -> None:
        with self._lock:
            if self._pending >= MAX_PENDING_JOBS:
                raise LiveError(429, "busy", f"Main is already running {self._pending} live jobs; try again shortly")
            self._pending += 1
        job_id = secrets.token_hex(6)
        with s.lock:
            s.job, s.job_id, s.error = name, job_id, None
            s.job_deadline = time.monotonic() + JOB_TIMEOUT_S[name]
        self._pool.submit(self._run, s, name, job_id, fn)

    def _run(self, s: Session, name: str, job_id: str, fn) -> None:
        from ..api import SIM_LOCK           # the global EPANET lock shared with the REST routes
        try:
            if s.cancel.is_set() or s.job_id != job_id:
                return
            with SIM_LOCK:
                fn(s, job_id)
        except Cancelled:
            pass
        except Exception as e:
            log.exception("live job %s failed for session %s", name, s.id)
            with s.lock:
                if s.job_id == job_id:
                    code = "simulation_failed" if type(e).__name__ == "SimulationError" else "job_failed"
                    self._fail(s, "failed", code, f"{name} failed: {type(e).__name__}: {e}")
        finally:
            with self._lock:
                self._pending -= 1

    def _step(self, s: Session, job_id: str, label: str, t0: float) -> float:
        if s.cancel.is_set() or s.job_id != job_id:
            raise Cancelled()
        with s.lock:
            s.steps.append({"name": label, "seconds": round(time.perf_counter() - t0, 3)})
        return time.perf_counter()

    def _done(self, s: Session, job_id: str, state: str) -> bool:
        with s.lock:
            if s.job_id != job_id or s.cancel.is_set():
                return False                  # timed out / cancelled meanwhile: discard
            s.state, s.job, s.job_id = state, None, None
            return True

    def _fail(self, s: Session, state: str, code: str, message: str) -> None:
        stage = s.job
        s.state, s.job, s.job_id = state, None, None
        s.error = {"code": code, "message": message, "stage": stage}
        audit(state, s.id, stage=stage, message=message)

    # -------------------------------------------------------------- API operations
    def create(self, spec: ScenarioSpec, request_echo: dict) -> tuple[Session, str]:
        self.sweep()
        with self._lock:
            if len(self._sessions) >= MAX_SESSIONS:
                raise LiveError(429, "too_many_sessions",
                                f"Main holds {MAX_SESSIONS} live sessions; delete one or wait for one to expire")
            token = SEC.new_token()
            sid = "ls-" + secrets.token_hex(16)
            now = time.monotonic()
            s = Session(id=sid, owner_hash=SEC.token_hash(token), created=now, last_access=now,
                        request=request_echo | {"created_utc": now_utc()})
            s._private["spec"] = resolve(spec)
            s._private["nonce"] = secrets.token_hex(32)
            s._private["truth_nonce"] = secrets.token_hex(32)
            self._sessions[sid] = s
        audit("created", sid, spec=s._private["spec"].model_dump())
        log.info("live session %s created", sid)
        try:
            self._submit(s, "simulate", self._job_simulate)
        except LiveError:
            with self._lock:
                self._sessions.pop(sid, None)
            raise
        return s, token

    def investigate(self, s: Session) -> None:
        with s.lock:
            if s.job is not None:
                raise LiveError(409, "busy", f"session is running '{s.job}'")
            if s.state != "observed":
                raise LiveError(409, "wrong_state", f"investigation needs state 'observed' (session is '{s.state}')")
        self._submit(s, "investigate", self._job_investigate)

    def operator_confirm(self, s: Session, event_class: str, location: Optional[str], operator_id: str,
                         note: str) -> None:
        """A named operator asserts the fault (Main's OPERATOR_CONFIRMED state: recorded verbatim, NOT verified by
        AquaScope). Main re-plans on that assertion; the automatic pipeline's choices and counterfactuals are kept."""
        from ..remediation import confirmation as K
        with s.lock:
            if s.job is not None:
                raise LiveError(409, "busy", f"session is running '{s.job}'")
            if s.state != "decision_ready" or s.decision is not None:
                raise LiveError(409, "wrong_state", "an operator confirmation is possible only before the decision")
            try:
                cd = K.operator_confirmed(event_class, location, operator_id, note)
            except ValueError as e:
                raise LiveError(422, "invalid_confirmation", str(e))
            s._private["operator_cd"] = cd
            s._private["operator_note"] = {"operator_id": operator_id.strip(), "note": note.strip(),
                                           "at_utc": now_utc(), "event_class": event_class, "location": location}
        audit("operator_confirmation", s.id, **s._private["operator_note"])
        self._submit(s, "operator_confirm", self._job_operator_confirm)

    def decide(self, s: Session, action: str, kind: Optional[str], target: Optional[str]) -> None:
        with s.lock:
            if s.job is not None:
                raise LiveError(409, "busy", f"session is running '{s.job}'")
            if s.decision is not None:
                raise LiveError(409, "decision_locked", "a decision is already recorded for this session")
            if s.state != "decision_ready":
                raise LiveError(409, "wrong_state", f"a decision needs state 'decision_ready' (session is '{s.state}')")
            if action == "approve":
                iv = {"kind": kind, "target": target}
                if iv not in s._private["supported"] or kind == "none":
                    raise LiveError(422, "unsupported_intervention",
                                    f"{kind} on {target} is not one of the interventions Main evaluated for this "
                                    "scenario")
            else:
                iv = {"kind": "none", "target": None}
            s.decision = {"action": action, "intervention": iv, "at_utc": now_utc(),
                          "main_decision": s._private["decision_kind"]}
            s.state = "decided"
        audit("decision", s.id, decision=s.decision)
        self._submit(s, "intervene", self._job_intervene)

    def cancel(self, s: Session) -> None:
        with self._lock:
            self._sessions.pop(s.id, None)
        with s.lock:
            s.cancel.set()
            if s.job is not None:
                self._fail(s, "cancelled", "cancelled", "the session was cancelled")
        audit("deleted", s.id)

    def reveal(self, s: Session, key: Optional[str]) -> dict:
        with s.lock:
            if s.reveal_failures >= MAX_REVEAL_FAILURES:
                audit("reveal_locked", s.id)
                raise LiveError(429, "reveal_locked", "too many failed reveal attempts for this session")
            if s.decision is None or s.operator_package is None:
                audit("reveal_refused_no_decision", s.id)
                raise LiveError(409, "decision_required", "the truth is revealed only after a decision is recorded")
            if not SEC.reveal_key_matches(key):
                s.reveal_failures += 1
                audit("reveal_denied", s.id, failures=s.reveal_failures)
                log.warning("live session %s: reveal denied (%d failed attempts)", s.id, s.reveal_failures)
                raise LiveError(403, "reveal_denied", "the facilitator reveal key is missing or wrong")
            s.revealed = True
            files = s._private["reveal_files"]
        audit("revealed", s.id)
        log.info("live session %s: truth revealed to the facilitator", s.id)
        return {"files": {n: b.decode("utf-8") for n, b in files.items()},
                "truth_nonce": s._private["truth_nonce"], "truth_commitment": s.truth_commitment}

    # -------------------------------------------------------------- the jobs (worker thread, EPANET lock held)
    def _job_simulate(self, s: Session, job_id: str) -> None:
        t = time.perf_counter()
        sc = run_scenario(s._private["spec"])
        t = self._step(s, job_id, "simulate_72h", t)
        files = {"network.json": encode(P.network_section()), "observed.json": encode(P.observed_section(sc)),
                 "nominal.json": encode(P.nominal_section(sc))}
        for n, b in files.items():
            P.assert_no_truth(json.loads(b), (sc["scenario_id"],), n)
        truth_b = encode(P.truth_section({"scenario": sc}))
        commitment = sha256(f"aquascope.truth.v1:{s._private['truth_nonce']}:{sha256(truth_b)}".encode())
        t = self._step(s, job_id, "observation", t)
        with s.lock:
            if s.job_id != job_id:
                return
            s._private["scenario"] = sc
            s._private["truth_bytes"] = truth_b
            s.observation = files
            s.truth_commitment = {"alg": "sha256", "value": commitment,
                                  "construction": "sha256('aquascope.truth.v1:' + nonce + ':' + sha256(truth.json))"}
        if self._done(s, job_id, "observed"):
            audit("observed", s.id)

    def _job_investigate(self, s: Session, job_id: str) -> None:
        sc = s._private["scenario"]
        t = time.perf_counter()
        d = E.diagnosis(sc)
        t = self._step(s, job_id, "diagnosis", t)
        rec = E.investigation(sc, d)
        t = self._step(s, job_id, "investigation", t)
        node = rec.get("recommended_node")
        m = E.measurement(sc, rec, node) if node and rec.get("candidates") else None
        t = self._step(s, job_id, "measurement", t)
        cd, path = E.confirm_auto(sc, d)
        t = self._step(s, job_id, "confirmation", t)
        plan_r = E.plan(sc, d)
        pv = E.plan_payload(sc)
        t = self._step(s, job_id, "plan", t)
        ch = E.choices(d, plan_r)
        dec = E.decision(d, cd, plan_r, pv)
        tn = TrueNetwork(ScenarioSpec(**sc["spec"]))
        mem = P.membership(sc["scenario_id"], sc["seed"])
        if mem["scenario_id"] or mem["seed"]:
            raise RuntimeError(f"live scenario overlaps Main's committed data: {mem}")
        r = {"membership": mem, "scenario": sc, "diagnosis": E.plain(d), "investigation": E.plain(rec), "measurement": E.plain(m),
             "confirmation": E.confirmation_payload(cd, path, d), "plan": pv, "choices": ch, "decision": dec,
             "verification": E.verify_recommended(sc), "counterfactuals": E.counterfactual_outcomes(sc, ch, tn)}
        t = self._step(s, job_id, "decision", t)
        s._private["package_id"] = "live-" + secrets.token_hex(8)
        self._package(s, job_id, r, t, tn, pv, dec)

    def _package(self, s: Session, job_id: str, r: dict, t: float, tn, pv: dict, dec: dict) -> None:
        built = P.package_from_pipeline(r, package_id=s._private["package_id"],
                                        display_label=f"AquaScope live session {s.request.get('created_utc')}",
                                        nonce=s._private["nonce"], created_utc=now_utc())
        if built["reveal"]["truth.json"] != s._private["truth_bytes"]:
            raise RuntimeError("truth section changed between simulation and packaging")
        P.verify_files(built["operator"], built["reveal"])
        self._step(s, job_id, "package", t)
        with s.lock:
            if s.job_id != job_id:
                return
            s._private.update(tn=tn, reveal_files=built["reveal"], roots=built["roots"], pipeline=r,
                              supported=E.supported_interventions(pv), decision_kind=dec["kind"])
            s.operator_package = built["operator"]
        if self._done(s, job_id, "decision_ready"):
            audit("decision_ready", s.id, decision=dec["kind"], roots=built["roots"])

    def _job_operator_confirm(self, s: Session, job_id: str) -> None:
        sc, r0 = s._private["scenario"], s._private["pipeline"]
        t = time.perf_counter()
        cd = s._private["operator_cd"]
        sc["_remediation"] = {"confirmation": cd, "route": "operator"}
        d = E.diagnosis(sc)
        plan_r = E.plan(sc, d)
        pv = E.plan_payload(sc)
        dec = E.decision(d, cd, plan_r, pv)
        t = self._step(s, job_id, "operator_confirmed_plan", t)
        auto = r0.get("automatic") or {"confirmation": r0["confirmation"],
                                       "plan_recommendation": r0["plan"]["recommendation"],
                                       "decision": r0["decision"]}
        r = {**r0, "confirmation": E.confirmation_payload(cd, "operator", d), "plan": pv, "decision": dec,
             "verification": E.verify_recommended(sc), "automatic": auto,
             "operator_confirmation": s._private["operator_note"]}
        self._package(s, job_id, r, t, s._private["tn"], pv, dec)

    def _job_intervene(self, s: Session, job_id: str) -> None:
        sc, tn = s._private["scenario"], s._private["tn"]
        iv = s.decision["intervention"]
        t = time.perf_counter()
        out = E.intervention_outcome(sc, Intervention(iv["kind"], iv["target"]), tn)
        P.assert_no_truth({k: v for k, v in out.items()}, (sc["scenario_id"],), "outcome")
        self._step(s, job_id, "intervention_simulation", t)
        with s.lock:
            if s.job_id != job_id:
                return
            s.outcome = out
        if self._done(s, job_id, "verified"):
            audit("verified", s.id, verdict=out["verdict"])


STORE: Optional[SessionStore] = None


def store() -> SessionStore:
    global STORE
    if STORE is None:
        STORE = SessionStore()
    return STORE


def capabilities() -> dict:
    from ..simulation import severity_params, valid_locations
    return {
        "instance_id": INSTANCE_ID,
        "classes": [{"id": c, "family": C.CLASS_FAMILY[c], "locations": valid_locations(c),
                     "severity_params_at_0": severity_params(c, 0.0), "severity_params_at_1": severity_params(c, 1.0)}
                    for c in C.CLASSES],
        "severity": [0.0, 1.0],
        "mismatch_levels": C.MISMATCH_LEVELS,
        "pressure_noise_m": [0.0, 0.5],
        "start_time_s": [C.EVENT_START_MIN, C.EVENT_START_MAX], "start_time_step_s": C.REPORT_STEP,
        "seed_range": list(P.DEMO_SEED_RANGE), "live_seed_range": list(P.LIVE_SEED_RANGE),
        "timeline": {"duration_s": C.SIM_DURATION, "report_step_s": C.REPORT_STEP,
                     "decision_time_s": C.SIM_DURATION, "post_decision_horizon_s": 24 * 3600},
        "limits": {"idle_ttl_s": IDLE_TTL_S, "absolute_ttl_s": ABSOLUTE_TTL_S, "max_sessions": MAX_SESSIONS,
                   "max_pending_jobs": MAX_PENDING_JOBS, "job_timeout_s": JOB_TIMEOUT_S,
                   "max_body_bytes": SEC.MAX_BODY_BYTES, "max_reveal_failures": MAX_REVEAL_FAILURES},
        "contract": {"schema_version": P.SCHEMA_VERSION, "producer": P.PRODUCER},
        "hydraulic_model": P.source_block()["hydraulic_model"],
    }
