# Sensor dropout, missing, invalid and stale telemetry — investigation

*2026-12-14 · Main `a5ac326` + the correction described in §5 · simulated validation only (EPANET Net1)*

## 1. Summary

* **The "fewer than 10 sensors" gap rests on a miscount.** Main has **6 fixed sensors (4 pressure + 2 flow)** and has
  always run with them. It has never had 10. The figure "9 pressure + 1 flow sensor" in
  `RESEARCH_PHASE_REPORT.md` (commit `a5ac326`) is wrong: it counts the 9-junction hidden simulator state, which feeds
  virtual field readings, as if it were sensors.
* **Graceful degradation, meaning diagnosing with a reduced sensor set, is not supported, and should not be claimed.**
  The Random Forest uses 43 features computed from exactly these 6 series. Running it without one of them would need
  either imputation (refused by the brief and by design) or a retrained model per sensor subset, which is an algorithm
  change with no quantitative case made for it.
* What the system does instead is **fail closed**: a missing, null, NaN, inf, short, off-grid or frozen-flow input is
  refused with a precise reason, and nothing downstream (investigation, confirmation, plan, intervention) runs. In
  600 × 17 refused runs: **0 diagnoses, 0 interventions, 0 harmful actions**.
* **Four genuine defects were found and corrected** (§5): (1) inf in flow was diagnosed as if valid; (2) NaN in flow
  was refused only by accident, with a misleading sklearn error; (3) the time axis was never checked; (4) a frozen flow
  meter was diagnosed as a leak and led to an unnecessary pipe isolation. Every refusal now returns
  HTTP 422 `invalid_telemetry` instead of 500 `internal_error`.
* **Residual limitations** (§6): a frozen pressure sensor is diagnosed (as `sensor_stuck`), not refused. Finite but
  implausible values (e.g. a −9999 sentinel) are not refused. A flow meter frozen at exactly 0 is indistinguishable from
  a stopped pump. None of these produced an unsafe intervention in the study.

## 2. Actual sensor configuration (answers to the brief's questions 1–4)

| Question | Answer | Evidence |
|---|---|---|
| Sensors in the Net1 model | pressure at junctions **11, 13, 22, 31**; flow on **pump 9** and **pipe 110** (tank riser) | `backend/aquascope/config.py` `PRESSURE_SENSORS`, `FLOW_SENSORS`; `/api/network.sensors`; every exported package |
| Exact count | **4 pressure + 2 flow = 6** | same |
| Already operates with < 10? | **Yes, always.** 6 < 10 | same; all benchmark metrics (macro-F1 0.923 etc.) were produced with 6 sensors |
| What "10" is and where it came from | Not in any committed file. Consistent with "9 pressure + 1 flow sensor" (= 10) in `RESEARCH_PHASE_REPORT.md` §7 step 3, which first appears in `a5ac326`. The 9 are the 9 junctions of `hidden_state.pressure` (clean simulator truth, used only to generate the virtual field reading in the investigation) | `git log -S "9 pressure"`; `simulation.run_scenario` |

The model input is fixed: `features.feature_names()` = 1 reference level + 6 features × 4 pressure sensors +
11 cross-sensor pressure features + 7 flow/mass-balance features = 43. The model has no notion of an absent sensor.

## 3. How invalid input was handled before this phase (question 5)

| Input condition | Before | Problem |
|---|---|---|
| pressure sensor key missing / series short | `ValueError` → **HTTP 500 `internal_error`** | correct refusal, wrong error class: the reason was hidden from the client |
| flow sensor key missing / short | same | same |
| null / NaN in **pressure** | `ValueError("non-finite pressure readings")` → 500 | as above |
| null / NaN in **flow** | refused only because the hybrid stacker's LogisticRegression rejects NaN: `"Input X contains NaN. LogisticRegression does not accept…"` → 500 | **accidental**; the RandomForest itself accepts NaN, so any change to the unselected hybrid model would have silently let it through |
| **inf** in flow | **accepted and diagnosed** | **silent**: accuracy 0.947 → 0.857, coverage 0.800 → 0.738, no warning |
| time axis shifted / zero / resampled | **accepted**; `first_alarm_time` and the pump-speed estimator used the wrong times | **silent**: with a 1-day shift the engine's hydraulic intervention rate changed 0.350 → 0.221 |
| time axis truncated | refused (short series) | ok |
| frozen pressure sensor | diagnosed (class `sensor_stuck`, test F1 1.000) | by design |
| frozen **flow** meter | **accepted and diagnosed as a leak** | **unsafe**: see §4 |
| finite but implausible value | accepted | see §6 |

## 4. Study (question 6 and all tested conditions)

`backend/scripts/sensor_dropout_study.py`. Population: the **fresh-test design**, 600 scenarios (10 classes × 3 mismatch
levels × 20; seeds 1 000 001–1 000 600, never used for training, tuning or threshold selection). For each scenario the
operator telemetry is perturbed in one of 21 ways, then the **unchanged production pipeline** runs: `diagnose_scenario` →
`_pipeline_confirmation` (investigation / verification reading) → `rank` → chosen action. The action is scored on the
hidden true simulated network with `remediation.evaluate.TrueNetwork.outcome`, the same function as the published
remediation benchmark. A perturbation only removes, nulls, corrupts or freezes values; nothing is ever filled in. The
hidden state used for the virtual field reading is untouched.

Outputs: `backend/data/robustness/sensor_dropout_study.json` (aggregates) and `.rows.json` (one row per scenario ×
condition). Run time 99 s on 14 workers. The pre-correction column comes from the same script run on an export of
`a5ac326`.

### 4.1 Results

`refused` = scenarios refused (of 600). Diagnosis metrics are over non-refused scenarios, against the scenario's true
class. `act / harm` = engine intervention rate / ineffective-or-harmful rate over the 240 hydraulic-fault scenarios.
`unnec.` = interventions on the 360 non-hydraulic scenarios.

| Condition | Before: refused · acc · cov · act · unnec. | **After: refused** | acc | macro-F1 | ECE | coverage | abstain | sel. acc | localisation | act | harm | unnec. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **baseline** | 0 · 0.947 · 0.800 · 0.350 · 0 | **0** | 0.947 | 0.947 | 0.057 | 0.800 | 0.200 | 0.988 | 83/158 | 0.350 | 0.000 | 0 |
| drop pressure 11 / 13 / 22 / 31 (each) | 600 | **600** | – | – | – | 0 | – | – | – | 0 | 0 | 0 |
| drop flow 9 / flow 110 (each) | 600 | **600** | – | | | 0 | | | | 0 | 0 | 0 |
| drop pressure 11 + 31 | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| drop pressure 22 + flow 9 | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| all pressure sensors unavailable | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| all flow sensors unavailable | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| missing: 1 null sample, pressure 13 | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| missing: 6 h nulls, pressure 22 | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| missing: 6 h nulls, flow 9 | 600 *(by accident)* | **600** | | | | 0 | | | | 0 | 0 | 0 |
| invalid: NaN, pressure 31 | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| invalid: **inf, flow 110** | **0** · 0.857 · 0.738 · 0.346 · 0 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| invalid: −9999 sentinel, pressure 22 | 0 · 0.818 · 0.687 · 0.350 · 0 | 0 | 0.818 | 0.790 | 0.097 | 0.687 | 0.313 | 0.857 | 87/158 | 0.350 | 0.000 | 0 |
| stale: pressure 22 frozen from 54 h | 0 · 0.473 · 0.735 · 0.092 · 0 | 0 | 0.473 | 0.408 | 0.406 | 0.735 | 0.265 | 0.472 | 27/103 | 0.092 | 0.000 | 0 |
| stale: **flow 9 frozen from 54 h** | **0** · 0.245 · 0.542 · 0.217 · **1** | **597** | (3 left) | | | 0 | 1.000 | | | 0 | 0 | 0 |
| stale: **time axis shifted 1 day** | **0** · 0.947 · 0.800 · **0.221** · 0 | **600** | | | | 0 | | | | 0 | 0 | 0 |
| stale: data stops at 66 h | 600 | **600** | | | | 0 | | | | 0 | 0 | 0 |

Notes on the measures:

* **Calibration** (ECE, 10 bins, top-1 probability vs top-1 correct). On the fresh-test baseline it is 0.057. The
  published 0.047 is on the benchmark test split with the evaluation module's binning: a different population, not a
  discrepancy.
* **Localisation** = top-1 candidate location equals the true pipe, among leak/valve scenarios whose class was
  correct. Baseline 83/158 = 0.53. This is the first time the figure is reported; it is low, and it is why the
  investigation step exists.
* **Investigation success** (confirmed by investigation with correct family and location): baseline 263; −9999
  sentinel 247; stale pressure 142.
* **Abnormal reported as normal:** baseline 4/540; −9999 sentinel 0; stale pressure 1. No condition increases silent
  "normal" verdicts.

### 4.2 Interpretation

* **Dropout of any sensor, of several, or of a whole measurement type:** fail closed. No output is produced, so no
  intervention can follow. This is safe. It is **not** graceful degradation in the sense of continuing to diagnose.
* **Frozen pressure sensor:** the pipeline keeps working and mostly reports what is true, that the sensor is stuck (365 of
  600 → `sensor_stuck`). Accuracy against the scenario's *original* class falls to 0.473 because the stuck sensor masks
  it. That is the expected outcome, not an error. The engine becomes more conservative (hydraulic intervention rate
  0.350 → 0.092) with 0 harmful actions. ECE 0.406 is measured against the original class, so it is not a meaningful
  calibration figure for this condition.
* **−9999 sentinel:** absorbed by the median-based features. Normal scenarios move to sensor-fault classes
  (`sensor_noise` 133), i.e. the bad reading is treated as sensor evidence, not as normal. Intervention behaviour is
  unchanged (0.350 / 0.000).
* **Frozen flow meter (before correction):** 59 of 60 normal scenarios were diagnosed `incipient_leak`, 85 scenarios
  had a leak **confirmed by investigation**, and one demand-anomaly scenario (`demand_anomaly-f61187cb9e`) received an
  unnecessary `isolate_pipe:11`. The model has no frozen-flow class (sensor faults are simulated on pressure sensors
  only), so a frozen consumption signal is read as unexplained water loss.

## 5. Corrections made (smallest justified change)

All in one choke point, `features.residuals()`, which diagnosis, detection, investigation, the investigation v2
planner and verification all call:

| Change | File | Justification |
|---|---|---|
| `TelemetryError(ValueError)` for every telemetry refusal; still a `ValueError`, so existing `except ValueError` paths (evaluation, remediation) behave as before | `features.py` | typed, explicit refusal |
| Finite check on **flow** (pressure already had one), naming sensor and count | `features.py` | inf was silently diagnosed; NaN refusal was accidental |
| Time axis must be exactly `0, 1800, …` for 144 samples | `features.py` | the features, detector and pump estimator index by position; shifted time changed outcomes |
| Frozen non-zero **flow** for ≥ 6 consecutive steps → refuse. Same window as the detector's existing frozen-pressure rule; exact zeros allowed (pump off) | `features.py` | frozen flow → false leak confirmations and an unnecessary isolation. **Zero false refusals across all 2 850 legitimate scenarios** (benchmark 2 250 + fresh test 600): no flow series ever repeats a non-zero value |
| `_telemetry_from_run` passes `time` (signature library) | `physics.py` | needed by the time check; values unchanged |
| HTTP 422 `invalid_telemetry` handler | `api.py` | the client sees the reason; it was a 500 with "see server log" |

Not changed: model, features, thresholds, calibration, investigation, confirmation, remediation.

Regression tests added (`tests/test_diagnosis.py`): non-finite pressure/flow (NaN, inf, null) refused; four off-grid
time axes refused; frozen flow refused while pump-off zeros are accepted and frozen pressure still yields
`stuck_22 > 0.3`; dropout of one pressure, one flow, all pressure, all flow → 422 `invalid_telemetry` on `/diagnosis`,
`/investigation` and `/remediation/confirm`, and no plan.

Evidence unchanged: the route-payload snapshot is identical before and after; the regression gate reproduces the
dataset and evaluation (see `FINAL_VALIDATION_REPORT.md`); the study baseline equals the committed fresh-test engine
metrics (0.350 / 0.350 / 0.000; 264 confirmed by investigation).

## 6. Residual limitations (documented, not changed)

1. **No reduced-sensor operation.** Losing any one of the 6 sensors stops diagnosis for that scenario. Supporting
   it would need per-subset models or a model trained with missingness, and their calibration and abstention would have
   to be validated again. Not done: no evidence yet that it is needed, and the brief excludes it without that evidence.
2. **Frozen flow at exactly 0** (pump off when the meter freezes) cannot be told apart from a stopped pump: 3 of 600
   in the study. All 3 abstained (INSUFFICIENT_EVIDENCE) and none led to an action.
3. **Finite implausible values are not range-checked.** Physical bounds would be new, untuned thresholds. In the study
   they did not cause unsafe actions.
4. **Real meters quantise.** The frozen-flow rule assumes a live flow meter never repeats a non-zero value for 3 h. That
   holds in simulation (1 % noise) but must be checked against the resolution of real meters before any field use.
5. There is no live ingest path. Telemetry reaches the pipeline only from `run_scenario` or from a scenario JSON in
   `data/scenarios/`. The checks above protect both, and any future ingest.
