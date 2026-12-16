# AquaScope: final test report (2026-12-15)

## Environment

| Item     | Value                                                                                                   |
| -------- | ------------------------------------------------------------------------------------------------------- |
| Machine  | Windows 11 Pro 10.0.26300, AMD Ryzen 7 8745HS, **AMD Radeon 780M (integrated)**, 15.3 GB RAM          |
| Main     | branch `main` at `4f87b6e` + **uncommitted** working tree; Python 3.12 venv (EPyT-Flow 0.17.4, epanet-plus 0.3.2) |
| 3D       | branch `main` at `7e712ee` + **uncommitted** working tree; Node 24.21, Vite 8, Playwright 1.66 with installed Chrome |
| Target   | i5, RTX 3050 6 GB and an Intel fallback were **not available**. All GPU figures below are from the Radeon 780M |

## Addendum 2026-12-16: open items 1, 2 and 4

Same machine. Main `612929a` (branch `open-items-2026-12-16`), 3D `423d50e`.

| Suite                                                       | Result                                                        |
| ----------------------------------------------------------- | ------------------------------------------------------------- |
| Main `pytest -q`                                            | **329 passed** (3 new tests; route snapshots re-recorded, see `tests/test_route_snapshots.py`) |
| Main regression gate `scripts\regression_snapshot.py --check` | **PASS** (evaluation hash `f5203187…` reproduced)            |
| Main REST journey sweep `scripts\sweep_journey.py 3`        | **94 journeys, 0 errors, 0 hydraulic actions on a wrong diagnosis** (1806 s) |
| Confirmation fix, held-out `fresh_test_2` (240 hydraulic faults) | ineffective or harmful 2.1% → **0.4%**; acts 32.5% → 27.5% (`docs/audit/PIPE_112_CONFIRMATION_FIX.md`) |
| Re-export: examples, library (98), Incident C               | all `commit_dirty: false` at `612929a`; no decision changed  |
| 3D `tsc`, `eslint`, `prettier --check`                      | pass, pass, pass                                              |
| 3D `npx vitest run`                                         | **122 passed**, 1 skipped (environmental, note (a))           |
| 3D `npm run build`                                          | pass; `check-dist OK: 1492 build files vs 7 reveal files`     |
| 3D `npx playwright test`                                    | **49 passed**                                                 |
| Joint `npm run test:joint`                                  | **6 passed**                                                  |

After merging `origin/main` (`f1695c9`) and removing its neighbour-separation gate: Main `pytest -q` **336 passed** (329 +
the 7 kept harmful-case tests); regression gate **PASS**. The application code (`backend/aquascope`) is byte-identical to
`612929a`, so the packages, library and sweep above stay valid.

**Second separating reading** (Main `b7582df`, 3D branch `second-reading-2026-12-16`):

| Suite                                                       | Result                                                        |
| ----------------------------------------------------------- | ------------------------------------------------------------- |
| Main `pytest -q`                                            | **339 passed** (3 new tests; route snapshots re-recorded: only an added evidence line) |
| Main regression gate                                        | **PASS**                                                      |
| Held-out `fresh_test_3` (240 hydraulic faults), run once    | ineffective or harmful 0.4% → **0.0%**; acts 28.3% → 37.9%; wrong confirmations 1/243 → 0/268 |
| Re-export: examples, library (98), Incident C               | `commit_dirty: false` at `b7582df`; 5 of 103 investigate → act now, all on the true location |
| 3D `tsc`, `eslint`, `prettier --check`                      | pass, pass, pass                                              |
| 3D `npx vitest run`                                         | **122 passed**, 1 skipped (environmental, note (a))           |
| 3D `npm run build`                                          | pass; `check-dist OK: 1492 build files vs 7 reveal files`     |
| 3D `npx playwright test`                                    | **49 passed**                                                 |
| Joint `npm run test:joint`                                  | **6 passed**                                                  |
| Main REST journey sweep `scripts\sweep_journey.py 3`        | **94 journeys, 0 errors, 0 hydraulic actions on a wrong diagnosis** (1807 s) |

Not run: performance on the RTX 3050 target (no such hardware here).

## Results: final run from a clean start (all servers stopped, everything rebuilt)

| Suite                                                    | Command                                                            | Result                            |
| -------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------- |
| Main unit, integration, hydraulic, contract, live API and security | `cd backend && .venv\Scripts\python -m pytest -q`        | **326 passed**, 0 failed (51 s)   |
| Main regression gate (frozen benchmark, legacy model)    | `.venv\Scripts\python scripts\regression_snapshot.py --check`      | **PASS**: artefacts unchanged, evaluation hash `f5203187…` reproduced, dataset equivalent (max rel. diff 1.4e-12) |
| Main REST journey sweep (10 classes × 3 mismatch × 3 seeds + 4 demo presets) | `scripts\sweep_journey.py 3` (Main running)    | **94 journeys, 0 errors**         |
| Main Next.js UI                                          | `npx eslint src`, `npx next build`                                 | pass, pass                        |
| 3D typecheck, lint, format                               | `npx tsc --noEmit`, `npx eslint .`, `npx prettier --check .`        | pass, pass, pass                  |
| 3D unit (incl. Main examples via 3D importer, library, canonical corpus) | `npx vitest run`                                    | **122 passed**, 1 skipped (a)     |
| 3D build + dist truth guard                              | `npm run build`                                                    | pass; `check-dist OK: 1492 files vs 7 reveal files` |
| 3D browser (real Chrome, production build)               | `PW_REUSE=1 npx playwright test`                                   | **49 passed**, 0 skipped (b)      |
| **Joint (REAL Main + REAL 3D)**                          | `npm run test:joint`                                               | **6 passed**                      |
| Joint leak journey, repeated on random live seeds        | `--grep "leak journey"`, 3 runs                                    | 3/3 passed                        |

Notes:

- **(a)** "positive control: the scan finds the retired incident" needs `retired/primary-leak/reveal/`, which is not on
  this machine.
- **(b)** The 8 reveal-file tests that were skipped at the baseline now run, because Incident C's reveal exists locally.

The baseline for comparison (`docs/integration/BASELINE_REPORT_2026-12-15.md`) was: Main 256 passed / 1 failed (a stale
snapshot); 3D unit 108 passed / 13 skipped; browser 43 passed / 8 skipped; no joint tests existed.

### What the joint tests prove (`Aquascope-3D/tests/joint/journey.spec.ts`)

- **Leak journey.** The UI's decision, diagnosis status, gate status, outcome verdict and summary all equal what Main
  returns for the same session, read directly from Main. Before the reveal there is no leak drawn and the water shows
  the normal model. A wrong facilitator key is refused. After the reveal, the leak appears exactly at Main's onset. Replay
  works, and reset deletes the session on Main (404).
- **Fault-free baseline.** Main's decision is shown unchanged; abstaining gives the outcome `no_action`.
- **Recovery.** A reload resumes the session from Main. Stopping Main gives "unavailable" with nothing invented.
  Restarting Main (new instance) is reported as "restarted/expired".
- **Main absent at start.** Only the recorded run is offered.
- **Invalid requests.** Each gets 422 or 415 from Main, and no session is created.
- **Repeated runs and resets.** 5 runs with no console errors; Main ends with 0 sessions and 0 jobs; bounded heap.

### Main tests added

- `test_hydraulic_model.py` (15): no pre-onset deviation (≤1e-3 m) at mismatch 0 and 0.15 on 3 pipes; leak outflow 0
  before onset; L/2 halves; non-leak scenarios identical across models; the legacy defect still reproducible; stale cache
  gets 409.
- `test_contract.py` (25): canonical encoding; truth separation; tampering detected; byte-identical re-export; R1 mapping
  table; the gate cannot be bypassed; examples verify.
- `test_contract_canonical.py` (3): Main's encoder against 3D's 45k-number corpus.
- `test_live_api.py` (21): validation, body limit, content type, Host and loopback guards, privileged key, ownership,
  state errors, decision lock, reveal key, lockout after 5 failures, operator confirmation, failure, **timeout with the
  late result discarded**, cancellation, capacity, expiry, no-store, isolation from the REST cache.
- `test_truth_separation.py`: ported to contract 2.0.
- `test_route_snapshots.py`: one snapshot per hydraulic model. The legacy snapshot is identical to the unmodified code.
- `test_pipe112_regression.py` (10, added post-baseline): 7 parametrized harmful-case regression tests + 3 unit tests for the neighbour separation gate.

## Defects found and fixed during testing (each now has a regression test)

| Defect                                                                                   | Found by                       | Fix                                                     |
| ---------------------------------------------------------------------------------------- | ------------------------------ | ------------------------------------------------------- |
| Leak split doubled the pipe length; mismatch applied after the split                      | independent P1 reproduction     | `aquascope-hyd-2` (`test_hydraulic_model.py`)            |
| `metrics.evaluate` would have leaked the true fault in the operator outcome               | Main's truth guard              | operator-safe outcome; `fault` key forbidden             |
| Locked (gated) candidates were approvable through the live API                            | live smoke test                 | eligibility-only approvals (`test_supported_interventions_never_bypass_the_gate`) |
| Not-applicable verification omitted required fields                                       | contract review                 | nulls, never absent                                      |
| Identical `evaluation.json` across packages tripped the dist guard                        | build guard                     | membership records the checked seed and id               |
| Deterministic `sha1(spec)` id plus seed and start time in operator data allowed inverting the truth | R2 review              | random ids; none of these in operator data               |
| Operator-confirmation form detached in the DOM (double-toggled `<details>`)               | joint test                      | explicit toggle button                                   |
| Reveal remounted the WebGL canvas (a 210 ms stall)                                        | perf probe                      | the canvas is kept across live changes                   |
| An open explorer covered the incident panel after keeping the canvas                      | perf probe                      | the explorer closes on a session or reveal               |
| Stale route snapshot (pre-541a68b)                                                        | baseline                        | re-recorded after a field-by-field payload diff          |

## Performance (Radeon 780M, Chrome, 1600×900, 60 Hz; `Aquascope-3D/docs/perf/live-*.json`)

| Measure                                              | Result                                                   |
| ---------------------------------------------------- | -------------------------------------------------------- |
| Twin load to first frame (production build)          | 1.45–1.48 s                                              |
| Home, water moving: average / 1% low / worst frame   | 60.0 fps / 48–51 fps / 21.7 ms                           |
| After the reveal (true network + leak), playing      | 60.1 fps / 50 fps / 20.4 ms (was a 209 ms stall before the fix) |
| Draw calls / triangles (incl. shadow pass)           | 202 / 188k (home); 142 / 166k (close-up after the reveal) |
| Main: simulate 72 h / investigate / outcome / reveal | 0.13–0.62 s / 0.85–2.1 s / 0.11–0.9 s / 0.07–0.09 s      |
| 16 consecutive sessions: GPU objects                 | constant: 46 geometries, 7 textures, 22 programs        |
| 16 sessions: JS heap after forced GC                 | 18.8 MB → 21.7 MB, plateauing (≈0.1 MB per session over the last 8) |
| 20 consecutive sessions (no forced GC)               | 0 console errors, no lost WebGL context                  |

**Not measured:** the RTX 3050 and Intel targets (hardware absent), GPU memory in bytes, refresh rates above 60 Hz.

## Post-report fixes (applied after the Windows baseline above)

| Fix | Files changed | Tests |
|-----|---------------|-------|
| **Pipe 112/21 neighbour separation gate. Removed 2026-12-16** after the merge with the complete-family K-way check (`docs/audit/PIPE_112_CONFIRMATION_FIX.md`); its 7 harmful-case tests are kept, the 3 gate unit tests were removed. A topological check in `aquascope/remediation/confirmation.py` blocks confirmation when the measurement cannot separate the confirmed pipe from hydraulically adjacent pipes by ≥ 2.0σ. Eliminates all 7 formerly-harmful pipe 112 → pipe 21 wrong confirmations. | `aquascope/remediation/confirmation.py`, `aquascope/network.py` | 10 new regression tests in `tests/test_pipe112_regression.py` (all pass) |
| **Sewer subprocess PYTHONPATH.** `test_sewer_imports_nothing_from_drinking_water_engine` injected the backend directory onto PYTHONPATH so the subprocess finds `aquascope` without an installed venv (macOS without virtualenv). | `tests/test_sewer.py` | Previously failed on macOS without venv; passes on both platforms |
| **Route snapshot re-recording (macOS / Python 3.14).** EPANET's native solver produces platform-dependent floating-point values. Both snapshot files re-recorded for macOS / Python 3.14. **Superseded:** the merge kept the Windows / Python 3.12 snapshots. | `tests/snapshots/route_payloads.json`, `tests/snapshots/route_payloads_hyd1.json` | `test_route_payloads_unchanged` passes on macOS |

**Post-fix test count (macOS, Python 3.14):** 333 passed, 3 skipped, 0 failed. After the merge and the gate removal, see the addendum at the top.

## Reproduce

See `AQUASCOPE_INTEGRATION_GUIDE.md` (setup) and the commands in the table above. The probes are
`node scripts/perf-live.mjs high <out.json> 16` and `node scripts/journey-probe.mjs <dir> 121 <key>` (preview and Main
running).
