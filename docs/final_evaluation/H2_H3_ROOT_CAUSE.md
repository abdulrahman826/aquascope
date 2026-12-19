# H2 and H3: root-cause investigation (status: **OPEN, not fixed, ACT-NOW behaviour unchanged**)

All scripts are in `docs/final_evaluation/h2h3/` (read-only against the application; run from `backend/` with `PYTHONPATH=.`). Seeds are fresh (710000+, 720000+), outside the benchmark splits.
These are *synthetic-simulation* observations on small samples; they explain the mechanism, they are not a new benchmark.

## H2 · ACT-NOW names the wrong sensor id

**Mechanism (code-level).** `physics.diagnose()` (`physics.py:110-114`) ranks sensor candidates by one number per sensor: the squared weighted *shift residual* (`yw[i]**2`) of that sensor. That is the right evidence for bias and drift (the readings move) and the wrong evidence for the other two subtypes:
* `sensor_dropout`: the readings are missing, so there is no shift to rank. The evidence is the per-sensor missing fraction (`features.miss_*`, `fmiss_*`), which is used for deciding the *subtype* (`miss_max`) but never for choosing the *sensor*.
* `sensor_stuck`: same, the evidence is `stuck_*` / `fstuck_*`.
The first-ranked sensor is then essentially noise. `location_is_ambiguous()` (`diagnosis.py:174`) returns `False` for any non-pipe location, so nothing downgrades the decision, and the reason text says "location resolved".

**Fresh measurement** (`h2_sensor_id.py`, 96 scenarios: 4 subtypes × 2 severities × 12 seeds, diagnosed at sample 216):
| Subtype | exact sensor id | ACT-NOW issued | ACT-NOW with wrong sensor | argmax of missing/frozen feature |
|---|---|---|---|---|
| sensor_bias | 24/24 | 24 | 0 | n/a |
| sensor_drift | 22/24 | 22 | 0 | n/a |
| sensor_stuck | 20/24 | 24 | 4 | 24/24 |
| sensor_dropout | **1/24** | 16 | **15** | 24/24 |
Total: 86 ACT-NOW on family *sensor*, 19 with the wrong sensor id. (Earlier audit: 14 of 71.) Family and subtype were right in 95/96; **the error is only in "which instrument"**.
Margin diagnostic: among ACT-NOW decisions, the log-likelihood gap between the first and second sensor candidate has median 0.01 when wrong and 2.04 when right; a gap threshold of ≥ 1 would have removed every wrong ACT-NOW in this sample (37 of 86 ACT-NOW kept), ≥ 2 likewise (34 kept).

**Operational consequence.** The operator is told "verify the instrument" about a sensor that is healthy while the faulty one keeps feeding the dashboard; for dropout, the real fault (missing data) is visible anyway on the telemetry page, so the damage is wasted field time and misplaced trust in "location resolved", not a hydraulic action. Moderate, not safety-critical.

**Proposed corrections (none applied).**
1. Localise `sensor_stuck` / `sensor_dropout` by the per-sensor frozen/missing fraction (physics-side change, no retraining of RF/GNN; the 24/24 above is an in-sample check only).
2. Add an ambiguity gate for non-pipe locations: top-two loglik gap < 1 → INVESTIGATE ("location is ambiguous"), same as pipes.
3. Re-validate on the **validation** split only, re-run the benchmark once, and report `wrong_when_confident` and the sensor exact-id rate before/after. Do not tune on test.

## H3 · A severe leak called a demand change with ACT-NOW

**Reproduction.** `abrupt_leak`, severity 1.0: seed 9005 (P043), diagnosed at samples 240 and 264 → "demand, zone B", ACT-NOW 93.4 %, all three experts agreeing on *demand*; recovers to leak/P043 at 288 (INVESTIGATE). The new fresh sweep (`h3_leak_as_demand.py`, 2 event classes × 3 severities × 10 seeds × 4 times = 240 diagnoses): **2 wrong-family diagnoses (0.8 %), 1 of them ACT-NOW** (seed 720010, P019 → demand J53, 94.4 %, experts physics/RF/GNN all "demand"). All wrong ones: severity 1.0, earliest diagnosis time (216). Severities 0.4 and 0.7: 0 wrong in 160 diagnoses.

**Mechanism (evidence-supported, not proven).**
* A leak and a localised demand increase are hydraulically close: both remove flow at a node. They differ in time pattern (a leak is pressure-driven and follows the demand cycle weakly) and in how the residual grows. In the first monitoring window after a very large event the residual is only partly developed: the fitted leak scale rises 0.91 → 1.25 → 1.83 over samples 216 → 240 → 288 for seed 9005 while the misfit falls 133 → 116 → 16 (`h3_scale_check.py`). It is *not* the physics scale clip (4.0).
* In that partial window the best single-pipe leak fit lands on the wrong pipe (P055/P039 instead of P043), and `abrupt_leak` is additionally multiplied by two sigmoid terms (`growth_ratio`, `pattern_corr`, `physics.py:134`) that `demand_*` classes do not have. For seed 9005 at 240: leak misfit 111 vs demand misfit 131 yet `demand_local` scores −51.5 against −65.4 for `abrupt_leak`. In the 720010 case the leak and demand fits tie (misfit 0.8 each; signal still tiny: null misfit 5.4) and the pattern terms decide: `cons_growth` is 1.4 (typical for correct severe leaks at the same time: 14.5).
* The RF and GNN+GRU were trained on a generator whose severity-1.0 leaks are rare, and they agree with the physics, so "experts agree" and the 0.30 confidence gate do not protect (calibration is validated on the benchmark distribution, where `wrong_when_confident` = 0 / 720).

**Operational consequence.** For up to ~12 simulated hours (seed 9005: samples 240-264, recovered by 288) an operator could be told "demand change in zone B, act now" while a pipe is leaking ≈ 16 L/s. Action taken on a demand diagnosis (check zone valves/consumption) delays isolation; water loss and possible damage continue. The reverse is not seen in the sample. Rare (0.4 % of this sample's diagnoses, 2 of 60 severity-1.0 diagnoses), but it is the highest-severity input class.

**Proposed corrections (none applied).**
1. Treat the *first* windows after a large residual jump as provisional: if the fitted scale is still rising between consecutive diagnoses (or the residual is below N samples old), cap the action at INVESTIGATE.
2. Require leak-vs-demand agreement from the physics growth/pattern evidence before ACT-NOW when the best demand and best leak fits are within a margin (a "family margin" gate).
3. Extend the generator/validation to severity extremes and early times, re-validate on the validation split, re-run the benchmark once; accept the change only if wrong-when-confident stays 0 and ACT-NOW coverage loss is reported.

## Status
Neither finding is closed. They are documented here, in `BUG_AND_REMEDIATION_REGISTER.md` (F-06, F-07) and `KNOWN_LIMITATIONS.md`. Both gates change decision behaviour, so each needs your approval before implementation.
