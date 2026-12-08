# Baseline Test Results: Stage 0

Run on 2026-12-03 at HEAD `f8dee3e`, on the owner's laptop (Windows 11, RTX 3050 6 GB). Python 3.12.4 (`backend/.venv`), Node v24.18.0, npm 11.16.0. Every command was run exactly as written below. **No files were modified.** Side effects: `frontend/.next/` was rebuilt (gitignored), and the journey added scenario JSON files under `backend/data/scenarios/` (gitignored). `git status` before and after showed only the untracked `docs/audit/` and `docs/vision/`.

| # | Check | Command (cwd) | Exit | Result |
|---|---|---|---|---|
| 1 | Backend tests | `.venv/Scripts/python -m pytest -q -p no:cacheprovider -W default` (`backend/`) | 0 | **181 passed**, 225 warnings, 34.6 s |
| 2 | Regression snapshot | `.venv/Scripts/python scripts/regression_snapshot.py --check` (`backend/`) | 0 | **REGRESSION CHECK: PASS**, 82 s |
| 3 | Frontend production build | `npm run build` (`frontend/`) | 0 | Compiled successfully; TypeScript OK; routes `/`, `/_not-found` static; 14.4 s |
| 4 | Frontend lint | `npx eslint .` (`frontend/`) | 0 | No findings |
| 5 | Backend startup | `.venv/Scripts/python -m uvicorn aquascope.api:app --port 8077` (`backend/`) | — | `/api/health` → `status: ok, models_loaded: true, selected_approach: random_forest` |
| 6 | Scripted journey (4 guided-demo presets) | `.venv/Scripts/python scripts/sweep_journey.py 0` (`backend/`, backend running) | 0 | 4/4 presets as expected, 81 s (table below) |
| 7 | Browser clean start + Burst-pipe journey | dev server (`npm --prefix frontend run dev`), in-app browser | — | **Passed after one reload** (see finding F1) |
| 8 | Demo recording | `ffprobe` + full decode `ffmpeg -v error -i submission/AquaScope_ZeroOne_demo.mp4 -f null -` | 0 | H.264 1920×1080 + AAC, 183.9 s, 27.9 MB, decoded with no errors |

## 1. Backend tests: detail
- The count matches the supplied audit (181).
- **Warnings** are normally hidden by `backend/pytest.ini` (`ignore::UserWarning`, `ignore::DeprecationWarning`, `ignore:Error 240:RuntimeWarning`). With `-W default` they show:
  - `RuntimeWarning: Error 240: function call contains nonexistent source` (epanet_plus). This is documented in `docs/known_limitations.md` as harmless (a water-quality source).
  - `UserWarning: No pattern for pump '9' found -- a new pattern is created` (EPyT-Flow pump events), mostly in `test_remediation_fixes.py` (142).
  - At least one ResourceWarning note was printed. The full warning list was cut off by `tail` and **not fully captured**.
- No failures, errors or skips.

## 2. Regression snapshot: what it does and does not guarantee
`backend/scripts/regression_snapshot.py --check`:
- regenerates the 2,250-scenario dataset into a temp dir and compares its MD5: **identical** (`b378dc4d…`);
- re-runs the held-out evaluation and compares a canonical hash (volatile fields removed, floats rounded to 12 significant figures): **identical** (`f52031…`);
- detector and selection reproduced identically; artifact MD5s match `backend/data/regression/baseline.json`;
- runs **only 49 tests** (it excludes `tests/test_remediation*.py`).

**It does not guarantee:**
- (a) identical **API route payloads**;
- (b) the **remediation** evaluation (`backend/data/remediation/*.json`);
- (c) frontend behaviour.

See IMPLEMENTATION_PLAN.md §P1 for the proposed supplement (a route-payload snapshot test).

## 3. Scripted journey output (verbatim)
```
DEMO abrupt_leak     : AMBIGUOUS_DIAGNOSIS -> isolate_pipe 121 matched=True leak_stopped=True err=-
DEMO pump_disturbance: CONFIDENT -> restore_pump 9 matched=True leak_stopped=None err=-
DEMO sensor_bias     : CONFIDENT -> none None matched=None leak_stopped=None err=-
DEMO normal          : CONFIDENT -> none None matched=None leak_stopped=None err=-
```
With argument `0` the script exits after the presets and **does not write** `backend/data/sweep_journey.csv`, which is tracked. Running it with `n > 0` would overwrite that tracked file. Avoid that during audits.

## 4. Browser clean start (manual, via the in-app browser)
- **F1: the first page load after a cold `next dev` start did not boot the app.** No API requests were made; the map was empty and clicks did nothing; the console showed repeated `[HMR] connected` lines. **One reload fixed it.** Afterwards the app made the expected calls (`/api/health`, `/api/network`, `/api/options`, `/api/scenarios`), all 200 OK. It was seen once and not reproduced. The likely cause is the page loading while Turbopack was still compiling. `DEMO.md` already advises a warm-up click and a reload.
- **Burst-pipe journey, with each step confirmed by the next button appearing:**
  1. Burst pipe
  2. "Find the best place to measure"
  3. "Take the reading (simulated)" → "junction 32 … Leak at pipe 31 vs Leak at pipe 121 … Reading 105.9 m … Leak at pipe 121"
  4. "Get the recommended action" → "Close off pipe 121 … about 864 m³" with "Simulation result only … NOT validated for real-world execution"
  5. "Test it" → "Burst pipe (sudden leak) (pipe 121) … diagnosis was correct … leak was stopped … All customers kept enough water pressure"
  - **No console errors.**
- Other presets were checked through the API journey (#6), not clicked in the browser.
- The guided-demo duration against the 4-minute target was not timed in this stage.

## 5. Not run
- `next start` (production server) end to end; only the build was verified.
- Fresh-clone install (`pip install -r requirements.txt`, `npm install`). The existing venv and `node_modules` were reused, so "reproducible from scratch" is **not yet verified**.
- `backend/scripts/sweep_journey.py` with `n > 0`, because it would overwrite a tracked file.
- Remediation evaluation re-run (`remediation/evaluate.py`): not part of Stage 0. It is long-running.
