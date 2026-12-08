# AquaScope: Current State Audit

Audit date: 2026-12-03. Method: direct inspection of the checkout, plus running the test suite. Old docs and earlier AI-written plans were checked against the code, not trusted.

## 1. Repository state (verified)

| Item | Value | How verified |
|---|---|---|
| Branch | `main` | `git branch -vv` |
| HEAD | `f8dee3e` "Add voiceover to the demo video" | `git log` |
| Remote | `origin` → `https://github.com/abdulrahman826/aquascope.git` | `git remote -v` |
| Sync | **local is 2 commits ahead of `origin/main`** (`da47680`, `f8dee3e` not pushed) | `git branch -vv` |
| Uncommitted | only the untracked `docs/vision/` (the previous review) and `docs/audit/` (this report set) | `git status --short` |
| Tracked files | 171 | `git ls-files \| wc -l` |
| LICENSE file | **none** | `ls` of repo root |
| Vision code | **none**: no torch, opencv or vision module in `backend/aquascope`; `docs/vision/` holds documents only | grep + `find` |

## 2. Test results (verified, run during this audit)

`backend/.venv/Scripts/python -m pytest -q` → **181 passed in 47.86 s**, exit code 0. The "181 tests" figure in earlier docs is still accurate.

| Test file | Area |
|---|---|
| `tests/test_simulation.py` | scenario generation, EPANET runs |
| `tests/test_diagnosis.py` | features, decide/abstain, evidence |
| `tests/test_investigation.py` | recommendation, simulated measurement |
| `tests/test_api.py` | REST routes, errors |
| `tests/test_remediation*.py` (6 files) | actions, ranking, confirmation gates, API, evaluation, fixes |

**No frontend tests exist.** `docs/known_limitations.md` says so too: "Frontend has no automated browser tests".

## 3. Architecture (verified from code)

### Backend: FastAPI (`backend/aquascope/api.py`, 229 lines)
- Routes:
  - `GET /api/health`, `/api/network`, `/api/options`, `/api/scenarios`
  - `POST /api/scenarios/run`, `GET /api/telemetry/{sid}`, `GET /api/scenarios/{sid}/ground_truth`
  - `POST /api/diagnosis/{sid}`
  - `POST /api/investigation/{sid}`, `POST /api/investigation/{sid}/measure`
  - `POST /api/evaluation/run`, `GET /api/evaluation/results`
  - Remediation (`remediation/router.py`, prefix `/api/remediation`): `POST /{sid}/confirm`, `/{sid}/plan`, `/{sid}/verify`
- A global `SIM_LOCK` serialises EPANET calls, and the code says so in a `ponytail:` comment.
- Scenarios are kept in an in-process dict and as JSON files in `backend/data/scenarios/`, which is gitignored.
- CORS is limited to `localhost:3000`. There is no authentication; the docs state it is local-only.

### Hydraulic simulation (`simulation.py`, `network.py`, `config.py`)
- EPyT-Flow 0.17.4 / EPANET on **Net1: 9 junctions, 12 pipes, 1 pump, 1 tank** (`config.py`).
- Fixed sensors: **4 pressure** (11, 13, 22, 31) and **2 flow** (9, 110).
- 10 classes:
  - normal;
  - abrupt and incipient leak;
  - 4 sensor faults (bias, drift, noise, stuck);
  - pump disturbance, valve disturbance, demand anomaly.
- The "valve disturbance" is a minor-loss surrogate, because Net1 has no valves. Model mismatch is set at 0, 5 or 15%.
- `SimulationError` is raised on EPANET failure, and the code never substitutes fabricated data (`simulation.py:35`).

### Diagnosis (`diagnosis.py`, `features.py`, `physics.py`, `models.py`)
- Three approaches: `physics` (signature fitting), `random_forest` and `hybrid` (a stacker).
- Temperature scaling is fitted per approach on validation. The abstention threshold is the smallest one whose validation selective risk meets a target (`models.choose_threshold`).
- `decide()` returns `CONFIDENT`, `AMBIGUOUS_DIAGNOSIS` or `INSUFFICIENT_EVIDENCE`.
- `evidence()` gives supporting and contradicting evidence per hypothesis, from measured indicators.
- **Important correction:** the **selected (deployed) approach is `random_forest`, not hybrid.** `data/artifacts/selection.json`: the hybrid failed the pre-registered rule (needed a macro-F1 gain of ≥ 0.05 under 15% mismatch, and ECE no more than 0.02 worse). The submission says "Random Forest + calibrated hybrid", which is only partly accurate: physics is used for localisation, evidence and investigation, while classification is done by the RF.

### Investigation (`investigation.py`, 211 lines)
- It expands the diagnosis into physical states (class, location and fitted magnitude), merging states that a spot reading cannot tell apart.
- For the **top two states only**, it re-simulates each, predicts the pressure at all 9 junctions, and scores each node by the separation `S = |μ1−μ2| / σ`.
- It recommends a node only if `S ≥ 2`.
- **The module says explicitly that this is "NOT full Bayesian expected information gain", and it has no measurement cost model.**
- `simulate_measurement` draws the reading from the hidden simulated state plus gauge noise, and updates the two-way posterior. A reading more than 3σ from both predictions is flagged.

### Remediation and confirmation gates (`remediation/`)
- `confirmation.py` has four statuses. `from_diagnosis` can **never** return CONFIRMED.
- `CONFIRMED_BY_INVESTIGATION` requires:
  - a consistent reading (≤ 3σ);
  - at an informative node (S ≥ 2);
  - with a two-way posterior ≥ 0.95;
  - **and** a K-way posterior ≥ 0.5 (`remediation/config.py`).
- `HYDRAULIC_UNLOCK_STATUSES = ("CONFIRMED_BY_INVESTIGATION", "OPERATOR_CONFIRMED")` (`remediation/config.py:44`).
- Actions are simulated with pressure-driven analysis and checked against these constraints: connectivity, 20 m minimum pressure, 99% delivery, tank not empty.
- Labels are fixed strings, such as `"SIMULATED INTERVENTION ON EPANET Net1 — NOT AN OPERATIONAL INSTRUCTION"`.
- There is **no code path to real equipment.**

### Evaluation infrastructure
- `evaluation.py` and `dataset.py` produce 2,250 simulated scenarios: 1,200 train, 450 validation, 600 test.
- **Leak, valve and demand scenarios are split by location, so test locations are unseen in training. Sensor, pump and normal scenarios are split by seed.**
- `remediation/evaluate.py` runs a separate 600-scenario evaluation, with stored results in `data/remediation/*.json`.

### Frontend: Next.js 16.4.6, React 19.3, Recharts 3.11, Tailwind 4.3.3 (`frontend/src`)
- Tabs (`page.tsx`): Start here (`GuidedDemo`), Overview, Network (`NetworkMap`, a 2D SVG), Telemetry, Diagnosis, Investigation, Remediation, Experiments.
- One client-side state hook. The API client is `lib/api.ts`. There are no map or 3D libraries.

### Startup (verified procedure, `DEMO.md`; the local launch configuration has the frontend only)
1. Backend: `backend\.venv\Scripts\python -m uvicorn aquascope.api:app --port 8077`
2. Frontend: `npm --prefix frontend run dev` → `localhost:3000`

## 4. Claimed numbers vs stored artifacts

| Public claim (`submission/FORM_ANSWERS.md`, `DEMO.md`) | Artifact value | Verdict |
|---|---|---|
| "macro-F1 0.92 on 600 unseen test scenarios" | RF 0.923, n = 600 (`artifacts/evaluation.json`) | **Matches.** Simulated Net1 only; per-class n = 60; no CIs (`known_limitations.md`) |
| "Where to measure next: 98.5% vs 81.7% random" | 0.985 vs 0.817 | **Matches, but the denominator is 134 of 600**: only scenarios where the truth is one of the two investigated hypotheses and a recommendation was made. That condition must be stated with the number |
| "0% harmful/ineffective, 0 constraint violations vs 33.8%" | engine 0.0 vs naive top-1 0.3375, n = 240 hydraulic-fault scenarios (`remediation/fresh_test_evaluation.json`) | **Matches.** Comes at the cost of a 35% intervention rate |
| "detects 96% of faults, 0.2 false alarms/day" (video narration) | event detection 0.961; false alarms/day 0.2; **but 21.7% of normal scenarios raise ≥ 1 alarm** | Accurate but incomplete |
| "<60 ms per diagnosis" | median 58.6 ms, p95 63.9 ms, warm process | Matches |
| Leak localisation | top-1 42.5% overall, 37.5% at 15% mismatch (`known_limitations.md`) | **Not in the pitch. A judge will find it** |

## 5. Classification of capabilities

**1. Implemented and verified (code plus tests plus stored evaluation)**
- Simulation of 10 scenario classes on Net1, with model mismatch.
- Diagnosis with calibrated probabilities, abstention and evidence lists.
- Two-hypothesis measurement recommendation and simulated measurement.
- Confirmation gates and simulation-tested remediation with a constraint check.
- REST API with structured errors.

**2. Implemented but not adequately tested**
- The entire frontend: no automated tests; only a manual browser check and the scripted `demo-video/scripts/capture.mjs` journey.
- `OPERATOR_CONFIRMED` path: covered by API tests, but there is no UI audit trail; the operator id and note are not persisted.
- `/api/evaluation/run` background thread: no test of concurrent use.

**3. Partially implemented**
- *Value of information:* it compares the top two states by pressure separation. It is not a K-hypothesis expected-information-gain method, and it has no cost model.
- *Online detection:* a detector exists, but diagnosis needs the full 72 h record (retrospective).
- *Audit trail:* responses carry reasons, but nothing is persisted. There is no evidence history.

**4. Proposed but absent**
- Vision and sewer module, evidence contract, provenance store.
- 3D twin, "Research Arena".
- Multi-network support, real SCADA ingest, authentication.

**5. Unknown or unverified**
- Behaviour on any network other than Net1.
- Calibration on real data.
- Net1's licence: EPANET is public domain per EPA, but no explicit licence was found for the Net1 file itself.
- Frontend build health: `next build` was not run in this audit.

## 6. Data files and provenance

| Path | Tracked | Provenance |
|---|---|---|
| `backend/data/networks/Net1.inp` | yes | EPANET example network (EPA) |
| `backend/data/artifacts/*` (dataset.csv, models.joblib 11 MB, evaluation.json, …) | yes | generated by `dataset.py`, `models.py`, `evaluation.py` from simulation |
| `backend/data/remediation/*` | yes | generated by `remediation/evaluate.py` |
| `backend/data/scenarios/` | no (gitignored) | runtime cache |
| `submission/`, `demo-video/` | yes | presentation assets. The Remotion licence is free for individuals, non-profits and companies of up to 3 employees (`demo-video/node_modules/remotion/LICENSE.md`) |

No real-world, private or third-party dataset is present.

## 7. Defects and issues found
1. Investigation is pairwise and has no costs, yet the narrative calls it "value of information". It should be described exactly as the code describes itself (a noise-aware separation criterion), or upgraded.
2. The "physics + ML hybrid" wording overstates what the deployed classifier is.
3. Leak localisation top-1 (42.5%) is weak and missing from the pitch.
4. The 98.5% figure is quoted without its conditional denominator.
5. There is no persistent audit or evidence log, despite the "evidence-driven" positioning.
6. There is no LICENSE file, while the repo is public.
7. Two commits are not pushed, so the public repo does not include the demo video commit.

No functional defect was found. All tests pass, and the earlier 94-run sweep (`backend/data/sweep_journey.csv`) recorded 0 errors.
