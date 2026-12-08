# P0 Delivery Report: Stabilisation

Date: 2026-12-03. Base: `main` at `f8dee3e` (unchanged; nothing committed or pushed).

## 1. Files created
- `docs/audit/stage0/P0_DELIVERY_REPORT.md` (this file).

## 2. Files modified
| File | Change | Why |
|---|---|---|
| `frontend/src/app/page.tsx` | The boot request retries every 2 s until the backend answers, showing "(retrying)" in the error banner. The effect cleans up on unmount | Reproducible defect (F1, below) |
| Local launch configuration (not in the repo) | Added `aquascope-backend` (uvicorn :8077) and `aquascope-frontend-prod` (`next start`) configurations | Clean-start rehearsal from one place |
| `submission/FORM_ANSWERS.md` | "Random Forest + calibrated hybrid model" → the calibrated Random Forest is deployed; a hybrid was evaluated and not selected. 98.5% now carries "132 of 134 simulated test cases…" | Rule 5; claim discipline (B1) |
| `DEMO.md` | 98.5% now carries the same 132/134 denominator | Claim discipline (B1) |

**Not changed:**
- `submission/make_pdf.py:301` still says "Random Forest + calibrated hybrid" in the submitted PDF.
- The demo video narration still states 98.5% / 96% without denominators.

Fixing either means regenerating a submitted artifact (PDF, or re-rendering the video). That is left for an owner decision.

## 3. Commands run
| Command | Exit | Result |
|---|---|---|
| `git clone <local repo> <temp folder>/fresh` | 0 | HEAD `f8dee3e` |
| `python -m venv .venv; .venv/Scripts/pip install -r requirements.txt` (fresh clone, `backend/`) | 0 | 115 min 38 s. Download-bound: about 2 min of CPU, connected to the PyPI CDN throughout |
| `npm install` (fresh clone, `frontend/`) | 0 | 396 packages, 1 min 48 s; a deprecation warning for eslint 9.39.5 |
| `.venv/Scripts/python -m pytest -q -p no:cacheprovider` (fresh clone) | 0 | **181 passed**, 103.6 s |
| `npm run build` (fresh clone) | 0 | Static `/`, `/_not-found` |
| `git status --short` (fresh clone, after the above) | 0 | Clean: the install and build changed no tracked file |
| Cold start: backend and dev frontend started together (`preview_start`) | n/a | **F1 reproduced** (below) |
| `npx eslint .` (`frontend/`, after the fix) | 0 | No findings |
| `npm run build` (`frontend/`, after the fix) | 0 | Pass |
| `next start` via `aquascope-frontend-prod` | n/a | First load booted ("backend ok", map drawn) |
| Scripted guided demo, all 4 presets, against `next start` (in-app browser) | n/a | All 4 completed with no error banner. Times below |

## 4. Test results
- **Fresh clone:** 181/181 backend tests and the production build pass. Startup instructions are reproducible on this machine. Python 3.12.4, Node 24.18.0.
- **F1, first-load failure.** Root cause, reproduced on the one natural cold start attempted (both servers started together). The Stage 0 observation was a different symptom, with no API calls at all, and is probably the dev-server compile case below:
  - The page loads before uvicorn has finished loading the models (several seconds).
  - The single boot request fails with `ERR_CONNECTION_REFUSED`.
  - Before the fix, the page never retried. "Cannot reach AquaScope backend" stayed until a manual reload.
  - The first attempt of the first cold start failed to load the page at all, because the dev server was still compiling. A second navigation loaded it.
- **Fix verified:**
  1. Stopped the backend.
  2. Loaded the page: the banner shows "… (retrying)".
  3. Started the backend.
  4. The banner cleared by itself within about 7 s. "backend ok" appeared and the map drew (29 SVG shapes). **No reload needed.**
- **Guided demo** on the production server. Machine time per preset, from clicking the preset to the last step, including 1.5 s pauses between clicks:

| Preset | Steps run | Seconds | Outcome |
|---|---|---|---|
| Burst pipe | measure → reading → action → test | 10.6 | Leak stopped (Stage 0 browser run; same preset) |
| Pump losing power | measure → action → test | 12.9 | No error |
| Broken sensor | measure → action → test | 8.1 | No error |
| Normal day | measure → action → test | 7.9 | "Nothing wrong", "No pipe or pump action needed", all customers kept pressure |

Total machine time is about 40 s, so the 4-minute target depends on narration, not the software. **A spoken rehearsal was not timed.**

## 5. Regression
No backend file was changed in P0. The P1 run below re-checks everything.

## 6. Performance
- Fresh install: 116 min (pip; network-bound on this connection) plus 2 min (npm).
- Backend cold start until it accepts requests: several seconds (model and signature-library warm-up).
- Each demo preset: 8–13 s of machine time.

## 7. Known limitations
- The fresh install was tested on the same Windows machine and Python, not on a second machine.
- The video and PDF wording were not corrected (see §2).

## 8. Remaining risks
- Live-demo latency under CPU load. Steps slowed noticeably while tests were running at the same time. Close other workloads before presenting.

## 9. Git diff summary
`git diff --stat` (P0 part): `DEMO.md`, `frontend/src/app/page.tsx`, `submission/FORM_ANSWERS.md`. Nothing committed.

## 10. Acceptance
| Criterion | Result |
|---|---|
| Existing tests pass | ✅ 181/181 (fresh clone) |
| Production build passes | ✅ |
| Existing journey works | ✅ 4/4 presets (browser, `next start`); `sweep_journey.py 0` 4/4 in Stage 0 |
| Startup instructions are reproducible | ✅ fresh clone, README steps |
| No unapproved Git changes | ✅ working-tree edits only; no commit, push or history change |
