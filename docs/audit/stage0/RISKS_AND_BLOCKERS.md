# Risks and Blockers: Stage 0

The full register is in [../AQUASCOPE_RISK_REGISTER.md](../AQUASCOPE_RISK_REGISTER.md). This file lists what Stage 0 found or confirmed, and what blocks each phase.

## Blockers (need an owner decision before the phase can finish)

| ID | Blocks | Decision needed |
|---|---|---|
| B1 | P0 doc fixes | Approve rewording `submission/FORM_ANSWERS.md:13` ("hybrid") and adding the 134-scenario denominator to the 98.5% claim (`DEMO.md`, form answers; the video narration would need re-rendering) |
| B2 | Any commit | Explicit instruction to commit, and on which branch (currently `main`; a feature branch is recommended) |
| B3 | P1 | Audit retention policy (unresolved; not invented); approve pseudonymised operator ids |
| B4 | P2 | Approve the declared cost table and loss values (`L_wrong`, `L_delay`) as assumptions, or delegate choosing them on validation |
| B5 | P3c | All 7 Sewer-ML gates: read the full terms (not shown on the form), authorise submission, access granted, schema checked, split verified, checkpoint licence accepted, GPU benchmarked |
| B6 | Publication | Repository licence (none today; not to be chosen by me) |
| B7 | Sync | Pushing `da47680`, `f8dee3e` (not to be done without instruction) |

## Technical risks found in Stage 0

| ID | Risk | Evidence | Mitigation |
|---|---|---|---|
| T1 | The first load after a cold `next dev` start may not boot the app (seen once; one reload fixed it) | BASELINE_TEST_RESULTS §4 | Reproduce in P0; warm-up reload in the demo checklist; optionally a boot retry |
| T2 | `regression_snapshot.py` does not cover route payloads, remediation results or the frontend, and runs only 49 tests | script source | Add `test_route_snapshots.py` before P1 code; keep the full pytest run |
| T3 | `sweep_journey.py` with `n > 0` overwrites the tracked `backend/data/sweep_journey.csv` | script source | Use `0` for smoke runs, or redirect `OUT` in a wrapper |
| T4 | Fresh-clone reproducibility is unverified (the existing venv and node_modules were reused) | BASELINE_TEST_RESULTS §5 | P0 fresh-clone test in a temp directory |
| T5 | Warnings hidden by `pytest.ini` (EPANET Error 240; EPyT-Flow pump pattern; a ResourceWarning note) | pytest `-W default` | Documented. Treat new warning types as review items |
| T6 | v2 compute time: K re-simulations per scenario | `investigation._predict` calls `hypothesis_run` | Benchmark on 20 validation scenarios first; the cache exists |
| T7 | v2 → confirmation needs an adapter to the existing `from_investigation` input shape. A wrong adapter could confirm incorrectly | `remediation/confirmation.py` | Adapter unit tests; "advisory only" fallback; gate code untouched |
| T8 | The residual "something else" state in v2 needs a declared outcome model. A bad choice biases stopping | design | Declare it, run sensitivity, report |
| T9 | v2 may show no gain on a 9-junction network | small search space | Report the negative result; v1 stays primary |
| T10 | Mutable global state: `_SCENARIOS` and `sc["_last_recommendation"]` held in-process; the v2 route must not collide with v1's stored recommendation | `api.py` | v2 stores under its own key |
| T11 | Live-demo latency: steps take seconds (waits of 5–10 s were used in the browser run) | browser journey | Warm-up; fallback recording verified to decode |

## Claim risks (stage and paper)
- "Hybrid" wording (B1).
- Unconditioned 98.5% (B1).
- 96% detection without the 21.7% normal-alarm context.
- Leak localisation top-1 of 42.5% (`docs/known_limitations.md`) is not in the pitch.
- Prior work (Mu et al. 2026; Cholewa et al. 2024) must be cited before claiming any contribution.

## Things that must not happen (from the brief, restated as checks)
- No change to `HYDRAULIC_UNLOCK_STATUSES`, `diagnosis.py`, `investigation.py`, `simulation.py` or the confirmation logic without approval.
- No sewer evidence path into Domain A; no fusion endpoint.
- No dataset or weights download, form submission, licence file, AGPL dependency, push or destructive git operation.
