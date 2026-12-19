# Bug and remediation register (baseline + current status)

> Sections 0-3 are the Phase-A baseline as found. Section 5 (bottom) records what was fixed, with evidence, and what is still open.

Baseline taken 2026-12-19 · Core branch `feature/unified-dashboard` @ `0c725b2` (pushed, tracks origin) · working tree clean apart from untracked `docs/`.
Evidence for R1/R2 comes from the independent audit in `docs/final_evaluation_audit/` (all numbers were executed, not assumed; they were re-checked against code
for this baseline where noted). Nothing has been modified in this phase. All statuses below are **baseline, before any remediation**.

## 0. Repository state and a conflict that needs a decision

| Item | Fact (command evidence) |
|---|---|
| Current branch | `feature/unified-dashboard` = `origin/feature/unified-dashboard` (0 ahead / 0 behind). Local `main` is **4 behind** `origin/main` |
| Authors | 31 commits Mohammed Siddique Zain (friend), 18 abdulrahman826 |
| "Pulled UI changes" | The friend's four UI commits (`198a989` dashboard shell, `6268f4c` visual redesign, `20499d9` City integration, `ed2ff16` merge of `dashboard-redesign`) are on **`origin/main` only**. They are **not** in the working branch (`git log main..origin/main`) |
| Nature of those commits | 19 frontend files, +2364/−340: rewrites `app/page.tsx` (446 lines), adds `BenchmarkView`, `SettingsView`, `city/CityView.tsx` (a second City dashboard), new `PRODUCT.md`, light theme `globals.css`, rewrites `NetworkMap`, `Overview`, `Explorer`, `city/CityMap` |
| Merge check (`git merge-tree`, nothing merged) | **Text conflicts in 8 files**: `app/net1/page.tsx`, `Experiments`, `Explorer`, `GuidedDemo`, `InvestigationView`, `NetworkMap`, `Overview`, `TelemetryView`, `city/CityMap`. The two UIs have different structures: mine = `(dash)` route group (Overview/Network/Telemetry/Scenario/Diagnosis/Benchmark + shared `CityContext`), the friend's = single `app/page.tsx` shell + `CityView` |
| Backend on origin/main | adds only the City backend as originally committed; lacks my Net1 psi/damage work |

**Decision required (blocks any frontend work):** how to combine the two dashboards. Options are listed in the final message. No merge, rebase or checkout was performed.

## 1. Architecture baseline

* Core backend: FastAPI (`backend/aquascope/api.py`) mounting Net1 routers (`/api/…`, remediation, investigation v2, sewer, live) and the City router (`/api/city/…`, `backend/aquascope/city/api.py`, 15 routes).
  Python 3.12.4 venv, EPyT-Flow 0.17.4. `requirements.txt` has no pinned security/DB libraries; `pip list` shows **no** bcrypt/argon2/jwt/sqlalchemy/pytest-cov in the venv.
* Persistence today: scenario spec JSON files (`backend/data/scenarios`, ignored), an append-only JSONL **evidence** log for Net1 (`audit.py`, `AuditMiddleware` for 8 Net1 POST routes), no database. City live sessions are in-memory (single active session).
* Auth today: none. The only gate is the header `X-AquaScope-Reveal-Key` for ground-truth reveal (`SEC.reveal_key_matches`). CORS allow-list is loopback origins 3000/5173/4173 (`api.py:30`); `authorization` is allowed in CORS headers but nothing reads it.
* Frontend: Next 16 App Router. `(dash)` group + `/net1`. No i18n, no login, no alerts/work-order screens.
* Setup/CI: no Dockerfile, compose, Makefile or CI workflow; tests run with `cd backend; .venv\Scripts\python -m pytest tests -q` (**418 pass**, 77.7 s, executed).
* Existing working features to protect: City network + 4 fault families + diagnosis + dashboard; Net1 workspace incl. psi/B1 fix and pipe damage record (on `fix/net1-b1-units`, merged into this branch's history); 3D bridge contracts; 418 backend tests and 133 3D tests.

## 2. Requirement baseline

| Req | Acceptance criterion | Baseline status | Evidence / gap |
|---|---|---|---|
| R1 | ≥50-node EPANET network | **PASS** | 79 nodes (74 junctions, 2 reservoirs, 3 tanks), 106 pipes, 2 pumps parsed from `AquaCity.inp` (audit) |
| R1 | telemetry with leak, sensor fault, pump problem, demand change | **PASS** | each family verified to change the intended element (audit §T02-T08) |
| R1 | pressure/flow on dashboard, 10 s refresh | **PASS (with caveat)** | browser intervals 9.9/10.0/10.0 s; values replay a precomputed 72 h record at +1 simulated h per refresh (labelled "simulated"); no per-reading source state (see F-12) |
| R1 | sensor placement visible on map | **PASS** | 24 sensors drawn and listed; DOM matches API |
| R2 | diagnose the four families | **PASS** | 219/220 family-correct in an independent 240-scenario re-run |
| R2 | ≥50 scenarios | **PASS** | 720 held-out test scenarios (3 420 total) |
| R2 | fault-type accuracy ≥85 % | **PASS (conditional)** | 660/660 given a fault; 718/720 with normal; 12-subtype 91.7 %. Synthetic only |
| R2 | leak localisation within two nodes ≥70 % | **PASS** | 109/120 = 90.8 % (independently recomputed); top-1 only 35/120 = 29 % |
| R2 | confidence % on every diagnosis | **PASS** | present in every diagnosis; calibrated for family, not for pipe (F-05) |
| R2 | evidence listed on every diagnosis | **PASS** | `evidence` in diagnosis response (audit `ev0`); not re-tested for every class (to do in Phase B) |
| R3 | alert within 1 min per diagnosis | **FAIL** | nothing persisted; only an ephemeral detector flag in the live frame (`detect.alert`) |
| R3 | work orders from alerts | **FAIL** | not implemented |
| R3 | assign to crews | **FAIL** | not implemented |
| R3 | fault history per pipe and node | **FAIL** | not implemented |
| R3 | monthly report | **FAIL** | not implemented |
| R3 | create + close a work order demo | **FAIL** | not implemented |
| R4 | Operator / Engineer / Admin roles | **FAIL** | no users, no roles |
| R4 | 403 for unauthorised actions | **FAIL** | no authorisation; reveal gate returns 403 by header key only |
| R4 | input validation | **PARTIAL** | Pydantic `extra=forbid` on City scenarios (422); Net1 routes not re-audited |
| R4 | rate limit + 429 | **FAIL** | none |
| R4 | password hashing, secrets in env | **FAIL / N/A** | no passwords; reveal key is a file under `backend/data/live/` |
| R4 | audit log, admin-only | **FAIL** | an evidence JSONL exists for Net1 but is not user-attributed and has no viewer role gate |
| R5 | all criteria | **BLOCKED** | owned by the friend's branch, not merged; no i18n in this tree |
| NFR | diagnosis < 10 s | **PARTIAL** | benchmark: p50 272 ms, p95 327 ms (diagnosis only; simulation excluded, not re-measured end to end) |
| NFR | ≥60 % coverage of new Phase-2 code, one command | **NOT TESTED** | `pytest-cov` not installed; no coverage run exists; no wrapper script |
| NFR | unit/API/auth/persistence/fault-injection/e2e tests | **PARTIAL** | unit, API, fault and diagnosis tests exist (418). No auth, persistence or R3 tests; no committed e2e test |
| NFR | clean-machine one-command setup | **FAIL** | no Docker/compose/script; README-based manual setup; depends on prebuilt `data/city` artifacts (checked into git: `models.joblib` etc.) |

## 3. Finding register (open)

IDs: F-nn. Severity per the brief (Critical/High/Medium/Low). "Req" = requirement affected.

| ID | Req | Location | Observed problem | Sev | Reproduce | Root cause | Proposed fix | Proof test | Status |
|---|---|---|---|---|---|---|---|---|---|
| F-01 | all UI | `origin/main` vs `feature/unified-dashboard` | Friend's dashboard (4 commits) is not in the working branch; 8-9 files conflict; two competing dashboards | Critical (blocker) | `git merge-tree --write-tree feature/unified-dashboard origin/main` | parallel UI development | **User decision** (below) | build + route tests after merge | OPEN |
| F-02 | R3 | `backend/aquascope/city/*` (absent) | No persistent alerts, work orders, crews, history or monthly report | Critical | `grep -ri "work.order" backend/aquascope` finds nothing | not built | new `ops` module on SQLite (stdlib) + routes + UI pages | `tests/test_ops_*.py` incl. lifecycle, dedupe, report boundaries, 1-minute timing | OPEN |
| F-03 | R4 | whole API | No authentication, roles, 403 policy, 429 limiter, password hashing or user-attributed audit log; every City endpoint is open on the host | Critical | `curl -X POST /api/city/scenarios` with no credentials → 200 | not built | auth module (users in SQLite, Argon2id or bcrypt, signed expiring tokens), permission matrix, dependency guards, limiter, audit table | `tests/test_security_*.py` role × action matrix | OPEN |
| F-04 | R2/H1 | `frontend/src/lib/CityContext.tsx`, `CityMap.tsx`, `InjectedToggle.tsx`, `TruthCheck.tsx` | Injected (hidden-truth) fault is drawn in red on the operator dashboard by default | High | open `/network` after starting a leak | explicit user request on 2026-12-19; default `showInjected = true` | gate by role (Engineer/Admin "facilitator" view only) once roles exist; default off for Operator | UI/API test: Operator view carries no truth | OPEN (needs your confirmation, see ask) |
| F-05 | R2 | `diagnosis.py` | Pipe-level probability is uncalibrated (7-50 % top-1) while the page shows one confidence | Medium | live P004/P017 case | physics posterior is not calibrated | already shows top-pipe probability; add calibration measurement to benchmark and label it | metric test | OPEN |
| F-06 | R2/H2 | `diagnosis.py:168 location_is_ambiguous`, `:215-220` | ACT-NOW with wrong sensor id (14/71 in sample) | High | seeds 500/501 | ambiguity gate only for `kind == "pipe"` | extend gate to sensor/zone/pump/junction candidates (margin test); re-validate on validation split; do not change thresholds on test | regression + re-benchmark | OPEN |
| F-07 | R2/H3 | `diagnosis.py` fusion/policy | Severity-1.0 leak P043 (seed 9005) called zone-B demand with ACT-NOW at h60/h66 | High | `scripts/audit_misses.py` | fusion trusts a confident but wrong-family combination; benchmark lacks severity-extreme/early-end coverage | add severity-extreme and early-`end` scenarios to a **new** evaluation set; consider requiring physics agreement for ACT-NOW; report honest metrics | new scenario tests | OPEN |
| F-08 | R2 | `diagnosis.py` policy | Normal operation always ends ABSTAIN, never NO_ACTION | Medium | 25/25 normal runs | physics+GNN say "sensor", RF says "normal" | investigate; preserve ABSTAIN behaviour (you asked to keep policy) unless evidence supports change | test of normal-case action | OPEN (decision) |
| F-09 | **FIXED** | `docs/city/DIAGNOSIS_METHODOLOGY.md` (location is physics-only, GNN is a second opinion), `LIMITATIONS.md` (Net1 B1/psi fixed), `DASHBOARD_AND_REPRODUCTION.md` (routes) corrected |
| F-10 | R2 | `evaluate.py` | "100 %" headline is conditional on a fault; exact-pipe accuracy 29 % shown beside it | Medium | `evaluation_test.json` | labelling | state denominators and synthetic label in UI and docs | UI/doc check | OPEN |
| F-11 | R1 | `sim.severity_params` | `pump_degraded` severity 0.6 gives 0 L/s from the pump (same as outage) | Medium | `audit_layers.py` | speed ratio too low | decide with you whether to change the generator (would invalidate the trained models) or document | n/a | OPEN (decision) |
| F-12 | NFR/§9 | live frame schema, UI | No per-reading data-source state (SIMULATED / LIVE_DEVICE / IMPORTED / STALE / UNAVAILABLE); staleness shown only as a banner | High | `schemas.LiveFrame` | not modelled | add `source` and `staleness` fields additively (contract city-1.0.0 → document as additive 1.1.0), ingestion boundary + validator with units/timestamps | schema + stale tests | OPEN |
| F-13 | NFR | repo | No Docker/compose/start script, no CI, pytest-cov missing | High | `ls` | not built | `docker-compose.yml`, `scripts/run_tests` one-liner, env docs; clean-machine test | clean build run | OPEN |
| F-14 | NFR | `diagnosis.fusion_config` | Silent fallback to threshold 0.9 if `fusion.json` is missing | Low | delete (copy) the file | defensive default | fail loudly / report degraded in `/health` | unit test | OPEN |
| F-15 | R1 | `sim.py:77` | `spec.start_time or …` treats 0 as unset | Low | start_time=0 | truthiness | `is None` check | unit test | OPEN |
| F-16 | R1/R2 | `api._operator_view` | seed exposed; with "Random" location it determines the injected location | Low | create scenario | reproducibility feature | keep, document; hide for Operator role | role test | OPEN |
| F-17 | NFR | City live sessions | In-memory single session, lost on restart; no DB | Medium | restart Core | design | persist alert/work-order state (F-02); sessions remain ephemeral and are documented | restart test | OPEN |
| F-18 | R3 | Net1 `audit.py` | Existing JSONL evidence log has no retention policy and is not user-attributed | Medium | file header "UNRESOLVED" | owner decision | keep for Net1; new audit table for R4 | n/a | OPEN |
| F-19 | R5 | frontend | No i18n, onboarding, voice | n/a | | friend's branch | do not implement; document interfaces (Phase F) | after merge | BLOCKED |

## 4. Plan and test commands (baseline)
```
cd C:\Users\rehan\aquascope\backend
.venv\Scripts\python -m pytest tests -q            # 418 passed (executed)
cd C:\Users\rehan\aquascope-3d; npx vitest run     # 133 passed (executed)
```
Phases B-G proceed only after the F-01 decision.

## 5. Status after remediation (2026-12-19)
| ID | Status | What was done / evidence |
|---|---|---|
| F-01 | **FIXED (merged locally, not pushed)** | Merge commit `a6dbeb7` of `origin/main` into `feature/unified-dashboard`. `(dash)` owns `/`; the friend's shell is at `/net1`; their theme/ui/BenchmarkView/SettingsView/CityMap/NetworkMap kept. Re-applied psi labels, 2D pipe selection, suspect/injected layers. `npm run lint` 0 errors, `next build` OK, all 7 routes render without console errors (`merge_check.cjs`, `img/merge_*.png`). Two lint errors in the friend's files fixed with scoped disables. `CityView.tsx` and `Explorer.tsx` (City flavour) are kept but no longer routed (one City dashboard). **Needs visual review by the owner**; not pushed |
| F-02 R3 | **FIXED, verified** | `aquascope/ops/{db,service,router}.py`; 31 workflow tests; Chrome end-to-end (`e2e_workflow.cjs`, 18/18 checks); alert persisted in 0.5 ms median (`perf.json`) |
| F-03 R4 | **FIXED, verified (with limits)** | `aquascope/ops/security.py`; 38 security tests; see `SECURITY_AUDIT.md` §4 for residual risks |
| F-04 / H1 | **FIXED (decision taken: blinded by default)** | The red injected-fault marker, legend entry and Truth check are now OFF by default and the toggle is visible only to roles with `scenario:create` (engineer/admin); operators can never enable it (`CityContext.tsx`, `InjectedToggle.tsx`). tsc/lint/build pass; e2e 18/18 re-run after the change |
| F-05 | OPEN | pipe-level probability uncalibrated; labelled, not recalibrated (would change model outputs) |
| F-06 / H2 | **OPEN — root cause documented in `H2_H3_ROOT_CAUSE.md`, deliberately not changed** | I did not alter ACT-NOW behaviour (you asked to preserve it): extending the ambiguity gate to sensor/zone/pump changes ACT-NOW decisions; must be re-validated on the validation split and the benchmark re-run |
| F-07 / H3 | OPEN (root cause documented in `H2_H3_ROOT_CAUSE.md`) | needs a new evaluation set with severity extremes and early diagnosis times; no tuning on test |
| F-08 | OPEN | ABSTAIN for normal retained (you asked to preserve decision behaviour) |
| F-09 | **FIXED** | `docs/city/DIAGNOSIS_METHODOLOGY.md` (location is physics-only, GNN is a second opinion), `LIMITATIONS.md` (Net1 B1/psi fixed), `DASHBOARD_AND_REPRODUCTION.md` (routes) corrected |
| F-10 | OPEN (partly mitigated) | benchmark page already labels "synthetic benchmark"; denominators documented in `KNOWN_LIMITATIONS.md` |
| F-11 | OPEN | generator change would invalidate trained models |
| F-12 | **PARTIAL** | `data_source: "SIMULATED"` on live frames and `/health`; header chip "SIMULATED data"; ingestion boundary `ops/ingest.py` with validation, unit conversion, duplicates, STALE/UNAVAILABLE states (16 tests). **No live connector exists and ingested data is not fed to the diagnosis** |
| F-13 | **PARTIAL** | Dockerfiles, `docker-compose.yml`, `deploy.env.example`, `scripts/run_tests.{ps1,sh}`, `scripts/check_coverage.py`, pins for argon2/PyJWT/torch/pytest-cov. A fresh venv installed from `requirements.txt` (see `TEST_AND_COVERAGE_REPORT.md`). **Docker itself was NOT run: the Docker daemon is not running on this machine** |
| F-14 | **FIXED** | `fusion_config()` logs an ERROR and `/api/city/health` reports `fusion_config: DEFAULTS (fusion.json missing)` (`test_health_labels_data_source…`) |
| F-15 | **CLOSED — not a defect** | `start_time` is validated `>= EVENT_START_MIN` (30 h), so the value 0 can never reach `resolve()`; the `or` is harmless |
| F-16 | OPEN | seed still returned to all roles |
| F-17 | PARTIAL | alerts/work orders/users/audit persist in SQLite and survive restarts (`test_state_survives_restart`); live sessions remain in memory by design |
| F-18 | OPEN | Net1 evidence log unchanged |
| F-19 R5 | BLOCKED | friend's branch not merged |
| F-20 (new) | **FIXED (corrected)** | `requirements.txt` lacked `torch` (the neural model silently becomes "not_available" on a clean machine), `argon2-cffi`, `PyJWT`, `pytest-cov`; added; and the real clean-install breaker `scikit-learn` is now pinned to 1.9.1 (unpinned: 1.10.0 cannot load the trained models) |
| F-21 (new) | OPEN | Auth ON breaks the unmodified AquaScope 3D app (no login); use `AQUASCOPE_AUTH=off` for it or add a token to its API client |
| F-22 (new) | OPEN | UI uses `window.prompt()` for notes (repair notes, verification, resolution): functional and keyboard-accessible but not polished; replace with inline forms |
