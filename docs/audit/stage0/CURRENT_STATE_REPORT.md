# Current State Report: Stage 0

Audit of the checkout on 2026-12-03. Read-only; test evidence is in [BASELINE_TEST_RESULTS.md](BASELINE_TEST_RESULTS.md). A longer architecture walk-through is in [../AQUASCOPE_CURRENT_STATE_AUDIT.md](../AQUASCOPE_CURRENT_STATE_AUDIT.md).

## 1. Supplied audit vs actual checkout

| Supplied statement | Actual | Evidence |
|---|---|---|
| Branch `main`, HEAD `f8dee3e` | ✅ same | `git branch -vv` |
| Two commits ahead of `origin/main` | ✅ `da47680`, `f8dee3e` unpushed | `git branch -vv` |
| No LICENSE file | ✅ none | repo root |
| FastAPI backend | ✅ `backend/aquascope/api.py` (FastAPI 0.165.0) | |
| Next.js 16, React 19 | ✅ next 16.4.6, react 19.3.0, recharts 3.11.0, tailwind 4.3.3 | `frontend/package.json` |
| EPyT-Flow / EPANET Net1 | ✅ epyt-flow 0.17.4; `backend/data/networks/Net1.inp` | |
| Net1: 9 junctions, 12 pipes, 1 pump, 1 tank | ✅ `config.JUNCTIONS` (9), `config.PIPES` (12), `PUMP_ID="9"`, tank pipe 110 | `backend/aquascope/config.py` |
| Deployed classifier is the RF | ✅ `selection.json` → `"selected": "random_forest"`; `/api/health` → `selected_approach: random_forest` | |
| Physics: localisation, evidence, measurement prediction, action simulation | ✅ `physics.diagnose`, `diagnosis.evidence`, `investigation._predict` → `simulation.hypothesis_run`, `remediation/simulate.py` | |
| Investigation is top-two separation, not EIG, no cost model | ✅ The module docstring says "NOT full Bayesian expected information gain"; `recommend` uses `states[0], states[1]` only; no cost anywhere | `investigation.py` |
| Confirmation gates intact | ✅ `HYDRAULIC_UNLOCK_STATUSES = ("CONFIRMED_BY_INVESTIGATION", "OPERATOR_CONFIRMED")`; `from_diagnosis` never confirms | `remediation/config.py:44`, `remediation/confirmation.py` |
| 181 backend tests passed | ✅ 181 passed (re-run today) | |
| No frontend automated tests | ✅ none in `frontend/`; only the scripted capture in `demo-video/scripts/capture.mjs` | |
| No vision or sewer implementation | ✅ none (grep for torch / opencv / sewer / vision in `backend/aquascope`) | |
| No 3D digital twin | ✅ none; `NetworkMap.tsx` is a 2D SVG | |
| Demo recording exists | ✅ `submission/AquaScope_ZeroOne_demo.mp4`, 183.9 s, decodes cleanly | |

**Differences found:**
- (1) Untracked `docs/vision/` and `docs/audit/` exist. They are reports from earlier review sessions; no code.
- (2) `regression_snapshot.py` covers the dataset and evaluation reproduction only, not route payloads or remediation (details in the baseline results).
- (3) `submission/FORM_ANSWERS.md:13` says "Random Forest + calibrated hybrid model", which contradicts rule 5 ("Never describe the deployed classifier as a hybrid"). `README.md` and `docs/experiments.md` correctly say the RF was selected.

## 2. Backend modules and routes (actual)

| Module | Key functions / classes | Lines |
|---|---|---|
| `api.py` | routes below; `SIM_LOCK`; structured `_err` handlers | 229 |
| `config.py` | network constants, sensors, classes | 56 |
| `simulation.py` | `ScenarioSpec`, `run_scenario`, `hydraulic_run`, `hypothesis_run`, `nominal`, `SimulationError` | 322 |
| `features.py` | `residuals`, `extract` (43 features) | 116 |
| `physics.py` | `diagnose`, `signature_library`, `predicted_location`, `fitted_params` | 168 |
| `models.py` | `APPROACHES`, `train`, `bundle`, `calibrated_probas`, `choose_threshold`, `_groups` | 143 |
| `diagnosis.py` | `diagnose_scenario`, `decide`, `evidence`, `detect` | 180 |
| `investigation.py` | `candidate_hypotheses`, `physical_states`, `_predict`, `recommend`, `simulate_measurement`; `MIN_SEPARATION=2.0`, `GAUGE_NOISE_M=0.1` | 211 |
| `evaluation.py`, `dataset.py` | held-out evaluation; location/seed-grouped splits | 281, 88 |
| `remediation/` (13 files) | `confirmation.py` (`ConfirmedDiagnosis`, `from_diagnosis`, `from_investigation`, `confirm_measurement`, `operator_confirmed`), `actions.py`, `simulate.py`, `rank.py`, `verify.py`, `evaluate.py`, `router.py` | |

**Routes:**
- `GET /api/health`, `/api/network`, `/api/options`, `/api/scenarios`, `/api/telemetry/{sid}`, `/api/scenarios/{sid}/ground_truth`, `/api/evaluation/results`
- `POST /api/scenarios/run`, `/api/diagnosis/{sid}`, `/api/investigation/{sid}`, `/api/investigation/{sid}/measure`, `/api/evaluation/run`
- `POST /api/remediation/{sid}/confirm`, `/plan`, `/verify` (`remediation/router.py`, mounted by `app.include_router` at `api.py:229`)

## 3. Frontend (actual)
- `src/app/page.tsx`: tabs Start here, Overview, Network, Telemetry, Diagnosis, Investigation, Remediation, Experiments; one `useAquaScope` state hook.
- `src/components/`: `GuidedDemo`, `Overview`, `Explorer`, `NetworkMap` (SVG), `TelemetryView`, `DiagnosisView`, `InvestigationView`, `RemediationView`, `Experiments`, `ui`.
- `src/lib/api.ts`: `API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8077"`; 30 s default timeout.

## 4. Evaluation artifacts and generators

| Artifact | Generator | Key stored values (denominators) |
|---|---|---|
| `backend/data/artifacts/evaluation.json` | `aquascope/evaluation.py` | RF macro-F1 0.923 (n = 600); investigation: recommended node resolves 132/134 (0.985) vs random 0.817 on the same 134; detection 0.961 of 540 events; 0.2 false alarms/day; 13/60 normal scenarios (21.7%) with ≥ 1 alarm |
| `backend/data/artifacts/selection.json` | `evaluation.select_architecture` | RF selected; hybrid failed the +0.05 macro-F1 and ECE checks |
| `backend/data/remediation/fresh_test_evaluation.json` | `aquascope/remediation/evaluate.py` | 240 hydraulic-fault scenarios: engine intervention rate 0.35, ineffective/harmful 0.0; naive top-1 ineffective/harmful 0.3375 |
| `backend/data/regression/baseline.json` | `scripts/regression_snapshot.py --record` | artifact MD5s + canonical evaluation hash |

## 5. Feature status (required vocabulary)

| Feature | Status |
|---|---|
| Net1 scenario simulation (10 classes, mismatch 0/5/15%) | IMPLEMENTED |
| Diagnosis (RF, calibrated, abstaining, evidence for/against) | IMPLEMENTED |
| Physics and hybrid approaches selectable via API | IMPLEMENTED (hybrid not deployed) |
| Online detector | IMPLEMENTED (diagnosis itself is retrospective, needs 72 h) |
| Investigation v1 (top-2 separation, one simulated gauge reading) | IMPLEMENTED |
| Confirmation gates and operator confirmation | IMPLEMENTED |
| Simulated remediation with constraint checks and verification | IMPLEMENTED |
| Guided demo (4 presets) | IMPLEMENTED (journey verified) |
| Experiments tab / live evaluation | IMPLEMENTED |
| Persistent audit or evidence history | NOT IMPLEMENTED |
| Operator identity persistence | NOT IMPLEMENTED (accepted in the request; not stored) |
| K-hypothesis, cost-sensitive planning (v2) | NOT IMPLEMENTED |
| Sewer workspace | NOT IMPLEMENTED |
| Sewer classifier | UNAVAILABLE (owner gates not passed) |
| Frontend automated tests | NOT IMPLEMENTED |
| Multi-network support | NOT IMPLEMENTED |
| Real equipment control / SCADA | NOT IMPLEMENTED (by design; must stay so) |

## 6. Dependencies and licences (from installed metadata)
- **Backend:** epyt-flow 0.17.4 (MIT), fastapi (MIT), pydantic (MIT), scikit-learn / numpy / pandas / scipy / joblib / networkx / uvicorn / starlette (BSD-family), matplotlib (PSF-based). Lockfile `backend/requirements.lock.txt`.
- **Frontend:** next, react, recharts, tailwindcss (all MIT).
- **demo-video:** remotion 4.0.547 (Remotion licence: free for individuals, non-profits and companies of ≤ 3 employees), puppeteer-core (Apache-2.0).
- **No copyleft dependency is present.**
- **Unresolved:** the repository licence; Net1 file licence (EPANET is public domain per EPA, but no explicit statement was found for Net1).

## 7. Documentation claims needing correction (not changed in Stage 0)
- `submission/FORM_ANSWERS.md:13`: "Random Forest + calibrated hybrid model". This needs rewording.
- `DEMO.md` and `FORM_ANSWERS.md`: "98.5% vs 81.7%" without the 134-scenario denominator.
- Demo-video narration "detects ninety-six percent of faults … zero point two false alarms a day" omits that 21.7% of normal scenarios alarm at least once.
