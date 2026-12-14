# AquaScope Main — final engineering validation and AquaScope 3D integration readiness

*2026-12-14 · base commit `a5ac326` · changes in this phase are uncommitted, pending review · environment: fresh
`backend/.venv` from `requirements.lock.txt` (Python 3.12.10, scikit-learn 1.9.1, numpy 2.5.5, epyt-flow 0.17.4) on
Windows 11*

## 1. What was done

| Task | Outcome | Document |
|---|---|---|
| 1 Sensor dropout | The "< 10 sensors" premise is a miscount (Main has 6). Dropout, missing, invalid and stale input measured on 600 fresh-test scenarios × 21 conditions. **4 input-validation defects found and fixed**, all in `features.residuals()`; 14 regression tests | [SENSOR_DROPOUT_INVESTIGATION.md](SENSOR_DROPOUT_INVESTIGATION.md) |
| 2 Contract 1.1.0 | Frozen as a description of the current exporter; every field, unit, time axis and null documented from 3 real packages; 9 format defects recorded, **not** fixed | [PACKAGE_CONTRACT_1.1.0.md](../../integration/PACKAGE_CONTRACT_1.1.0.md), [examples/](../../integration/examples/) |
| 3 3D compatibility | 3D's own validator and schemas run against Main packages: data layer largely compatible, packaging layer and truth separation incompatible. 8 proposals, none applied | [COMPATIBILITY_REPORT_3D.md](../../integration/COMPATIBILITY_REPORT_3D.md) |
| 4 Live simulation | Execution interface designed; requires 7 Core-side changes; **not implemented**, awaiting both approvals | [LIVE_SIMULATION_API.md](../../integration/LIVE_SIMULATION_API.md) |
| 5 Validation | Full suite, benchmark reproduction, evidence check (below) | this document |

## 2. Code changes (all small; no model, feature, threshold, calibration or algorithm change)

| File | Change |
|---|---|
| `backend/aquascope/features.py` | `TelemetryError`; finite check on flow; time-axis check; frozen-flow-meter refusal |
| `backend/aquascope/physics.py` | signature library passes the time axis (values unchanged) |
| `backend/aquascope/api.py` | 422 `invalid_telemetry` handler |
| `backend/tests/test_diagnosis.py` | 14 regression tests |
| `backend/tests/snapshots/route_payloads.json` | **re-recorded fixture** (§3.1) |
| `backend/scripts/sensor_dropout_study.py`, `backend/data/robustness/` | study script and its results (aggregate 16 kB, per-row 4.3 MB) |
| `.gitattributes` | `docs/integration/examples/** -text` (byte-hashed packages) |
| `docs/…` | the five documents above, the 3 example packages, `docs/integration/check_3d_compat.py` |

## 3. Test results

### 3.1 Baseline was not 234/234
On a clean checkout of `a5ac326` in the pinned environment: **233 passed, 1 failed** (`test_route_payloads_unchanged`).
The research report's "234/234 pass" was not reproducible here. Diagnosis:

* The original snapshot (recorded at `9563a59`) **passes** at `9563a59` in this environment, so the environment is sound.
* HEAD's `diagnosis`, `investigation`, `measure`, `confirm` and `plan` payloads are **identical** to that original
  snapshot. Only `telemetry` and `verify` differ.
* Those two differ because `d330c93` deliberately added fields (`all_junction_pressures_m`; verify `series` junction
  pressures and pipe flows). Checked recursively: **no existing field changed or was removed**.
* The snapshot re-recorded in `d330c93` does not match even `d330c93`'s own diagnosis output. It was recorded in a
  different environment, most likely the scikit-learn 1.9.0 environment mentioned in the research report's limitations.

Correction: the snapshot was re-recorded **on the unmodified `a5ac326` code**, before any change in this phase. It now
differs from the original approved snapshot only in the 8 additive `telemetry`/`verify` entries. It then served as the
guard for this phase's changes.

### 3.2 After this phase's changes
**248 passed, 0 failed** (234 existing + 14 new), 41 s. Route snapshot unchanged by the corrections, so every route
returns byte-identical payloads for valid input.

## 4. Benchmark reproduction

| Evidence | Method | Result |
|---|---|---|
| Diagnosis evaluation (`evaluation.json`: macro-F1 0.923, ECE 0.047, Brier, coverage, selective risk, localisation, detection, investigation) | `scripts/regression_snapshot.py --check` (re-runs the evaluation into a temp dir) | **identical**: canonical hash `f5203187…` reproduced; `detector.json` and `selection.json` identical |
| Tests inside the gate (excl. remediation) | same | 116 passed |
| Dataset regeneration (`dataset.csv`, 2 250 scenarios) | same | **byte mismatch** (`11bd7928…` vs `b378dc4d…`). Only the 5 `slope_*` features differ, by ≤ 9 × 10⁻¹⁵ abs (≤ 1.4 × 10⁻¹² rel), from `np.polyfit`/LAPACK last-bit rounding. The **pre-change code produces the identical `11bd7928…`** on this machine, so this is environmental, not caused by this phase. The gate reports FAIL on this item only |
| Remediation, test split (n = 600; 240 hydraulic) | `python -m aquascope.remediation.evaluate test` in a scratch copy | **identical**: engine 32.1 % intervention / 31.7 % resolved / 0.4 % ineffective-or-harmful; naive top-1 30.8 % harmful; `test_scenarios.csv` identical; `test_rows.csv` differs only in benefit values by ≤ 1.4 × 10⁻⁸ |
| Remediation, fresh test (n = 600) | same, `fresh_test` | engine 35.0 % / 35.0 % / 0.0 %; naive 33.75 % harmful; every decision identical; one aggregate differs by 1 ulp (1.1 × 10⁻¹⁶ rel) |
| Seed 3090 vertical slice | exporter, clean worktree | AMBIGUOUS → J-32 reading 108.488 m → CONFIRMED_BY_INVESTIGATION (K-way 1.000) → isolate pipe 31 → passed constraints, leak stopped: **as reported** |
| Package determinism | two independent exports of seed 3090 | all 10 section hashes identical; `root_hash` differs by design (random `package_id`) |

**Previous evidence is unchanged.** No committed evidence file (`data/artifacts`, `data/remediation`,
`data/investigation_v2`, `data/regression`) was modified. All reproductions ran in temp directories or scratch copies.

Recommendation (not applied): compare the regenerated dataset with the same 12-significant-figure rule the gate already
uses for the evaluation, so the gate stops failing on last-bit BLAS differences across machines.

## 5. Corrections to earlier reports (errata)

| Earlier statement | Where | Correct statement |
|---|---|---|
| "Generate telemetry: 9 pressure + 1 flow sensor"; "Sensor telemetry generation … 9 junctions" | `RESEARCH_PHASE_REPORT.md` §1, §7 | **4 pressure + 2 flow sensors.** The 9 junctions are hidden simulator state |
| "graceful degradation when fewer than 10 sensors" as the remaining gap | Stage A/B report (not in this repo) | the system always uses 6; it does **not** degrade gracefully when one is lost. It refuses (fail-closed), now with a typed 422 |
| "234/234 pass on commit 7d695a2" | `RESEARCH_PHASE_REPORT.md` §10 | 233/234 reproducible in the pinned environment; the snapshot fixture was mis-recorded in `d330c93` (§3.1). 248/248 after this phase |
| "Ground truth not in operator-facing outputs (physically separated in package schema)"; "operator/reveal separated" | `RESEARCH_PHASE_REPORT.md` §1, §6, §12 | **False for schema 1.1.0**: `scenario_id` (true class) in 5 operator files, `spec` in the shared manifest, the full hidden pressure state in `operator/telemetry.json` (contract D1, D2) |
| "The package supports the AquaScope 3D 'Parallel Realities' feature" | `RESEARCH_PHASE_REPORT.md` §3 | 3D's validator rejects 1.1.0 packages; 3D currently uses its own interim extractor |
| "Localisation top-1 accuracy not broken out" | `RESEARCH_PHASE_REPORT.md` §11 | now measured on the fresh test: **83/158 = 0.53** (top-1 candidate pipe, leak/valve scenarios with correct class) |
| G3 "whether this affects diagnosis has NOT been established" (3D) | 3D `PACKAGE_CONTRACT.md` | **reproduced in Main**: before the leak starts, the leak-model run differs from the fault-free model by 2.41 m at J-31 (pipe 121), 0.45 m (pipe 31), and **22.3 m at J-10 / 9.97 m at sensor 11 (pipe 10)**. Effect on diagnosis still not established (§7 B3) |

## 6. Validation categories (what has and has not been shown)

| Category | Status |
|---|---|
| **Simulated validation** | Done. Every result above is from EPANET Net1 simulations with synthetic noise, faults and model mismatch |
| **Benchmark validation** | Done **on Main's own simulated benchmark** (2 250-scenario split + 600 fresh-test scenarios), and reproduced in this phase. No external or published benchmark (e.g. BattLeDIM / L-Town) has been run |
| **Field validation** | **None.** No real utility data, sensors, meters or network |
| **Production readiness** | **Not ready.** Net1 only (9 junctions); a single global EPANET lock; no live ingest; no reduced-sensor operation; no authentication; outputs explicitly "NOT VALIDATED FOR REAL-WORLD EXECUTION" |

## 7. Competition-readiness assessment (updated)

Supportable claims, each with reproducible evidence in this repo:

* End-to-end simulated pipeline from injected fault to verified intervention, reproducible bit-for-bit in decisions.
* On 240 hydraulic-fault test scenarios, the engine was ineffective or harmful in 0.4 % of cases vs 30.8 % for naive
  top-1 (fresh test: 0.0 % vs 33.75 %), at an intervention rate of 32–35 %. The low harm rate comes **with** low
  coverage; state both numbers together.
* Calibrated diagnosis (macro-F1 0.923, ECE 0.047 on the simulated test split) with abstention.
* **New, this phase:** unusable telemetry (any of 6 sensors missing; null, NaN or inf readings; stale, shifted or
  truncated time; frozen flow meter) is refused with a reason. Across 10 200 perturbed runs there were zero silent
  diagnoses and zero interventions.

Do not claim:

* graceful degradation under sensor loss (it fails closed);
* operator/reveal truth separation in Main's 1.1.0 packages;
* that 1.1.0 packages are 3D-compatible;
* field, production or real-network validity;
* localisation is strong (0.53 top-1 before investigation);
* "98.5 %" as overall accuracy (it is conditional; unchanged from the earlier report).

**Readiness:** credible as a **simulation research prototype with an honest safety story**. It is **not** ready to
present a joint Main + 3D product until blockers B1 and B2 are resolved, because a judge opening an operator package
can read the answer in it.

## 8. Remaining blockers

| # | Blocker | Owner | Severity |
|---|---|---|---|
| **B1** | Simulator truth in operator-facing data: `scenario_id`, `manifest.spec`, `all_junction_pressures_m` (contract D1/D2). Fix = schema 2.0.0 + route changes (compatibility P2) | Main, with 3D sign-off | **high**: invalidates any blind operator exercise built on Main packages |
| **B2** | No agreed integration contract: 3D's v1.0 draft 2 awaits the Core owner's acceptance; Main's 1.1.0 is incompatible. Decision P1 (adopt 3D's format; who produces it) | both developers | **high** |
| **B3** | Pre-fault twin discrepancy (3D G3), reproduced here up to 22.3 m at a junction and ~10 m at a sensor before the leak starts. Root cause and effect on diagnosis unknown. The day-1 baseline may absorb a stationary offset, but this is not established | Main | **high** for any "before/after" visual; unknown for the metrics |
| B4 | Live simulation interface not implemented; needs Core owner + 3D approval (R1–R7) | both | medium |
| B5 | No reduced-sensor operation; any single sensor loss stops diagnosis | Main (research decision) | medium; safe but unavailable |
| B6 | Dataset byte reproduction is machine-dependent (last-bit LAPACK); the regression gate fails on it | Main | low (metrics reproduce exactly) |
| B7 | Environment sensitivity: route outputs differed between the environment that recorded the `d330c93` snapshot and the pinned one. Pin and record the runtime (P5) | Main | low–medium |
| B8 | 3D requests C1, C2, C4, C5 and gap G2 (structured K-way posterior) open | Main | medium for the 3D experience |
| B9 | This phase's changes are uncommitted; review, then commit on a branch | project owner | procedural |

No git history was modified; nothing was pushed or deployed; the AquaScope 3D repository was only read.
