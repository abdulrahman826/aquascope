> **SUPERSEDED (2026-12-15)** by [`docs/integration/AQUASCOPE_CONTRACT_2.0.md`](integration/AQUASCOPE_CONTRACT_2.0.md), the single authoritative integration specification, implemented in Main (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D. Kept unchanged below for the record; do not implement against it.

# AquaScope Package Contract — Schema Version 1.1.0

**Status:** DRAFT — awaiting 3D developer approval
**Date:** 2026-12-14
**Exporter:** `backend/scripts/export_package.py` (EXPORTER_VERSION 1.1.0)

> **Implementation note:** Fields marked ~~REMOVED~~ reflect the post-truth-separation target state.
> They exist in packages exported before the P2 fixes (Tasks 4–5 of the blocker resolution).
> Once those fixes land, all new exports will match this contract exactly.

---

## Overview

A package is a directory with the following layout:

```
<package_id>/
    manifest.json
    operator/
        network.json
        telemetry.json
        diagnosis.json
        investigation.json
        measurement.json          (null content if no measurement was taken)
        confirmation.json
        plan.json
        counterfactual.json
    reveal/
        ground_truth.json
        verification.json
```

`operator/` files are available to the operator before they submit their decision.
`reveal/` files are locked until after the operator decision is submitted.
3D must NOT read `reveal/` before the decision gate is passed.

---

## manifest.json

| Field | Type | Description | Privileged? |
|-------|------|-------------|-------------|
| `schema_version` | string | "1.1.0" | No |
| `exporter_version` | string | "1.1.0" | No |
| `source_commit` | string | git SHA of Main at export time | No |
| `scenario_id` | string | Opaque scenario identifier (hash-based) | No |
| `package_id` | string | 12-char hex UUID | No |
| `session_id` | string \| null | Optional session grouping identifier | No |
| `spec.seed` | int | PRNG seed for reproducibility | No |
| `spec.mismatch` | float | Model-mismatch level (0–0.3) | No |
| ~~`spec.pressure_noise`~~ | ~~float~~ | ~~Not present in v1.1.0~~ | — |
| ~~`spec.start_time`~~ | ~~int~~ | ~~Not present in v1.1.0~~ | — |
| ~~`spec.event_class`~~ | ~~string~~ | ~~REMOVED — ground truth~~ | YES |
| ~~`spec.location`~~ | ~~string~~ | ~~REMOVED — ground truth~~ | YES |
| ~~`spec.severity`~~ | ~~float~~ | ~~REMOVED — ground truth~~ | YES |
| `model_hash` | string | SHA-256 of models.joblib | No |
| `physics_params_hash` | string | SHA-256 of physics params | No |
| `measure_node_used` | string \| null | Junction used for field measurement | No |
| `root_hash` | string | Deterministic integrity hash | No |
| `sections` | object | Per-file SHA-256 hashes | No |
| `limitations` | array[string] | Disclaimers | No |
| `generated_at` | string | ISO timestamp (volatile, excluded from root_hash) | No |
| `generation_latency_s` | float | Volatile | No |
| `stage_latency_s` | object | Per-stage timing | No |

---

## operator/network.json

| Field | Type | Description |
|-------|------|-------------|
| `network_id` | string | "Net1" |
| `nodes` | array[object] | Each: `{id, type, elevation_m, pressure_sensor, x, y}` — types: "junction", "reservoir", "tank" |
| `links` | array[object] | Each: `{id, type, from, to, length_m, diameter_mm, flow_sensor}` — types: "pipe", "pump" |
| `sensors.pressure` | array[string] | Junction IDs with pressure sensors: ["11", "13", "22", "31"] |
| `sensors.flow` | array[string] | Link IDs with flow sensors: ["9", "110"] |
| `units` | object | `{pressure: "m", flow: "L/s", length: "m"}` |

---

## operator/telemetry.json

| Field | Type | Description |
|-------|------|-------------|
| `scenario_id` | string | Opaque |
| `telemetry.time` | array[int] | Timestamps (seconds) |
| `telemetry.pressure` | object | `{sensor_id: array[float]}` — 4 sensors (11, 13, 22, 31), metres |
| `telemetry.flow` | object | `{sensor_id: array[float]}` — 2 sensors (9, 110), L/s |
| `units.pressure` | "m" | Metres of head |
| `units.flow` | "L/s" | Litres per second |
| `nominal_model.pressure` | object | `{sensor_id: array[float]}` — expected values |
| `nominal_model.flow` | object | `{sensor_id: array[float]}` |
| `reference_period_s` | array[int, int] | `[0, N]` — steady-state reference window |
| ~~`all_junction_pressures_m`~~ | ~~object~~ | ~~REMOVED — hidden EPANET state~~ |

**Sampling:** 30-minute steps (1800 s). Duration: 72 hours. Time array length: 145 entries.

---

## operator/diagnosis.json

| Field | Type | Description |
|-------|------|-------------|
| `scenario_id` | string | |
| `approach` | string | "random_forest" \| "hybrid" \| "physics" |
| `approach_selection` | object | Metadata on how approach was chosen |
| `all_approaches` | object | Results from all approaches (for transparency) |
| `status` | string | "CONFIDENT" \| "AMBIGUOUS_DIAGNOSIS" \| "INSUFFICIENT_EVIDENCE" |
| `reason` | string | Human-readable explanation |
| `threshold` | float | Abstention threshold used |
| `probability_type` | string | Calibration method label |
| `hypotheses` | array[object] | Top 5 hypotheses (see below) |
| `hypotheses[n].event_class` | string | Diagnosed class (not ground truth) |
| `hypotheses[n].label` | string | Human-readable label |
| `hypotheses[n].family` | string | "leak" \| "sensor" \| "operational" \| "demand" \| "normal" |
| `hypotheses[n].probability` | float | Calibrated probability |
| `hypotheses[n].candidate_locations` | array[string] | Top-3 pipe/node candidates |
| `hypotheses[n].supporting_evidence` | array[string] | |
| `hypotheses[n].contradicting_evidence` | array[string] | |
| `residuals.time` | array[int] | |
| `residuals.pressure` | object | `{sensor_id: array[float]}` |
| `detection.alarm` | bool | |
| `detection.first_alarm_time` | int \| null | |
| `features` | object | Feature vector used for classification |
| `physics` | object | Physics-based hypothesis scores |
| `disclaimer` | string | Operational disclaimer |
| `latency_ms` | float | Diagnosis computation time |

---

## operator/investigation.json

| Field | Type | Description |
|-------|------|-------------|
| `scenario_id` | string | Opaque |
| `approach` | string | Classifier approach used |
| `method` | string | Node selection method |
| `recommended_node` | string \| null | Junction to measure (or null if no informative location) |
| `candidates` | array[object] | Ranked candidate nodes; each: `{node, separation, difference_m, predicted_h1_m, predicted_h2_m, uncertainty_m, p_correct_single_reading, monitored}` |
| `hypotheses` | array[object] | Hypothesis pair being discriminated |
| `diagnosis_status` | string | From diagnosis |
| `explanation` | string | Human-readable rationale |
| `gauge_noise_std_m` | float | Assumed gauge noise std (m) |
| `measurement_window` | array[int, int] | Time window for predicted heads |
| `min_separation` | float | Minimum KL-divergence threshold |
| `limitations` | array[string] | Disclaimers |

---

## operator/measurement.json

`null` if no measurement was taken.

| Field | Type | Description |
|-------|------|-------------|
| `node` | string | Junction measured |
| `reading_m` | float | Simulated field measurement (metres) |
| `predicted_h1_m` | float | Predicted head under hypothesis 1 |
| `predicted_h2_m` | float | Predicted head under hypothesis 2 |
| `z_scores` | array[float] | Z-scores relative to each hypothesis |
| `consistent_with_a_hypothesis` | bool | Whether reading discriminates hypotheses |
| `posterior` | array[object] | Each: `{description, probability}` — updated probabilities over top hypotheses |
| `resolved_to` | string \| null | Resolved hypothesis label |
| `resolved_event_class` | string \| null | Resolved fault class |
| `resolved_location` | string \| null | Resolved fault location |
| `note` | string | Methodology note |
| `warning` | string \| null | Any warning (e.g. ambiguous reading) |

---

## operator/confirmation.json

| Field | Type | Description |
|-------|------|-------------|
| `status` | string | "CONFIRMED_BY_INVESTIGATION" \| "CONFIRMED_BY_DIAGNOSIS" \| "INSUFFICIENT_EVIDENCE" \| "CONFLICTING_EVIDENCE" \| "NO_FAULT_CONFIRMED" |
| `event_class` | string \| null | Confirmed fault class |
| `label` | string | Human-readable fault label |
| `location` | string \| null | Confirmed location (pipe or node); null when status is "INSUFFICIENT_EVIDENCE" |
| `alternative_locations` | array[string] | Other plausible locations |
| `probability` | float | Confidence |
| `source` | string | "investigation" \| "diagnosis" |
| `route` | string | Decision path description |
| `reason` | string | Human-readable explanation |
| `diagnosis_status` | string | Upstream diagnosis status |
| `evidence` | array[string] | Supporting evidence strings |
| `parameters` | object | Fault-class-specific parameters (e.g. `{diameter_m}`) |
| `hydraulic_interventions_unlocked` | bool | Whether hydraulic interventions are permitted |
| `scenario_id` | string | |

---

## operator/plan.json

| Field | Type | Description |
|-------|------|-------------|
| `scenario_id` | string | |
| `recommendation` | object | `{id, kind, target, reason, verdict}` — top recommended action |
| `recommendation.kind` | string | "isolate_pipe" \| "adjust_pump" \| "replace_sensor" \| "monitor" \| "no_action" |
| `recommendation.target` | string \| null | Pipe or node id |
| `recommendation.reason` | string | Rationale for selection |
| `recommendation.verdict` | string | Simulation outcome label |
| `ranked` | array[object] | All interventions ranked by predicted benefit |
| `candidates` | array[object] | Full candidate list including screened-out options |
| `confirmation` | object | Snapshot of confirmation used to generate plan |
| `hypothesis_fault` | object | Fault hypothesis used for simulation |
| `benefit_threshold` | float | Minimum benefit threshold for recommendation |
| `execution_status` | string | Execution readiness label |
| `preview_only` | bool | Whether this is a preview (before investigation completes) |
| `notes` | array[string] | Additional notes |
| `disclaimer` | string | Operational disclaimer |
| `explanation` | string | Human-readable plan rationale |

---

## operator/counterfactual.json

| Field | Type | Description |
|-------|------|-------------|
| `description` | string | Explanation of ablation comparison |
| `investigation_step_taken` | bool | Whether investigation was performed |
| `act_now_path` | object | What would have happened without investigation (confirmation + recommendation) |
| `act_now_path.confirmation_status` | string | Confirmation status without investigation |
| `act_now_path.hydraulic_interventions_unlocked` | bool | Whether interventions would have been unlocked |
| `act_now_path.naive_top1_would_isolate` | string \| null | Pipe the naive path would isolate |
| `act_now_path.recommendation` | string | Recommendation without investigation |
| `act_now_path.note` | string | Explanation of act-now outcome |
| `investigation_first_path` | object | Actual path taken |
| `investigation_first_path.confirmation_status` | string | |
| `investigation_first_path.hydraulic_interventions_unlocked` | bool | |
| `investigation_first_path.recommendation_kind` | string | |
| `investigation_first_path.recommendation_target` | string \| null | |
| `investigation_first_path.note` | string | |
| `divergence` | object | `{confirmation_changed, hydraulic_unlock_changed, investigation_added_value, summary}` |
| `limitations` | array[string] | Disclaimers |
| `generated_at` | string | ISO timestamp |

---

## reveal/ground_truth.json

| Field | Type | Description |
|-------|------|-------------|
| `event_class` | string | True injected fault class |
| `family` | string | Fault family |
| `location` | string | True pipe or node |
| `start_time` | int | Fault activation time (s) |
| `severity` | float | Injected severity (0–1) |
| `physical_parameters` | object | Fault-class-specific params (e.g. `diameter_m`, `shift_m`) |

---

## reveal/verification.json

| Field | Type | Description |
|-------|------|-------------|
| `scenario_id` | string | |
| `action` | object | `{kind, target}` — the intervention that was applied |
| `applicable` | bool | Whether the intervention was applicable |
| `actual_verdict` | string | Simulation constraint pass/fail label |
| `before` | object | Pre-intervention hydraulic state at affected nodes |
| `after` | object | Post-intervention hydraulic state |
| `after_without_intervention` | object | Counterfactual post state (no action) |
| `predicted_vs_actual_after` | object | Comparison of EPANET prediction vs simulated outcome |
| `diagnosis_matched_truth` | bool | Whether the confirmed event_class matched ground truth |
| `true_fault` | object | Ground truth fault summary |
| `leak_stopped` | bool \| null | Whether leak flow was eliminated |
| `actual_leak_volume_avoided_m3` | float \| null | Leak volume saved |
| `predicted_leak_volume_avoided_m3` | float \| null | Predicted leak volume saved |
| `actual_passed_constraints` | bool | Whether simulation constraints passed |
| `predicted_passed_constraints` | bool | Whether predicted constraints passed |
| `constraint_prediction_miss` | bool | Whether prediction disagreed with actual |
| `mechanism_benefit` | object | Fault-class-specific benefit metrics |
| `mismatch` | float | Model-mismatch level used |
| `series` | object | Time-series of key hydraulic quantities before/after |
| `warnings` | array[string] | Any warnings |
| `disclaimer` | string | Operational disclaimer |
| `label` | string | Human-readable verdict label |

---

## Units Summary

| Quantity | Unit |
|----------|------|
| Pressure | m (metres of head) |
| Flow | L/s |
| Time | s (seconds from simulation start) |
| Elevation | m |
| Pipe length | m |
| Pipe diameter | mm (network.json links) |
| Demand | m³/h |

---

## Missing Values

- `measurement.json` is `null` (file contains the JSON literal `null`) when no measurement was taken.
- `recommended_node` in `investigation.json` is `null` when no informative measurement location was found.
- `location` in `confirmation.json` is `null` when status is "INSUFFICIENT_EVIDENCE".
- `counterfactual.json` is absent from packages exported before the counterfactual stage was added.

---

## Sampling Interval and Duration

- Hydraulic time step: 3600 s (1 hour)
- Reporting time step: 1800 s (30 minutes)
- Total simulation duration: 259200 s (72 hours)
- Time array: 145 entries (0 to 259200 inclusive)
- Fault activation: between 108000 s (30 h) and 158400 s (44 h), aligned to 1800-s steps

---

## Fault Events (Observable)

Operators receive fault indicators only through sensor readings and diagnosis output.
The list of supported fault classes (10 total) is public:

```
normal, abrupt_leak, incipient_leak, sensor_bias, sensor_drift,
sensor_noise, sensor_stuck, pump_disturbance, valve_disturbance, demand_anomaly
```

Fault location is NOT disclosed before investigation — only `candidate_locations` from diagnosis.

---

## Privileged Data Boundaries

| Data | Boundary | Access |
|------|----------|--------|
| `reveal/ground_truth.json` | Privileged | After decision gate only |
| `reveal/verification.json` | Privileged | After intervention only |
| `manifest.spec.event_class/location/severity` | REMOVED from operator manifest | Never operator-accessible |
| `all_junction_pressures_m` | Privileged | `/api/privileged/hidden_state/{sid}` only |

---

## Schema Change Protocol

Changes to operator/ section structure require a schema_version bump.
Changes to reveal/ section or privileged data do not require a bump.
Main must not silently change schema 1.1.0 — propose version 1.2.0 with change log.
