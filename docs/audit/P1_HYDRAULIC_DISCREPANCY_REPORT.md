> **CORRECTED (2026-12-15)**: the root cause below ("AbruptLeakage active from t=0") is wrong. A 1 µm leak gives the identical pre-onset deviation; the cause is that EPyT-Flow's pipe split gives both halves the full pipe length (and applies model mismatch after the split). See [`P1_HYDRAULIC_ROOT_CAUSE.md`](P1_HYDRAULIC_ROOT_CAUSE.md) for the evidence, the fix (hydraulic model `aquascope-hyd-2`) and its benchmark impact. The diagnostic-baseline finding (nominal = fault-free run at mismatch 0) stands.

# P1 Hydraulic Discrepancy Root-Cause Report

**Date:** 2026-12-14
**Scenario:** abrupt_leak, pipe 31, severity 0.11, seed 3090, mismatch 0.0
**Script:** `backend/scripts/compare_hydraulics.py`

## Executive Summary

EPyT-Flow's `AbruptLeakage` with `start_time=144000s` activates from the **very first timestep** (t=0), not from `start_time`. As a result the fault-injected run (B) diverges from the fault-free run (A) immediately, while the fault-free run (A) is byte-for-byte identical to the nominal diagnostic twin (N) — confirming the diagnosis pipeline's baseline is correct.

## Comparisons

### Run A vs Run B: fault-free (matched params) vs fault-injected

```
--- GLOBAL SUMMARY
  max |A-B| before fault start : 0.453926 m  (fault_free_same_params vs fault_injected_same_params)
  max |A-N| before fault start : 0.000000 m  (fault_free_same_params vs nominal_diagnostic_twin)

  FIRST A vs B divergence: t=0s  step=0  junction=10  diff=-0.009071m
  A vs N: NO DIVERGENCE before fault start

--- JUNCTION TABLE (pre-fault only)
  junction     maxAB_m    meanAB_m     maxAN_m    meanAN_m
        10      0.0109      0.0045      0.0000      0.0000
        11      0.0124      0.0050      0.0000      0.0000
        12      0.0085      0.0032      0.0000      0.0000
        13      0.0077      0.0043      0.0000      0.0000
        21      0.0509      0.0208      0.0000      0.0000
        22      0.0094      0.0058      0.0000      0.0000
        23      0.0089      0.0054      0.0000      0.0000
        31      0.2028      0.1293      0.0000      0.0000
        32      0.4539      0.2528      0.0000      0.0000
```

**Finding:** Run B diverges from Run A from t=0 (step 0, junction 10, diff=−0.009071 m). The maximum pre-fault divergence is 0.4539 m at junction 32.

**Root cause:** EPyT-Flow's `AbruptLeakage` with `start_time=N` does not defer the leak to time N. The leak affects hydraulics from the first simulation timestep. This is an EPyT-Flow / EPANET event-scheduling behaviour: the leakage node exists in the network from t=0, changing the hydraulic steady state throughout the run. This is **not** a bug in AquaScope — it reflects how EPyT-Flow implements leakage events.

### Run A vs Run N: fault-free (matched params) vs nominal diagnostic twin

```
--- JUNCTION TABLE (pre-fault only)
  junction     maxAB_m    meanAB_m     maxAN_m    meanAN_m
        10      0.0109      0.0045      0.0000      0.0000
        ...
        32      0.4539      0.2528      0.0000      0.0000
  (all maxAN_m = 0.0000, all meanAN_m = 0.0000)
```

**Finding:** Run A (fault-free, matched params) is **identical** to nominal() — every junction, every timestep, `max |A-N| = 0.000000 m`.

**Root cause:** When `mismatch=0.0`, both Run A and nominal() call `hydraulic_run([], 0.0)` with no events and no demand mismatch. The diagnostic baseline is exactly accurate for no-mismatch scenarios.

## Sensor-Level Differences

```
--- SENSOR TABLE (pre-fault only)
    sensor     maxAB_m    meanAB_m     maxAN_m    meanAN_m
        11      0.0124      0.0050      0.0000      0.0000
        13      0.0077      0.0043      0.0000      0.0000
        22      0.0094      0.0058      0.0000      0.0000
        31      0.2028      0.1293      0.0000      0.0000
```

Sensor 31 (at the leak pipe) shows the largest pre-fault A-B difference: max 0.2028 m, mean 0.1293 m. All A-N sensor differences are 0.0000 m.

## Pre-Fault Diagnosis Residuals

```
Status: AMBIGUOUS_DIAGNOSIS
Top hypothesis: abrupt_leak  probability=0.6877
Pre-fault steps: 80 (out of 145)
  sensor 11: pre-fault max residual = 0.3200 m  mean = 0.0435 m
  sensor 13: pre-fault max residual = 0.3030 m  mean = 0.0399 m
  sensor 22: pre-fault max residual = 0.2960 m  mean = 0.0574 m
  sensor 31: pre-fault max residual = 0.4650 m  mean = 0.0501 m
Fault start time: 144000 s
```

**Conclusion:** The pre-fault residuals are non-zero (up to 0.465 m at sensor 31). These residuals arise entirely because the fault-injected scenario run (B) has the leak physically present in EPANET from t=0, while the nominal diagnostic twin (N = Run A) does not. The diagnosis pipeline is operating correctly against its own baseline — the residuals it sees before `fault_start_time` are real hydraulic differences caused by EPyT-Flow's event scheduling, not pipeline errors.

## Impact on Diagnosis

Since `nominal() = Run A` when `mismatch=0.0`, the diagnosis pipeline uses the correct fault-free baseline. The residuals it computes before `fault_start_time` are non-zero because:

1. The leak is physically present in the EPANET network from t=0 (EPyT-Flow behaviour).
2. The diagnosis is comparing the leaking scenario to a truly fault-free baseline.
3. This means the pipeline can observe weak anomaly signals even before `fault_start_time=144000s`.

Consequences:
- (a) Pre-fault residuals up to ~0.47 m exist — the diagnosis sees these and counts them as anomaly evidence.
- (b) This is an inherent property of EPyT-Flow's leakage event scheduling, not a pipeline defect.
- (c) The diagnosis pipeline is NOT broken. `AMBIGUOUS_DIAGNOSIS` with top hypothesis `abrupt_leak` at p=0.688 is a reasonable outcome.
- (d) The originally reported "22 m at junction 10, 10 m at a sensor" discrepancy is **not reproduced** here. The actual A-B differences at junction 10 are ≤0.011 m; at sensor 31 (worst sensor) ≤0.203 m. Those larger values, if real, likely came from a mismatch>0 scenario or a different comparison (e.g. 3D model vs Main).

## Fault Activation Verification

- `spec.start_time` = 144000 s (40 hours)
- `sc["ground_truth"]["start_time"]` = 144000 s — matches spec
- EPyT-Flow nonetheless places the leakage node in the network from t=0, so the hydraulic effect is present for all 80 pre-fault timesteps

## Verdict

**VERIFIED: cause identified** — EPyT-Flow `AbruptLeakage` events affect hydraulics from t=0 regardless of `start_time`. The diagnosis pipeline is operating correctly given this upstream behaviour.

## Recommendations

1. Document this EPyT-Flow behaviour in scenario documentation so future engineers are not surprised by pre-fault residuals.
2. The diagnosis pipeline is **not** affected adversely when `mismatch=0.0` (nominal = fault-free baseline); no code change needed.
3. For `mismatch>0` scenarios the diagnostic baseline (nominal) diverges from the actual scenario — this is known and by design.
4. Do **not** modify the diagnosis algorithm — the discrepancy is inherent to the simulation model.
5. If pre-fault clean-window guarantees are required for benchmarking, consider trimming the first N timesteps before computing metrics, or filing an upstream EPyT-Flow issue about `start_time` scheduling.
