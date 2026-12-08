# P1 Delivery Report: Shared Evidence and Audit

Date: 2026-12-03. Base `f8dee3e`; working-tree changes only. **Nothing committed or pushed.**

## Deviation from the approved plan (owner review requested)
The plan recommended **Option A**: separate `/api/audit/record/{sid}/{step}` endpoints that re-read stored results. Implementing it showed that diagnosis results are not stored server-side, so Option A would have had to recompute them or trust the client.

I used **Option B** instead: `AuditMiddleware`.
- It observes the existing POST routes and records each 200 response.
- Response **bodies pass through byte-for-byte**. The only addition is a header, `x-aquascope-audit: persisted|failed`, so an audit failure is visible on the response itself.
- No route handler was edited.

If you prefer Option A, the middleware can be removed with one line in `api.py`.

## 1. Files created
| File | Lines | Purpose |
|---|---|---|
| `backend/aquascope/evidence.py` | 139 | `EvidenceRecord` (see "The record" below), with strict per-`(domain, kind)` payload models (`extra="forbid"`) and allowed origins per kind |
| `backend/aquascope/audit.py` | 88 | `append()`: JSONL, one lock, `flush` + `fsync`, returns `AuditResult(persisted, error)`. `timeline()` counts unreadable lines rather than hiding them. `operator_ref()`: sha256(per-install salt + id)[:16]. `RETENTION_POLICY = "UNRESOLVED …"` |
| `backend/aquascope/audit_router.py` | 161 | `AuditMiddleware`; `GET /api/audit/{subject}` (timeline); `POST /api/audit/evidence` (manual only: the server forces `origin="manual"`) |
| `backend/tests/test_evidence.py` | 56 | Schema, domain isolation, origin rules, tamper detection |
| `backend/tests/test_audit.py` | 131 | Append and timeline, write and fsync failures, pseudonymisation, routes, the Domain A journey recorded, audit failure visible with an unchanged response |
| `backend/tests/test_invariants.py` | 41 | Gate constants unchanged; `from_diagnosis` never unlocks; the evidence and audit modules import nothing from diagnosis, investigation, remediation, simulation, physics or models |
| `backend/tests/test_route_snapshots.py` | 88 | Hashes of 45 route payloads (4 demo presets × every route, plus the static routes); volatile timing fields removed |
| `backend/tests/snapshots/route_payloads.json` | 45 entries | **Recorded on the unmodified code before any P1 code existed.** Re-checked once on unmodified code: identical |
| `backend/tests/conftest.py` | 5 | Sends test runs to a temp audit directory, not `backend/data/audit/` |
| `docs/audit/stage0/P0_DELIVERY_REPORT.md`, `P1_DELIVERY_REPORT.md` | | Reports |

**The record.** `EvidenceRecord` has these fields:
- `evidence_id`, `domain`, `kind`, `origin`, `source`, `subject`;
- `created_at`, `observed_at`;
- `payload`, `payload_sha256`, `limitations` (at least one);
- `operator_ref`.

**Kinds and origins:**

| Domain | Kind | Allowed origin |
|---|---|---|
| drinking_water | `scenario_run` | simulated |
| drinking_water | `diagnosis` | model_generated |
| drinking_water | `investigation_recommendation` | model_generated |
| drinking_water | `gauge_reading` | simulated |
| drinking_water | `confirmation` | model_generated, or manual for operator confirmations |
| drinking_water | `remediation_plan` | model_generated |
| drinking_water | `verification` | simulated |
| sewer | `manual_finding` | manual |

## 2. Files modified
| File | Change |
|---|---|
| `backend/aquascope/api.py` | +4 lines at the end: import, `include_router`, `add_middleware`. No handler changed |
| `.gitignore` | `backend/data/audit/` (log plus salt) |
| `README.md` | The two new routes, the audit header, and "retention not yet decided" |

**Not touched** (verified with `git diff --quiet`):
- `diagnosis.py`, `investigation.py`, `simulation.py`;
- the whole `remediation/` package, including `confirmation.py` and `HYDRAULIC_UNLOCK_STATUSES`.

## 3. Commands run
| Command (cwd `backend/`) | Exit | Result |
|---|---|---|
| `AQUASCOPE_RECORD_SNAPSHOTS=1 pytest tests/test_route_snapshots.py` (before P1 code) | 0 | Recorded 45 hashes. It took 1 h 50 min wall-clock because it ran during the fresh-clone pip install |
| `pytest tests/test_route_snapshots.py` (before P1 code) | 0 | 1 passed, 29 s: the snapshots are deterministic |
| `pytest tests/test_evidence.py tests/test_audit.py tests/test_invariants.py` | 0 | 34 passed |
| `pytest -q -p no:cacheprovider` (full, first run) | 1 | 215 passed, **1 failed**: a bug in my own new test, which compared the volatile `metadata.runtime_s`. Fixed by using the snapshot test's volatile-field filter. No existing test was changed |
| `pytest -q -p no:cacheprovider` (full, after the fix) | 0 | **216 passed** (181 existing + 35 new), 167 s |
| `scripts/regression_snapshot.py --check` | see §5 | **2 PASS, 2 FAIL** (intermittent) |
| Live: `next start` + uvicorn, Burst-pipe guided journey in the browser | n/a | The leak was stopped. `GET /api/audit/abrupt_leak-5626327110` returned 7 records, the correct kinds and origins, and 0 corrupt lines |

## 4. Test results
- 216/216 backend tests pass.
- The route payload snapshot is identical after P1 (45/45 hashes), so **existing API response bodies are unchanged**.
- **Acceptance tests:**
  - A write failure (`open` raising) or an fsync failure gives `persisted=False` with the error. The manual route returns 503 `audit_write_failed`. The Domain A routes return 200 with an identical body and `x-aquascope-audit: failed`.
  - Domain isolation: a water kind under `sewer`, a sewer kind under `drinking_water`, a simulated kind filed manually, and a client-supplied `origin` all return a structured 422, and nothing is written.
  - Operator confirmation: the record has `origin=manual` and an `operator_ref`. The raw id is absent from the log, and the response hash is omitted because the response embeds the raw id.
  - Invariants: `HYDRAULIC_UNLOCK_STATUSES` and `CONFIRMATION_MIN_POSTERIOR = 0.95` are unchanged; `from_diagnosis` does not unlock.

## 5. Regression: `regression_snapshot.py --check` is intermittent
| Run | Conditions | Dataset MD5 | Evaluation hash | Detector | Selection | Overall |
|---|---|---|---|---|---|---|
| 1 | Alongside other load; its embedded test run included my then-buggy test | identical | identical (`f52031…`) | identical | **differs** | FAIL |
| 2 | Alone, after the test fix | identical | identical | identical | **differs** | FAIL |
| 3 | Script copy with diff printing only | identical | identical | identical | identical (only `p95_latency_s`, which the script ignores) | PASS |
| 4 | Original script, alone | identical | identical | identical | identical | PASS |

**Interpretation, not proven:**
- `selection_reproduced_identical` compares `selection.json` with exact float `==`.
- The evaluation hash includes the same selection block, rounded to 12 significant figures, and it matched in every run.
- So the failing difference is below 12 significant figures: float noise in recomputed `macro_f1` / `ece`.
- P1 code is not in the evaluation import graph (`test_invariants` checks the reverse direction; `evaluation.py` does not import api or audit).
- **I did not capture the differing values in the two failing runs.** Stage 0 passed once, before P1.

**Fix (owner-approved, 2026-12-04):** `backend/scripts/regression_snapshot.py` now compares `_round(sel_new) == _round(sel_old)`, the same 12-significant-figure rule its evaluation hash already used. The script's own `_round` docstring gives the cause: `RandomForest.predict_proba` with `n_jobs=-1` sums tree outputs in thread-dependent order, giving last-bit differences. One line changed; no threshold or tolerance beyond the existing rule.

| Run after fix | Overall |
|---|---|
| 5 | PASS (exit 0) |
| 6 | PASS (exit 0) |

Caveat: the unrounded check also passed 2 of 4 times, so two passes do not prove the flake is gone; they show the rounded check holds on these runs.

## 6. Performance
- The middleware adds one fsync per audited POST. That was not separately measured (no benchmark run).
- Full suite: 167 s with the new tests, against 34.6 s in Stage 0. The new tests are roughly 30–40 s: the route snapshot runs 4 full journeys, and the audit tests run simulations. Some of the difference is machine load during the run.

## 7. Known limitations
- **Retention policy: UNRESOLVED.** Records are never deleted or rotated.
- The JSONL log has one process-wide lock. It is not safe for multiple uvicorn workers.
- `timeline()` reads the whole file, which is O(n) per request.
- The audit header is not in CORS `expose_headers`, so browser JS cannot read it. The frontend does not display audit state yet (P4).
- Free-text fields (`observation`, `note`) could contain personal data typed by a user. Only `operator_id` is pseudonymised.
- `x-aquascope-audit` is set only on audited 200 responses. Failed route calls (4xx/5xx) are not recorded.
- Sewer: only `manual_finding` exists. The rest of the workspace is P3.

## 8. Remaining risks
- The regression gate was intermittent; fixed by rounding (§5), verified on 2 runs only.
- Changing the salt file makes old and new `operator_ref`s unlinkable. Deleting it should be a documented owner action.

## 9. Git diff summary
6 tracked files modified: `.gitignore`, `DEMO.md`, `README.md`, `backend/aquascope/api.py`, `frontend/src/app/page.tsx`, `submission/FORM_ANSWERS.md`. There are 9 new backend files and a new snapshot directory, plus the untracked reports. No commits.

## 10. Acceptance
| Criterion | Result |
|---|---|
| Existing backend tests pass | ✅ 181/181 within 216/216 |
| New schema and audit tests pass | ✅ 35/35 |
| Regression snapshots remain identical | ✅ route payloads 45/45. ✅ `regression_snapshot.py --check` PASS 2/2 after the approved rounding fix (§5) |
| Audit failure tests pass | ✅ |
| Domain isolation tests pass | ✅ |
| Confirmation invariants unchanged | ✅ |
