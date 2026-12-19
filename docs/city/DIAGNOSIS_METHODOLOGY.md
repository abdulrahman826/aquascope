# AquaScope City — diagnosis methodology (R2)

Status: **Implemented** unless stated. All evidence is synthetic (see `BENCHMARK_RESULTS.md` for what was measured).

## 1. Inputs and the monitoring window
A diagnosis reads telemetry (16 pressure + 8 flow sensors, 15-minute samples, `null` = missing) **up to a sample `end`**; nothing at or after
`end` is read (test `test_features_never_read_samples_at_or_after_the_diagnosis_end`). `end` lies between 216 (hour 54) and 288 (hour 72)
and is drawn per benchmark scenario, so the live dashboard (which diagnoses mid-incident) is validated the same way as the benchmark.
Day 1 is the fault-free reference; the last 24 h are the evaluation window, the 24 h before it a control window.
Residuals are computed against the City digital twin (the same EPANET model, nominal demand), day-matched so the demand pattern cancels.

## 2. Experts (kept side by side; none was removed)
| Expert | What it is | Status |
|---|---|---|
| Physics | signature-fit library: 187 hypotheses (103 leak pipes, pump outage/degraded ×2, demand ×3 zones ×2, local demand ×74 junctions) simulated on the twin; a vectorised least-squares fit scores each; parameters tuned on validation | Implemented |
| Random Forest | 300 trees, balanced, ~170 residual features (missing fraction is a feature; missing is never filled) | Implemented |
| Hybrid | logistic stacker over log RF out-of-fold probabilities and log physics scores | Implemented |
| GNN + GRU | typed graph of 79 vertices (74 junctions, 2 reservoirs, 3 tanks) and 108 links; per hour 4 dynamic channels (asinh pressure residual, observed flag, asinh flow residual summed at link endpoints, flow observed flag) + static channels (elevation, demand, vertex kind, zone, sensor flags); 2 dense GCN layers per time step (residual) → GRU over 48 hourly steps; heads: 12-class logits, fault/normal anomaly logit, per-pipe leak softmax over 103 pipes (shared weights). CPU only (~30k parameters). | Implemented; validated on the held-out split (see results) |
| GNN only / GRU only | ablations of the above | Implemented |

Training: scenario-level splits (train 2160 / val 540 / test 720, 3 model-mismatch levels), held-out **leak pipes, sensor ids and local-demand
junctions are disjoint across splits**, seed 7, AdamW + OneCycle, CE + 0.5·BCE + 1.0·location CE, checkpoint chosen by validation macro-F1.
Test data is never used to fit, tune or select anything (test is evaluated once).

## 3. Confidence (not arbitrary percentages)
1. Each expert's output is temperature-scaled on the validation split (physics, RF, hybrid, GNN+GRU each have their own T).
2. Experts are combined as a **product of experts** (geometric mean of the calibrated probabilities, then one fusion temperature fitted on validation).
3. The displayed confidence is the fused **family** probability. Abstention threshold: the lowest value at which accepted validation
   decisions are wrong ≤ 2% of the time (`fusion.json`).
4. **Disagreement is not folded into the percentage.** It is a separate uncertainty state (`confident | models_disagree | low_confidence |
   insufficient_data`) so a high percentage with disagreeing experts is shown as such; the per-expert answers are returned in `models`.
5. Decisions: `ACT_NOW` (confident, experts agree, location resolved), `INVESTIGATE`, `ABSTAIN`, `NO_ACTION` (normal). Every
   recommendation carries `operator_confirmation_required: true`. **No model executes anything.**

## 4. Location and the pipe 112 vs 21 lesson
Leak location = the **physics posterior only** (corrected 2026-12-19: the GNN+GRU pipe distribution is shown as a second opinion, `gnn_gru_top` / `gnn_gru_agrees`, and is not multiplied in; see `diagnosis.location_candidates` and `evaluate.py`). If any candidate within **two hops** of the top pipe holds >30% of the top score,
or the top probability is <50%, the location is reported **ambiguous** and the action becomes `INVESTIGATE`
(`location_is_ambiguous`, regression test `test_pipe_ambiguity_regression_adjacent_pipes_are_not_called_certain`).
The Net1 fix (complete-family K-way check, `docs/audit/PIPE_112_CONFIRMATION_FIX.md`) is unchanged and still covered by
`test_pipe112_regression.py`.

**Localisation metric.** Distance between the predicted and true pipe = the fewest EPANET-graph hops between any endpoint of one and any
endpoint of the other (0 = same pipe or sharing a junction). "Within two nodes" = ≤ 2 hops. The denominator is the number of **leak** test
scenarios only; numerator, denominator and percentage are reported with Top-1/Top-3 exact match, mean hop error and the random baseline.
Pump, sensor and demand locations are reported separately (exact id).

## 5. Evidence
Each item carries `kind`, human text, value, unit and a `source` (`features.<name>`, `physics.fit.<hypothesis>`,
`gnn_gru.occlusion.<sensor>` …) so it can be traced to the input that produced it. GNN evidence = how much the predicted class probability
falls when one sensor is blanked to missing (occlusion), not an attention story.

## 6. Not implemented / limits
No real field data was used; no field accuracy is claimed. There is no administrator API role. The GNN+GRU never bypasses the gates above.
