# AquaScope City — benchmark results

**Scope.** Synthetic benchmark: EPANET/EPyT-Flow simulation of `aquascope-city-v1`, evaluated on **held-out simulated scenarios with held-out
leak pipes, sensor ids and local-demand junctions**. Not a real-world/field validation; no utility data was used. Net1 is a separate,
untouched benchmark and is not mixed in. Source of every number: `backend/data/city/evaluation_test.json` (written by
`python -m aquascope.city.evaluate --split test`, run **once** after all fitting on the validation split; `evaluation_val.json` holds the
development numbers). Fusion parameters (`fusion.json`) are identical before and after the second validation run.

## Data
| | train | validation | test |
|---|---|---|---|
| scenarios | 2160 | 540 | **720** |
| normal / leak / sensor / pump / demand | 180/360/720/360/540 | 45/90/180/90/135 | 60/120/240/120/180 |
| unique leak pipes | 60 | 15 | **20** |
| unique sensor-fault locations | 15 | 3 | 6 |
| pump / demand scenarios | 360 / 540 | 90 / 135 | 120 / 180 |

Pipes shared between test and train: 0 · scenario seeds shared train↔test: 0. 3 model-mismatch levels (0/5/10 %) are balanced in every split.

## Acceptance criteria (held-out test)
| Criterion | Result | Target |
|---|---|---|
| Fault-type accuracy, 4 families (fused diagnosis, given a fault) | **660 / 660 = 100.0 %** (macro-F1 1.000, ECE 0.004) | ≥ 85 % |
| 5 families incl. normal | 99.7 % | — |
| Leak localisation within two nodes (physics ranking used by the diagnosis) | **109 / 120 = 90.8 %** (denominator = the 120 leak test scenarios; random guess ≈ 24.3 %) | ≥ 70 % |
| Independent held-out scenarios | 720 (120 leak scenarios over 20 unseen pipes) | ≥ 50 |

Read these with care: 100 % is a synthetic result — noise is Gaussian, model mismatch ≤ 10 %, faults are simulated by the same engine that built the
physics library; the family differences (hydraulic vs. measurement-only) are large. It says the pipeline separates the four families on this
simulator; it does not predict field accuracy.

## Where it is weaker (same test split)
* 12-class subtype, fused: accuracy 91.7 %, macro-F1 0.917, ECE 0.017, Brier 0.123. Weakest classes: `pump_outage` F1 0.729 and `pump_degraded` F1 0.738
  (confused with each other), `sensor_drift` 0.880. Strongest: `demand_decrease` 1.000, `sensor_dropout` 0.992.
* Exact leak pipe: Top-1 35/120 = 29.2 %, Top-3 72/120 = 60.0 %, within one hop 84.2 %, mean error 0.72 hops, worst 6 hops.
* Local-demand junction (exact id, physics): 20/60 = 33 %. Sensor-fault id: 179/240 = 74.6 %. Pump id and demand zone: 100 %.
* Fused abstention never triggered on test (0 % at the validated family threshold 0.30); 12-class wrong-when-confident 8.3 % (pump subtypes).
* Physics alone is a poor classifier (4-family 73.3 %, ECE 0.37) but the best localiser; the RF (97.4 %) and GNN+GRU (99.2 %) carry classification.

## Model comparison (test)
| Approach | 12-class acc | macro-F1 | 4-family acc | ECE (12-class) | leak ≤2 hops |
|---|---|---|---|---|---|
| Physics | 64.7 % | 0.619 | 73.3 % | 0.371 | **90.8 %** (109/120) |
| Random Forest | 87.5 % | 0.875 | 97.4 % | 0.013 | — |
| Hybrid stacker | 88.7 % | 0.888 | 98.2 % | 0.018 | — |
| GNN + GRU | 80.1 % | 0.801 | 99.2 % | 0.021 | 84.2 % (101/120) |
| GNN only (ablation) | 55.8 % | 0.529 | 89.1 % | 0.035 | 84.2 % |
| GRU only (ablation) | 77.9 % | 0.774 | 99.5 % | 0.022 | 49.2 % |
| **Fused (physics × RF × GNN+GRU)** | **91.7 %** | **0.917** | **100.0 %** | 0.017 | (physics) |
| Physics × GNN+GRU location product | — | — | — | — | 86.7 % (104/120) — tested, **not used** |

Removing either the spatial (GNN) or temporal (GRU) part hurts the 12-class result (macro-F1 0.529 / 0.774 vs 0.801).

## Why the diagnosis ranks leaks with physics only
On the validation split the product physics × GNN+GRU located leaks worse than physics alone (within-2: 0.900 vs 0.944; Top-3 0.333 vs 0.533), so the
choice was made on validation. The GNN+GRU pipe distribution is shown as a second opinion and raises the *ambiguous* flag when its best pipe is >2 hops
from the physics pick. A post-hoc probe (diagnostic only, nothing changed afterwards) found that the GNN location head puts its top-1 on a pipe that
was a leak location in training for 97.5 % of test leaks and never on the true (unseen) pipe: it recognises the neighbourhood (84 % within two hops) but
memorised training pipes, because node static features identify nodes. Held-out *pipe* generalisation is therefore a known weakness of that head.

## Detection, latency, robustness (test)
* Fault-vs-normal AUROC: fused 1.000, RF 1.000, physics 0.996, GNN+GRU 0.961 (its anomaly head 0.970). Causal online detector (`detector.json`, threshold fitted on
  validation normals for ≤ 0.25 false alarms/day): validation detection 92.5 %, median delay 0.75 h, 0.19 false alarms/day. It was fitted on validation only and **not evaluated on test**.
* Latency on CPU (this laptop, 30 scenarios): full diagnosis with GNN+GRU and occlusion evidence p50 272 ms / p95 327 ms; classical-only p50 82 ms.
  Process memory ≈ 612 MB RSS. No GPU used.
* Family accuracy when k of 24 sensors are randomly blanked (240 faults each): 0 → 100 %, 2 → 100 %, 4 → 99.6 %, 8 → 97.9 % (fused); RF alone falls to 52.1 % at 8 missing.
* Not evaluated: how often the experts disagree on test, accuracy conditional on the uncertainty state, behaviour under sensor noise above the simulated level,
  other networks, time-varying mismatch, real data.
