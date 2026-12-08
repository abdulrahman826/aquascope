# P2 Delivery Report: Investigation v2 (decision-value planner)

Date: 2026-12-04. Base `f8dee3e`; working-tree changes only. **Nothing committed or pushed.** Status of the feature: **EXPERIMENTAL.**

Simulated on EPANET Net1. Every number below is from simulated scenarios with outcomes on the hidden true simulated network, not real-world validation.

## Headline
- On the held-out fresh test set, the selected variant **A5g technically passes the pre-registered metric gate** against v1 (A2): wrong-location-or-class actions 0/600 for both; resolved 87/240 vs 84/240.
- **The gain is small and not statistically clear:** paired difference +0.0125 (95% CI −0.025 to +0.050), i.e. 3 more faults resolved out of 240. Mean measurement cost is slightly *higher* (0.878 vs 0.855 units per incident).
- The large validation gain (+0.144, CI 0.106–0.183) **did not replicate** on test.
- A5 exactly as defined in the plan **fails** (29/240 resolved).
- **Recommendation: keep v1 primary in the guided demo.** The gate's letter is met, but its spirit (a real improvement) is not shown. Owner decision.

## Deviations from the approved plan (owner review requested)
1. **Two variants, declared before any run.** The plan's decision model lets v2 choose "act on the prior" without measuring. The existing gate blocks every unconfirmed hydraulic action (`from_diagnosis` never unlocks), so that choice can never be carried out. I declared, in the config file and before any v2 run:
   - **A5**: the decision problem exactly as defined;
   - **A5g** (gate-aware): `act(k)` is available only when a mirror of the existing confirmation checks (pair separation ≥ 2, |z| ≤ 3, pair posterior ≥ 0.95, equal-prior K-way posterior ≥ 0.5) would pass for k. The real gate still decides afterwards, unchanged.
   - The variant was chosen on **validation only**, by a rule written into the config before running.
2. **Utilities and costs were set a priori** (blocker B4: "set a priori and reported"). They were not tuned on any split: `L_wrong = 4`, `L_delay = 0.5`, cost table co-located gauge 1 / unmonitored junction 2, converted to utility at 0.05 per unit, residual σ = 3 m, K = 4.
3. **Output location.** The plan put the eval JSON in `backend/data/artifacts/`. `regression_snapshot.py --check` hashes every file in that folder, so new files there fail the gate. Outputs are in `backend/data/investigation_v2/` instead. The harness was edited for this path only, after the test run (planner and config hashes unchanged; see §3).
4. **Gauge-noise sensitivity** patches `investigation.GAUGE_NOISE_M` inside the harness worker processes for *all* systems (v1 and v2), instead of passing it to v2 explicitly, because v2 reuses `_predict`, which reads the constant. Recorded in the output JSON.
5. **Test set** = the existing fresh test set (`fresh_test_rows()`, 600 scenarios, seeds never used for training or selection), the set behind the "1 of 264" wrong-confirmation figure.

## 1. Files created
| File | Lines | Purpose |
|---|---|---|
| `backend/aquascope/investigation_v2.py` | ~200 | `plan()`: K states + residual, Gauss–Hermite EVSI, cost, stop rule, EIG as a labelled diagnostic. `measure_and_confirm()`: adapter into the unchanged gate; returns "advisory only" when the two-hypothesis shape cannot represent the case. `POST /api/investigation/{sid}/v2` |
| `backend/aquascope/investigation_v2_config.json` | | All declared assumptions, both variants, the variant-selection rule and the acceptance gate, written before any run |
| `backend/aquascope/eval_investigation_v2.py` | ~300 | A0–A5g + oracle, sensitivity runs, stratified paired bootstrap, gate check |
| `backend/tests/test_investigation_v2.py` | | 7 tests (below) |
| `backend/data/investigation_v2/` | | `investigation_v2_val.json`, `investigation_v2_eval.json` (fresh test), per-scenario row CSVs. Commit hash, config, dataset MD5, bootstrap seed recorded |

## 2. Files modified
| File | Change |
|---|---|
| `backend/aquascope/api.py` | +2 lines at the end: include the v2 router. No handler changed |
| `backend/aquascope/audit_router.py` | The v2 route is recorded as `investigation_recommendation`, origin `model_generated`, with "Advisory recommendation." and "Experimental method." |

**Not touched:** `diagnosis.py`, `investigation.py`, `simulation.py`, the whole `remediation/` package including the gate constants (checked with `git diff --quiet`, §3).

## 3. Commands run
| Command (cwd `backend/`) | Exit | Result |
|---|---|---|
| smoke script on 3 demo presets (temporary, not in the repo) | 0 | Planning 0.04–0.44 s per scenario |
| `pytest tests/test_investigation_v2.py` | 0 | 7 passed |
| `python -m aquascope.eval_investigation_v2 timing` | 0 | 20 validation scenarios, 59 s wall (6 workers) |
| `python -m aquascope.eval_investigation_v2 val` | 0 | 450 scenarios, 0 errors, 244 s. Selected **A5g** |
| `md5sum` of planner, config, harness → then `... fresh_test` | 0 | 600 scenarios × 3 noise levels, 0 errors, 309 / 308 / 405 s |
| `md5sum -c` afterwards | | planner and config unchanged; harness changed only for the output path (deviation 3) |
| `pytest -q` (full) | 0 | **223 passed** (216 existing + 7 new), 37 s; includes the 45 route-payload snapshots |
| `scripts/regression_snapshot.py --check` | 0 | PASS |
| `git diff --quiet` on diagnosis, investigation, simulation, remediation/ | 0 | untouched |

## 4. Results
**Sanity check:** my A2 reproduces the stored v1 evaluation exactly, on validation (35/180 resolved, 165 confirmations, `val_evaluation.json`) and on fresh test (84/240 resolved, 1/264 wrong confirmations, `fresh_test_evaluation.json`). A0 also matches (76/180 on validation).

### Validation (variant selection only), gauge noise 0.1 m
| System | Resolved (of 180 hydraulic) | Wrong action (of 450) | Mean cost | Gate vs A2 |
|---|---|---|---|---|
| A2 v1 | 35 (0.194) | 0 | 0.782 | |
| A5 as defined | 15 (0.083) | 0 | 0.736 | fail |
| A5g gate-aware | 61 (0.339) | 0 | 0.829 | pass; paired +0.144 [0.106, 0.183] |

### Fresh test (held out, run once), gauge noise 0.1 m, n = 600 (240 hydraulic-fault)
Resolved rate: hydraulic-truth scenarios. Wrong action and ineffective rates: all 600. Cost: declared relative units per incident. Brackets: bootstrap 95% CI, 1,000 stratified resamples.

| System | Resolved | Wrong location or class action | Ineffective or harmful | Measured | Mean cost | Wrong confirmations |
|---|---|---|---|---|---|---|
| A0 naive top-1, no gate | 148/240 = 0.617 [0.567, 0.667] | **83/600 = 0.138** | 83/600 | 0 | 0 | n/a |
| A1 gate only, no measurement | 0/240 | 0/600 | 0 | 0 | 0 | n/a |
| **A2 v1** | 84/240 = 0.350 [0.304, 0.396] | 0/600 | 0 | 358/600 | 0.855 | 1/264 |
| A3 random node | 16/240 = 0.067 [0.037, 0.096] | 0/600 | 0 | 584/600 | 1.485 | 0/101 |
| A4 max predicted spread | 92/240 = 0.383 [0.338, 0.433] | 0/600 | 0 | 584/600 | 1.442 | 1/271 |
| A5 as defined | 29/240 = 0.121 [0.083, 0.154] | 0/600 | 0 | 295/600 | 0.690 | 1/103 |
| **A5g (selected)** | 87/240 = 0.362 [0.317, 0.404] | 0/600 | 0 | 361/600 | 0.878 | 1/276 |
| Oracle | 240/240 | 0 | 0 | n/a | n/a | n/a |

**Gate (A5g vs A2):** wrong action not higher ✅ (0 = 0); resolved point estimate higher ✅ (87 > 84); paired difference +0.0125 [−0.025, +0.050], so **not distinguishable from zero**.

**By mismatch (resolved, of 80 each):** A2 38 / 34 / 12, A5g 38 / 34 / 15 at 0 / 5 / 15%. The whole difference is at 15% mismatch.
**By class (resolved, of 60 each):** abrupt leak A2 14, A5g 16; incipient leak 17, 17; pump 48, 50; valve 5, 4.

### Sensitivity (fresh test)
| Setting | A2 resolved | A5g resolved | Paired diff [95% CI] | A5g mean cost |
|---|---|---|---|---|
| Gauge noise 0.05 m | 83/240 | 94/240 | +0.046 [+0.004, +0.088] | 0.912 |
| Gauge noise 0.1 m (base) | 84/240 | 87/240 | +0.013 [−0.025, +0.050] | 0.878 |
| Gauge noise 0.2 m | 85/240 | 87/240 | +0.008 [−0.029, +0.042] | 0.827 |
| K = 2 | | 95/240 | | 0.910 |
| K = 6 | | 83/240 | | 0.845 |
| Cost ×0.5 | | 89/240 | | 0.913 |
| Cost ×2 | | 86/240 | | 0.832 |

Wrong-location-or-class actions were 0/600 for A5g in every setting. One wrong confirmation in every v1/v2 run (the same scenario family as v1's known 1/264).

### What the evaluation says
- **The gate does the safety work, not the planner.** Every gated system has 0 wrong actions; naive top-1 has 83/600.
- **The planner choice matters only a little within the gate.** A5g ≈ A2 ≈ A4 on resolved rate; A4 resolves the most (92) but measures in 97% of incidents.
- **Expected information gain is not decision value.** On the confident pump preset, EIG ≈ 0 bits at every node while EVSI at junction 10 is 1.46: a reading changes the action (it unlocks confirmation) without changing the belief much.
- **A5 as defined is the wrong decision model under this gate** (29/240). This is reported, not hidden.

## 5. Tests (`test_investigation_v2.py`)
- Value of perfect information = 1 and of useless information = V₀ (analytic check of the quadrature).
- EIG > 0 while EVSI equals its analytic value: they are different quantities.
- `plan()` is deterministic; the rule recommends argmax(EVSI − cost) only when EVSI > cost.
- **Planner never reads hidden state:** identical output with `hidden_state` and `ground_truth` removed.
- A higher cost multiplier never raises any node's net value.
- The adapter's confirmation **is** the unchanged gate's return value (spy on `confirm_measurement`); "advisory only" never unlocks.
- Route: 200, `EXPERIMENTAL`, "Advisory recommendation.", no hidden state in the body, audit record with "Experimental method.".

## 6. Performance
- Planner latency (fresh test): median 0.076 s, p95 0.60 s per scenario. About 0.1–0.4 s on the demo presets.
- Evaluation: ~5 min per 600-scenario pass with 6 workers (the K hypothesis runs are cached).

## 7. Known limitations
- Utilities and costs are declared assumptions in relative units, not real costs. The cost of a wrong action relative to a delay was not elicited from anyone.
- The residual state ("something else") is a wide Gaussian around the mean prediction; it is not a physical model.
- One measurement only. A6 (two sequential readings) was not implemented.
- The gate mirror in A5g approximates the gate during planning (per-state σ vs the gate's pooled σ); the real gate decides afterwards.
- The UI does not call the v2 route yet (P4).

## 8. Risks
- The validation gain did not replicate on test, so the size of any real benefit is uncertain even in simulation.
- K = 2 scored best on test (95/240). Switching to it now would be tuning on the test set; the sensitivity rows are reported only, and the config stays at K = 4.

## 9. Git diff summary
2 tracked backend files modified (`api.py` +2, `audit_router.py` +2), 4 new backend files, 1 new data folder, this report. No commits.

## 10. Acceptance
| Criterion | Result |
|---|---|
| Decision problem implemented as defined | ✅ A5; plus the declared gate-aware A5g |
| No hidden ground truth in the planner | ✅ test |
| EIG reported separately, not used as decision value | ✅ |
| A0–A5 evaluated on the same scenarios, validation-only selection, bootstrap CIs, denominators | ✅ (A6 stretch not done) |
| Sensitivity: mismatch, gauge noise, cost ×0.5/1/2, K = 2/4/6 | ✅ |
| Demo gate, metric part | ✅ by its letter for A5g; improvement not statistically clear |
| Full test suite | ✅ 223/223 |
| Regression snapshot | ✅ PASS |
| v1 unchanged | ✅ route snapshots (in the suite) |
