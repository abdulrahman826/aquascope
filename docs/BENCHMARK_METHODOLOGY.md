# AquaScope — Benchmark Methodology
*December 2026*

---

## 1. Network

EPANET Net1 (bundled with EPANET). 9 junctions, 12 pipes, 1 pump, 1 tank. Simulated via EPyT-Flow 0.17.4.

Net1 is a standard benchmark for water distribution system research. It is intentionally simple — a pressure-driven EPANET simulation with realistic hydraulic behaviour but no demand uncertainty beyond simulation parameters.

**Sensor placement**: 9 pressure sensors (one per junction), 1 flow sensor (pump outlet).

---

## 2. Scenario Generation

| Parameter | Value |
|---|---|
| Seeds | 1–2250 (benchmark) + 1,000,001+ (fresh test) |
| Horizon | 72 hours |
| Classes | 10 (normal, abrupt_leak, incipient_leak, sensor_bias, sensor_drift, sensor_noise, sensor_stuck, pump_disturbance, valve_disturbance, demand_anomaly) |
| Mismatch levels | 0%, 5%, 15% (uniform model-reality parameter offset) |
| Faults per class | 60 scenarios in test split |

Each scenario: a ScenarioSpec defines class, seed, severity, location, mismatch. The hydraulic simulation produces 72h of pressure/flow telemetry + hidden ground truth.

---

## 3. Split Strategy

| Split | Seeds | n | Use |
|---|---|---|---|
| Train | 1–1200 | 1200 | Feature extraction + model training |
| Validation | 1201–1650 | 450 | Temperature scaling (T=0.477) + threshold selection (0.80) + approach selection |
| Test | 1651–2250 | 600 | Final evaluation; never touched during design |
| Fresh test | 1,000,001+ | 600 | Out-of-sample replication |
| Demo | 3090 | 1 | Benchmark-disjoint; manually verified K-way posterior |

**Selection rule frozen before test**: The rule for choosing RF over hybrid was written in spec §10, applied to validation data only, and the test set was not examined until after the selection was final.

---

## 4. Features

43 residual features extracted from 72h telemetry:
- Sensor-level: shift, isolation index, noise ratio, stuck indicator, slope, growth
- For each of 11 junctions + 1 pump, 3-4 features each

Feature extraction does not use ground truth; it uses only the telemetry signal.

---

## 5. Evaluation Metrics

**Classification**:
- Macro-F1 (balanced, 10 classes)
- ECE (expected calibration error, 15-bin equal-width)
- Brier score (10-class, sum-of-squares)
- Abstention rate at threshold (fraction withheld)
- Selective risk (error rate among confident predictions)

**Safety** (hydraulic faults only, n=240 per split):
- Intervention rate (fraction of scenarios where any action taken)
- Resolved rate (fraction where the action was effective per EPANET constraints)
- Harmful rate (isolating wrong pipe / restoring wrong component)
- Constraint violation rate

**Investigation**:
- Among scenarios where truth is in top-2 hypothesis and measurement recommended: fraction resolved by recommended node vs random vs prior

**Localisation** (leak classes only, n=120):
- Physics-based top-1 / top-3 accuracy over 11 candidate pipes
- Post-confirmation top-1 accuracy (confirmed location == true location)

---

## 6. Baselines

| Policy | Description |
|---|---|
| **Engine pipeline** | Full AquaScope pipeline |
| Naive top-1 | Immediately isolate/restore the top diagnosis target |
| Do nothing | No intervention |
| Oracle | Perfect confirmation; intervention always correct |
| Engine (oracle confirmation) | Engine remediation logic with true fault as confirmation |

The oracle and engine-with-oracle-confirmation establish the upper bound on what confirmation evidence quality can achieve.

---

## 7. No Leakage Controls

1. Temperature scaling fitted on validation split, never test
2. Approach selection (RF vs hybrid) decided on validation metrics only
3. Abstention threshold (0.80) selected on validation risk-coverage curve
4. Demo scenario (seed 3090) is > 2250 (benchmark) and > 1,000,001 (fresh test)
5. Package ground truth separated from operator-facing outputs (reveal/ vs operator/ directories)
6. `design_frozen_md5.txt` and `design_frozen_fixes_md5.txt` record the state of spec and fixes before evaluation

---

## 8. Reproducibility Checks

- All section hashes identical between two independent `export_package.py` runs from the same commit
- Root hash differs by design (embeds unique package_id)
- 234/234 tests pass on the reference commit
- `investigation_v2_eval.json` records the commit hash and working tree state at evaluation time

---

## 9. What This Benchmark Does Not Cover

- **Real-network generalisation**: Net1 is synthetic. No field measurements.
- **Demand uncertainty**: Demands are simulation parameters; real networks have stochastic demand.
- **Sensor failure modes**: Faults are parameterised; real sensors fail in ways beyond these categories.
- **Hydraulic transients**: Only steady-state period simulations; no water hammer or transient analysis.
- **Multi-fault scenarios**: Each scenario has at most one active fault.
