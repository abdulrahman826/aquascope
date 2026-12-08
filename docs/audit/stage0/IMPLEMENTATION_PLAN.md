# Implementation Plan (after Stage 0)

**Status: awaiting owner approval. Nothing below is implemented.** Each phase ends with the delivery report the brief requires (files, commands, tests, regression, performance, limitations, risks, diff, acceptance), and stops if a gate fails.

## Recommendation for the first phase
**Do P0 now (small), then P1.** Stage 0 found no functional defect, so P0 is mostly verification that Stage 0 could not do read-only:
1. **Fresh-clone install test.** Clone into a temporary folder, create a new venv from `requirements.lock.txt`, `npm ci`, build, run. This proves the startup instructions are reproducible. Nothing in the main checkout changes.
2. **Cold-start hydration (F1).** Try to reproduce the first-load failure 3×. If it reproduces, the fix is documentation (a warm-up reload in `DEMO.md`) or a small client retry on boot. Owner picks.
3. `next start` production smoke run, and a timed full guided demo (target < 4 min).
4. **Proposed P0 doc-only fixes, owner approval needed:** reword `submission/FORM_ANSWERS.md:13` ("hybrid"), and add the 134-scenario denominator wherever 98.5% appears.

No commits or pushes without instruction.

---

## P1: shared evidence and audit (est. 1.5–2 days)

### New files
- `backend/aquascope/evidence.py`:
  - `EvidenceRecord` (Pydantic, `extra="forbid"`) with the fields from the brief;
  - `domain: Literal["drinking_water", "sewer"]`;
  - `origin: Literal["measured", "simulated", "model_generated", "manual"]`;
  - per-`kind` payload models, registered in a dict keyed by `(domain, kind)`; an unknown pair → validation error;
  - `payload_sha256` computed over canonical JSON;
  - `limitations: list[str]`, minimum length 1.
- `backend/aquascope/audit.py`:
  - `append(record) -> AuditResult(persisted: bool, error: str | None)`;
  - JSONL under `backend/data/audit/` (new gitignore entry);
  - one `threading.Lock`;
  - writes with `flush` + `os.fsync`;
  - **never** returns `persisted=True` after an exception.
- `backend/aquascope/audit_router.py`:
  - `GET /api/audit/{subject}` (timeline);
  - `POST /api/audit/evidence` (manual entry, validated).
- Tests: `test_evidence.py`, `test_audit.py` (including a simulated disk failure), `test_invariants.py`, `test_route_snapshots.py`.

### Recording Domain A events without changing existing responses
- **Option A (recommended):** a new endpoint family wraps the existing functions. `POST /api/audit/record/{sid}/{step}` re-reads the last stored result.
- **Option B:** an ASGI middleware that copies the response body of the existing routes into an audit record. It is transparent, but needs care with streaming.
- **Not chosen:** editing route handlers in `api.py` (risk of payload drift).
- `api.py` change: one `app.include_router(audit_router)` line.

### Operator identity
- Store `operator_ref = sha256(salt + operator_id)[:16]`, with a per-install salt file (gitignored). Raw ids are not persisted.
- **Retention policy: UNRESOLVED (owner decision).** Documented, not invented.

### Regression safety (supplements `regression_snapshot.py`)
- `test_route_snapshots.py`:
  - for fixed seeds (the 4 demo presets), call each existing route through FastAPI `TestClient`;
  - strip volatile fields (`latency_ms`, `created`, `runtime_s`);
  - compare against JSON snapshots committed **before** any P1 code change;
  - **record the snapshots first, as a separate step.**
- Keep running `regression_snapshot.py --check` and the full 181.

### Acceptance
- 181 + new tests pass.
- `regression_snapshot.py --check` passes.
- Route snapshots identical.
- Audit-failure test passes.
- Domain-isolation test: a `drinking_water` kind with `domain="sewer"` → 422.
- Invariant asserts: `HYDRAULIC_UNLOCK_STATUSES` unchanged; `from_diagnosis` never confirms.
- Files **not touched:** `diagnosis.py`, `investigation.py`, `simulation.py`, `remediation/confirmation.py`, `remediation/config.py`.

---

## P2: Investigation v2, decision-value planner (est. 3–4 days including evaluation)

### Decision problem (to implement exactly as defined)
- **States.** The top-K physical states `s_1..s_K` from `investigation.physical_states(diag)`, which already merges indistinguishable states, plus one residual state `s_0` = "something else", with mass `1 − Σ p_k`. Probabilities come from the diagnosis; they are **not** renormalised away.
- **Candidate measurements.** One portable pressure reading at junction `n ∈ config.JUNCTIONS`, averaged over the existing window `W`.
- **Outcome model.** `y | s_k ~ N(μ_k(n), σ_k(n)²)`, with `μ, σ` from the existing `investigation._predict` (imported, not modified). Measurement noise is explicit (`GAUGE_NOISE_M`). For `s_0`: a wide Gaussian centred on the current reading interpolation, with σ set as a declared assumption.
- **Actions.** `act(k)` = proceed toward the remediation class for `s_k`, through the existing gate; `abstain` = escalate or no action.
- **Utility (declared assumptions, relative units).**
  - `U(act(k), s_k) = +1`;
  - `U(act(k), s_j≠k) = −L_wrong` (wrong-location or wrong-class action);
  - `U(abstain, ·) = −L_delay`.
  - `L_wrong`, `L_delay` are fixed in a config file and chosen **on validation only**, or set a priori and reported. They are never tuned on test.
- **Cost.** `c(n)` from a declared table (e.g. co-located gauge 1, unmonitored junction 2, relative units), with a multiplier for the 0.5×/1×/2× sensitivity runs.
- **Value.**
  - Prior value `V₀ = max_a Σ_k p_k U(a, s_k)`.
  - Preposterior value `V(n) = E_y[ max_a Σ_k p(s_k | y) U(a, s_k) ]`, computed by deterministic Gauss–Hermite quadrature per component (no RNG, so reproducible).
  - `EVSI(n) = V(n) − V₀`.
- **Rule.** Recommend `n* = argmax (EVSI(n) − c(n))` if `EVSI(n*) > c(n*)`. Otherwise **stop**: return the prior-optimal action if it is `act(k)` (still subject to the gate), or `abstain`.
- **Reported separately and clearly labelled:** the expected information gain (entropy reduction) for the same candidates, as a diagnostic. **It is not used as, or called, decision value.**
- **No hidden ground truth.** The planner reads only `diag` and the telemetry. `sc["hidden_state"]` is accessed only by the existing `simulate_measurement` and by the evaluation harness.

### Confirmation without changing the gate
After a v2-recommended reading, an adapter builds the `rec` and `meas` dicts in the exact shape `remediation.confirmation.from_investigation` / `confirm_measurement` already accepts:
- the top two states by posterior;
- candidate entries using the same `predicted_h1_m`, `predicted_h2_m`, `uncertainty_m`.

The existing thresholds then apply unchanged (posterior ≥ 0.95, |z| ≤ 3, separation ≥ 2, K-way ≥ 0.5). **If the adapter cannot represent a case faithfully, v2 returns "advisory only" and does not confirm.**

### Files
- **New:**
  - `backend/aquascope/investigation_v2.py`;
  - `backend/aquascope/investigation_v2_config.json` (costs, losses, K, σ₀, all declared);
  - `backend/aquascope/eval_investigation_v2.py` (A0–A5);
  - `backend/data/artifacts/investigation_v2_eval.json` (with commit hash, config, seeds, dataset MD5);
  - `backend/tests/test_investigation_v2.py`.
- **Route:** `POST /api/investigation/{sid}/v2`, registered via a new router. v1 is unchanged.

### Evaluation (pre-registered in ../AQUASCOPE_EVALUATION_PLAN.md)
- **Systems:**
  - A0 naive;
  - A1 gate-only;
  - A2 v1;
  - A3 random eligible node;
  - A4 max-predicted-spread heuristic;
  - A5 v2;
  - (A6 stretch);
  - Oracle.
- Same test scenarios for all. Validation-only tuning. Bootstrap 95% CIs (1,000 resamples) stratified by class × mismatch.
- **Every metric reports numerator, denominator and definition.**
- **Sensitivity:** mismatch 0/5/15%, gauge noise 0.05/0.1/0.2 m, costs ×0.5/1/2, K = 2/4/6.
  - Gauge-noise sensitivity requires passing noise as a parameter. `GAUGE_NOISE_M` is a module constant, so the harness passes it explicitly to v2. For v1 it is **monkeypatched inside the harness only**, which is recorded as such.
- **Compute risk:** v2 needs K hypothesis simulations per scenario, against 2 for v1. `simulation.hypothesis_run` is cached. Measure the time on 20 validation scenarios before committing to the full sweep.
- **Demo acceptance gate:** exactly as in the brief. A negative result is reported, and v1 stays primary.

---

## P3: sewer workspace (manual-only first; est. 1.5 days) / P3c classifier (conditional)
- `backend/aquascope/sewer/`: `contract.py`, `quality.py` (pillow + numpy; pillow 13.0.0 is already locked), `aggregate.py`, `router.py` (`/api/sewer/*`, mounted only if `AQUASCOPE_SEWER=1`).
- **Status values:**
  - manual flow: `ABSTAIN_QUALITY`, `AMBIGUOUS`, `DEFECT_CLASSES_PRESENT`, `NO_DEFECT_FOUND`;
  - `MODEL_UNAVAILABLE` returned for any classification request;
  - `ABSTAIN_OOD` reserved (unused until a model exists).
- **Tests:**
  - an import-graph test (no `aquascope.remediation`, `diagnosis`, `investigation` imports inside `sewer/`);
  - flag off → routes absent;
  - aggregation counts a frame run once;
  - quality abstention.
- **P3c** only after all 7 owner gates. Separate `backend/requirements-sewer.txt` and venv. Data and weights in gitignored `backend/data/sewer/`.

## P4: product experience (est. 2–3 days, after P1; overlaps P2)
- Restyle existing components.
- New `EvidenceTimeline`, `HypothesisPanel`, `MeasurementCompare` (v1 vs v2 with the cost table visible), Experiments with CIs and denominators, `SewerWorkspace`.
- No new UI libraries.
- Browser smoke test: extend `demo-video/scripts/capture.mjs` (puppeteer-core is already installed), or add a sibling `scripts/smoke.mjs` using the same launcher.

## Rollback per phase
Every phase is additive: new files plus single `include_router` lines. Rollback = revert that phase's commit(s) (after the owner authorises commits) or delete the new files. Core modules stay untouched, so v1 behaviour cannot regress through rollback.
