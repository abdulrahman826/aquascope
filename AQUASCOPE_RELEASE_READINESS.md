# AquaScope: release readiness (2026-12-15)

## Status: **DEMO READY**

The integrated system works end to end, on real Main and real 3D, from a clean start, with recovery verified. It is not
a release candidate:

- contract 2.0 is not yet signed off by both developers (`docs/integration/CONTRACT_2.0_SIGNOFF.md`);
- the target hardware is unmeasured;
- the corrected-model safety regression (pipe 112 confirmed as 21) is reduced, not closed: 2.1% → 0.4% ineffective or
  harmful on a new held-out split (`docs/audit/PIPE_112_CONFIRMATION_FIX.md`).

It is not production-validated: there is no real-world operational evidence.

## Acceptance criteria

| Criterion                                                     | State | Evidence                                                    |
| ------------------------------------------------------------- | ----- | ----------------------------------------------------------- |
| Actual repository state verified; baseline recorded           | met   | `docs/integration/BASELINE_REPORT_2026-12-15.md`            |
| R1–R4 resolved; one authoritative contract                    | met   | `docs/integration/AQUASCOPE_CONTRACT_2.0.md`; old specs carry SUPERSEDED banners |
| Hydraulic correctness (P1) reproduced, root-caused, fixed; benchmark impact assessed | met | `docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md`; regression gate PASS |
| Live API with validation, limits, timeouts, isolation, cancellation, expiry, health and readiness, authorised reveal | met | `tests/test_live_api.py` (21) |
| Full product journey (steps 1–16) on real Main and real 3D    | met   | joint tests 6/6; leak journey 3/3 on random seeds           |
| Honest abstention, investigate and failure states             | met   | joint baseline test; e2e failure tests; Main decision mapping test |
| Recovery: Main down, restart, refresh, invalid data, timeout, expired session | met | joint and e2e; `test_timeout_discards_a_late_result` |
| Performance measured; leaks checked                           | met (on available hardware) | `AQUASCOPE_FINAL_TEST_REPORT.md`              |
| Regression suites pass                                        | met   | 2026-12-16: Main 329; 3D unit 122 (1 environmental skip); e2e 49; joint 6 |
| Documentation synchronised                                     | met   | this set of six documents; 3D README and RUNBOOK              |

## Before calling it a release candidate

1. ~~Commit, then regenerate the examples, the library and Incident C on clean commits.~~ Done 2026-12-16: all stamped
   `612929a`, then again at `b7582df` after the second reading (`commit_dirty: false`); `registry/ROOTS.txt` and
   `library/ROOT.txt` updated. Five packages changed from investigate to act now, all on the true location.
2. ~~Decide the response to the pipe 112 / 21 confirmation error.~~ Done 2026-12-16: complete-family K-way check,
   validated, then evaluated once on the new `fresh_test_2` split (5 → 1 harmful). Then a pre-registered second
   separating reading, evaluated once on the new `fresh_test_3` split: 1 → 0 harmful, acts 28.3% → 37.9%.
3. Measure on the target RTX 3050 and Intel machines with `node scripts/perf-live.mjs high|low …`.
4. Decide a retention policy for `backend/data/live/audit.jsonl` and `backend/data/audit/`.
5. Both developers sign off contract 2.0: the record, checklist and pinned object ids are ready in
   `docs/integration/CONTRACT_2.0_SIGNOFF.md`. **Still open:** only the developers themselves can sign.

## Recoverability

- Nothing was committed, pushed or deployed.
- Pre-mission safety branches exist: `backup/pre-mission-59c6259` (Main) and `backup/pre-mission-7e712ee` (3D).
- Local `main` in Main was fast-forwarded (no rewrite) to `origin/main` `4f87b6e`.
- Removed tracked files (the old examples, the old library, Incident B's location, the retired tools) remain in git
  history. Incident B's operator files moved to `Aquascope-3D/retired/incident-b/`.
- The committed `backend/data/sweep_journey.csv` was restored after the sweep. New results are in
  `backend/data/benchmarks/hyd2/`.
