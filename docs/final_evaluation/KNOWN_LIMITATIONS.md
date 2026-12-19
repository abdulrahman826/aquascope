# Known limitations (nothing here is hidden elsewhere)

## Data and models
1. **All results are synthetic.** One simulated 74-junction network; no field data; no second network. Accuracy is *simulation* accuracy, not field accuracy.
2. Headline 100 % (660/660) is *given that a fault is present* and excludes the 60 normal scenarios; 5-way accuracy 718/720 (99.7 %), 12-subtype 91.7 %.
3. Leak localisation: exact pipe 35/120 (29.2 %), top-3 72/120 (60 %), within two nodes 109/120 (90.8 %) — recomputed independently through the live path. Random guessing within two nodes ≈ 24 %.
4. ACT-NOW can name the **wrong sensor id** (14 of 71 sensor ACT-NOW decisions in a 240-scenario independent sample) because the ambiguity check only covers pipes. (F-06, open). Root cause found, not fixed: sensor localisation ranks by shift residual, which dropout/stuck faults do not produce; fresh test: dropout exact id 1/24 and 15 of 16 ACT-NOW wrong (`H2_H3_ROOT_CAUSE.md`).
5. A severity-1.0 leak (seed 9005) was diagnosed as a zone demand change with ACT-NOW at simulated hours 60-66 (F-07, open). Fresh 240-diagnosis sweep: 2 wrong-family (both severity 1.0, earliest window), 1 ACT-NOW; leak/demand are near-degenerate while the residual is still developing (`H2_H3_ROOT_CAUSE.md`).; the benchmark did not cover severity extremes at early times.
6. Normal operation is reported as ABSTAIN (never "no action"), 25/25 runs (F-08). Safe but not a clear all-clear.
7. Pipe-level probabilities are not calibrated; the family confidence is (ECE 0.004 on the synthetic test split, taken from the benchmark, not recomputed).
8. `pump_degraded` at severity 0.6 stops the pump entirely, so outage vs degraded is confused (F-11). Multiple simultaneous faults are not supported.

## Real-world readiness
9. **No real SCADA / IoT integration exists.** The ingestion boundary validates and stores readings but the diagnosis engine only reads simulator telemetry. Live physical diagnosis would need the real network's EPANET model, a sensor mapping and a new validation.
10. The dashboard stream replays a precomputed simulated record at 1 simulated hour per 10 s refresh. It is labelled SIMULATED everywhere (header chip, frame `data_source`, health).
11. Single in-memory live session; lost on restart. Single process, single SQLite file; no HA, no multi-tenant isolation.

## Security (see `SECURITY_AUDIT.md` §4)
12. No TLS, MFA, password reset/change, token refresh or account lockout; token in sessionStorage; limiter is per process; docs endpoints public; `AQUASCOPE_AUTH=off` exists; the AquaScope 3D app has no login; no dependency scan or pentest.

## Process
13. R5 (Telugu/Hindi, voice, mobile, onboarding) **not present in this tree**: it is on the friend's branch and has not been verified.
14. Docker files were written but **not run** (no daemon). The one-command test script was run; the clean-venv install and test run are reported in `TEST_AND_COVERAGE_REPORT.md`.
15. The red "injected fault" marker is **off by default** and only engineers/admins can switch it on (F-04 fixed). The ops pages and the demo guide may still mention the old default; check before presenting.
16. `window.prompt()` is used for notes in the work-order UI (F-22).
17. The UI merge (`a6dbeb7`) is committed locally, not pushed, and has only been checked by build, lint and a route/console sweep, not by design review.
