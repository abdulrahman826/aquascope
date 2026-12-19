# Requirement acceptance matrix (fresh verification, 2026-12-19)

Statuses: PASS (reproducible evidence) · PARTIAL · FAIL · BLOCKED · NOT TESTED. Metrics are **synthetic simulation results**, never field accuracy.
Evidence paths are relative to `docs/`.

| Req | Acceptance criterion | Status | Evidence | Remaining issue |
|---|---|---|---|---|
| R1 | EPANET city network ≥ 50 nodes | **PASS** | 79 nodes (74 junctions, 2 reservoirs, 3 tanks), 106 pipes, 2 pumps, parsed from `AquaCity.inp` and API (`final_evaluation_audit/END_TO_END_TEST_RESULTS.md`, `audit_core.json`) | – |
| R1 | Telemetry with leak, sensor fault, pump problem, demand change | **PASS** | each family changes the intended element only (T02-T08; `audit_layers.json`) | `pump_degraded` 0.6 behaves like an outage (F-11) |
| R1 | Pressure/flow on dashboard, 10 s refresh | **PASS** | browser intervals 9.9/10.0/10.0 s, distinct frames; header "SIMULATED data" | stream replays a precomputed record (labelled) |
| R1 | Sensor placements visible on map | **PASS** | 24 sensors drawn; DOM = API; `final_evaluation/img/merge_network.png` | – |
| R2 | Diagnose leak, sensor, pump, demand | **PASS** | 219/220 family-correct (independent 240-scenario sample), 660/660 given a fault (benchmark) | ACT-NOW sensor-id errors (F-06), one wrong-family ACT-NOW (F-07) |
| R2 | ≥ 50 scenarios | **PASS** | 720 held-out test scenarios; 3,420 total; splits disjoint by scenario, seed, pipe, sensor, junction | single synthetic network |
| R2 | Fault-type accuracy ≥ 85 % | **PASS (synthetic)** | 660/660 faults; 718/720 incl. normal; 12-subtype 91.7 %; sample 219/220 | conditional on a fault being present |
| R2 | Leak localisation within two nodes ≥ 70 % | **PASS (synthetic)** | 109/120 = 90.8 %, recomputed independently through the live path (35/72/109 of 120 top-1/3/within-2) | exact pipe only 29 %; 87 % in a mixed-severity sweep |
| R2 | Confidence % on every diagnosis | **PASS** | present in 47/47 audited diagnoses and every API response | pipe-level probability uncalibrated (F-05) |
| R2 | Evidence listed on every diagnosis | **PASS** | `evidence` non-empty in 47/47 audited diagnoses | not exhaustively checked for all 3,420 scenarios |
| R3 | Alert for each diagnosis within 1 minute | **PASS (see note)** | alert committed 0.5 ms median / 7.3 ms max after the diagnosis (`PERFORMANCE_REPORT.md`); `test_alert_is_traceable_and_timed_under_one_minute` | by design a **normal** diagnosis with enough data raises no alert; repeated diagnoses update one alert |
| R3 | Work orders created from alerts | **PASS** | `test_http_workflow_*`, Chrome e2e (`e2e_workflow_result.json`, 18/18) | – |
| R3 | Work orders assigned to crews (history) | **PASS** | assignment_history, reassign test, e2e | crews are plain names; no skills/shifts |
| R3 | Fault history per pipe and node | **PASS** | `service.history`, `test_history_per_element…`, dedup test (4 diagnoses → 1 incident) | element ids are strings: node coverage tested via the generic id path, not junction-specific UI |
| R3 | Monthly report (faults, categories, elements, alerts, WOs, mean/median repair time, outstanding, period, timestamp) | **PASS** | `test_monthly_report_*`, boundary + time-zone + empty-month + incomplete-repair tests | repair time = start → repair complete; resolution time reported separately |
| R3 | Demonstrate creating and closing a work order | **PASS** | `img/r3_workorders_closed.png`, e2e log | – |
| R4 | Operator / Engineer / Admin roles | **PASS** | `SECURITY_AUDIT.md` matrix; 20-row parametrised test | no tenancy |
| R4 | HTTP 403 for lacking permission | **PASS** | matrix test; audit rows with `denied` | – |
| R4 | Input validation | **PASS** | `extra=forbid`, length/enum limits, 422 tests | legacy Net1 routes only partially re-tested |
| R4 | Rate limiting, HTTP 429 | **PASS** | login and API limiter tests | per-process memory |
| R4 | Password hashing; secrets in environment | **PASS** | Argon2id test; no default accounts; secret from env or generated | secret file fallback is on disk (git-ignored) |
| R4 | No sensitive data in responses/logs; persistent audit; admin-only viewing | **PASS** | tests + live log grep (0 matches) | audit table append-only at SQL level only |
| R5 | Telugu/Hindi, voice, 360 px, onboarding, accessibility | **BLOCKED** | not in this tree; friend's branch not merged | verify after merge (interfaces below) |
| NFR | Diagnosis < 10 s | **PASS** | end-to-end median 359 ms, p95 420 ms, max 422 ms (`PERFORMANCE_REPORT.md`) | single user, warmed process |
| NFR | ≥ 60 % coverage of Phase-2 code; one-command tests | **PASS** | `scripts/run_tests.*`; ops modules 91-99 % each (`TEST_AND_COVERAGE_REPORT.md`) | frontend not counted |
| NFR | Unit, API, auth, persistence, fault-injection, diagnosis, regression, e2e tests | **PASS** | 498+ backend tests; Chrome e2e workflow | e2e script is run separately from pytest |
| NFR | One-command clean-machine setup (Docker Compose / script) | **PARTIAL** | compose + Dockerfiles written; a fresh venv install was tested (`TEST_AND_COVERAGE_REPORT.md`) | **Docker was not run** (no daemon) |

## R5 integration interfaces the friend's branch must respect
* Auth: all API calls go through `lib/api.ts` / `lib/city.ts` (they attach the bearer token and handle 401). New fetches must reuse them. The login page is `/login`; the session context is `lib/useSession.tsx`.
* Layout: `(dash)/layout.tsx` owns navigation, the "SIMULATED data" chip and the user menu; add translated labels there rather than duplicating the shell. Alerts/work-order/report/admin pages are `components/ops/Ops.tsx` and contain hard-coded English that R5 must externalise.
* Backend strings: operator-facing sentences come from Core (`recommendation.reason`, `evidence`, alert `summary`); translating them needs either keys from Core (not present) or client-side templates.
* The alert API (`/api/ops/alerts`, fields `severity`, `status`, `family`) is the source for alert icons/colours/voice cues.
* After merge: re-run `npm run lint`, `next build`, the 7-route sweep (`merge_check.cjs`) and `e2e_workflow.cjs`.
