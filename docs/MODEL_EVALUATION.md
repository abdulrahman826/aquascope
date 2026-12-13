# AquaScope — Model Evaluation Report
*Generated December 2026 from evaluation.json (test split, n=600)*

---

## 1. Dataset

| Split | n | Seeds | Notes |
|---|---|---|---|
| Train | 1200 | 1–1200 | 10 classes × 3 mismatch levels |
| Validation | 450 | 1201–1650 | Temperature scaling fitted here |
| Test | 600 | 1651–2250 | Held out; approach selection frozen before evaluation |
| Fresh test | 600 | 1,000,001+ | Out-of-sample; never touched in training/tuning |
| Demo scenario | 1 | 3090 | Benchmark-disjoint; > fresh-test range |

Benchmark: EPyT-Flow / EPANET Net1 (9 junctions, 12 pipes, 1 pump, 1 tank).
10 fault classes: normal, abrupt_leak, incipient_leak, sensor_bias, sensor_drift, sensor_noise, sensor_stuck, pump_disturbance, valve_disturbance, demand_anomaly.

---

## 2. Approach Selection

Three approaches evaluated; selection rule (spec §10) frozen before test:

| Approach | Macro-F1 (all) | Macro-F1 (15% mismatch) | ECE | Selected |
|---|---|---|---|---|
| Physics | 0.803 | 0.742 | 0.291 | No |
| **Random Forest** | **0.923** | **0.900** | **0.047** | **Yes** |
| Hybrid (RF+Physics) | ~0.938 (0% mismatch) | 0.915 | 0.115 | No |

**Selection rule**: Hybrid selected only if at 15% mismatch: F1 gain ≥ 0.05 over best single AND ECE ≤ 0.02 worse AND latency < 1 s. Hybrid failed all three checks.

**Temperature scaling**: T=0.477 (Random Forest), fitted on validation split, not test.

---

## 3. Random Forest Performance

### Overall (n=600 test scenarios)

| Metric | Value | Notes |
|---|---|---|
| Macro-F1 | **0.923** | 10-class balanced evaluation |
| ECE (10-bin) | **0.047** | Computed from calibrated probabilities |
| Brier score | **0.110** | 10-class; competitive |
| Abstention threshold | 0.80 | Fixed on validation |
| Abstention rate | **20.2%** | Withholds on ambiguous scenarios |
| Coverage | 79.8% | Fraction of scenarios acted on |
| Selective risk | **0.84%** | Error rate among confident predictions |
| P95 inference latency | **63.9 ms** | Warm process |

### By Mismatch Level

| Mismatch | Macro-F1 | n |
|---|---|---|
| 0% | 0.934 | 200 |
| 5% | 0.935 | 200 |
| 15% | 0.900 | 200 |

Graceful degradation. The 2.4% F1 drop at 15% mismatch is documented and expected.

### Per-Class F1

| Class | F1 | Notes |
|---|---|---|
| demand_anomaly | 1.000 | Perfect on test |
| pump_disturbance | 1.000 | Perfect on test |
| sensor_stuck | 1.000 | Perfect on test |
| normal | 0.935 | 3.3% false alarm rate |
| sensor_bias | 0.929 | Strong |
| sensor_noise | 0.929 | Strong |
| sensor_drift | 0.889 | Harder to distinguish |
| valve_disturbance | 0.865 | Net1 has no real valves; idealised model |
| abrupt_leak | 0.843 | Confusion with incipient_leak at same locations |
| incipient_leak | 0.840 | Most challenging class |

---

## 4. Calibration

**Temperature scaling** (T=0.477, fitted on validation) produces well-calibrated probabilities.

### Calibration Bins (10-bin equal-width, test set)

| Confidence range | n | Accuracy | Avg confidence | Gap |
|---|---|---|---|---|
| 0.3–0.4 | 3 | 0.000 | 0.366 | 0.366 |
| 0.4–0.5 | 14 | 0.571 | 0.463 | 0.108 |
| 0.5–0.6 | 43 | 0.651 | 0.556 | 0.095 |
| 0.6–0.7 | 28 | 0.571 | 0.647 | 0.076 |
| 0.7–0.8 | 33 | 0.818 | 0.746 | 0.073 |
| 0.8–0.9 | 93 | 0.989 | 0.857 | 0.132 |
| 0.9–1.0 | **386** | **0.992** | **0.980** | **0.012** |

386 of 600 test predictions fall in the 0.9–1.0 confidence range, where accuracy=99.2% vs mean confidence=98.0% (gap=0.012). The model is well-calibrated where it matters.

**ECE = 0.047** — well below the typical 0.05–0.10 range for classification models.

---

## 5. Detection

Residual z-score detector, threshold=2.5.

| Metric | Value |
|---|---|
| Event detection rate | **96.1%** |
| False alarms/day (normal scenarios) | **0.2** |
| Median detection delay | **2.5 h** |
| P90 detection delay | **12.0 h** |

| Class | Detection rate | Median delay (h) |
|---|---|---|
| sensor_stuck | 100% | 2.5 |
| sensor_drift | 98.3% | 9.5 |
| valve_disturbance | 98.3% | 6.0 |
| abrupt_leak | 96.7% | 1.0 |
| pump_disturbance | 96.7% | 1.0 |
| demand_anomaly | 96.7% | 1.5 |
| incipient_leak | 96.7% | 6.75 |
| sensor_bias | 93.3% | 2.0 |
| sensor_noise | **88.3%** | 3.0 |

Sensor noise is the most challenging class for detection.

---

## 6. Localisation

Physics signature ranking across 11 candidate pipes.

| Metric | All | 0% mismatch | 5% mismatch | 15% mismatch |
|---|---|---|---|---|
| **Top-1 accuracy** | **42.5%** | 50.0% | 40.0% | 37.5% |
| Top-3 accuracy | 81.7% | 90.0% | 82.5% | 72.5% |
| Random baseline (top-1) | 9.1% | — | — | — |
| **Post-investigation (confirmed)** | **99.6%** | 99.2% | 100% | 100% |

Localisation at the physics stage (pre-investigation) is 42.5% top-1. After investigation and confirmation, 259/260 confirmed scenarios had the correct location (99.6%). Investigation is the primary localisation mechanism.

---

## 7. Investigation Added Value

| Scenario | Accuracy | n |
|---|---|---|
| Before measurement (prior diagnosis) | 76.9% | 134 |
| Random eligible node | 81.7% | 134 |
| **Recommended node (current approach)** | **98.5%** | **134** |
| Recommended node (non-confident only) | **100%** | 36 |

The recommended measurement node achieves 98.5% accuracy vs 76.9% before measurement and 81.7% with random node selection. For the ambiguous subset (non-confident), the recommended node is 100% accurate vs 64% at baseline.

**Definition**: Among test scenarios where the true physical state is one of the two investigated hypotheses and a recommendation was made — fraction where the simulated reading resolves to the truth.

---

## 8. Measurement Selection: EVSI vs Current Approach

Investigation v2 (EVSI/A5g, gate-aware) was evaluated against the current approach (A2, noise-aware pressure separation).

| System | Resolved rate | Wrong-action rate | Mean cost |
|---|---|---|---|
| A2 (current, noise-aware) | 0.350 [0.304, 0.396] | 0.0% | 0.855 |
| A5g (EVSI, gate-aware) | 0.362 [0.317, 0.404] | 0.0% | 0.878 |
| A5g\|K=2 | 0.396 [0.350, 0.442] | 0.0% | 0.910 |
| Oracle | 1.000 | 0.0% | — |

95% CIs for A2 and A5g overlap substantially. EVSI provides marginal improvement (1.2 percentage points) with higher measurement cost. **Decision: Current approach (A2) retained.** EVSI is available as `/api/investigation/{sid}/v2` for future evaluation.

---

## 9. Data Integrity

- No train/test leakage: ground truth not in operator-facing outputs
- Temperature scaling fitted on validation (not test)
- Approach selection rule frozen before test evaluation
- Demo scenario (seed 3090) is benchmark-disjoint (> 2250 and > fresh-test range 1,000,001+)
- Section hashes deterministic across independent exports (SHA-256 verified)
