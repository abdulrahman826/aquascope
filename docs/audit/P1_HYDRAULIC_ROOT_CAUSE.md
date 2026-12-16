# P1 hydraulic discrepancy: the real root cause, the fix and its impact

**Date:** 2026-12-15. **Supersedes** the conclusion of `P1_HYDRAULIC_DISCREPANCY_REPORT.md`. That report found that leak
scenarios differ from the fault-free network before the leak starts. It attributed this to "AbruptLeakage is active from
t=0". That attribution is wrong. The diagnostic-baseline finding in that report (nominal = fault-free run at mismatch 0)
was correct.

## 1. What was reproduced

Fault-free run A versus leak run B, same parameters, leak start 144 000 s, legacy code:

| Pipe | Mismatch | Max \|A−B\| before onset |
| ---- | -------- | ------------------------ |
| 31   | 0        | 0.454 m (junction 32)    |
| 121  | 0        | 2.41 m                   |
| 10   | 0        | 21.4 m                   |
| 31   | 0.15     | 13.1 m                   |

The P1 figure for pipe 31 (0.4539 m) reproduces exactly. The 3D team's G3 observations (~2.4 m on pipe 121, ~10 m at
sensor 11 on pipe 10) also reproduce.

## 2. Root cause 1: the leak split doubles the pipe length

Two experiments:

- **The leak is not active before onset.** A leak of diameter **1 µm** gives the **identical** pre-onset deviation
  (0.4539 m), so the deviation does not come from leak outflow. Reading EPyT-Flow 0.17.4 confirms it: the emitter
  coefficient is set to 0 in `Leakage.init` and applied only for `start_time ≤ t < end_time`
  (`SystemEvent.step`). The leak itself does start at `start_time`.
- **The split changes the network.** `epanet_plus 0.3.2`'s `split_pipe` deletes the pipe and adds two pipes, `<id>` and
  `leak_pipe_<id>`, and gives **both** the **original full length** (`setpipedata(..., linkLength, ...)` for both).
  Its docstring says "split in half". Read back after `add_leakage`, pipe 31 and `leak_pipe_31` were each 1609.344 m;
  the original pipe was 1609.344 m. The minor-loss coefficient is also copied to both halves.

So every leak scenario simulated a network in which the leaking pipe is **twice as long** for the whole 72 h.

## 3. Root cause 2: the mismatch perturbation is applied after the split

With model mismatch > 0, `ModelUncertainty` is applied when the run starts, i.e. after the split. The added pipe and node
change the length of the random draw sequence, and the deleted and re-added pipe moves to a different link index. Other
pipes therefore receive different roughness and demand perturbations than in the fault-free run with the same seed. Even
with corrected lengths, a deviation of up to 13–16 m remained before onset at mismatch 0.15.

## 4. The fix: hydraulic model `aquascope-hyd-2` (`backend/aquascope/simulation.py`)

- `CorrectedAbruptLeakage` and `CorrectedIncipientLeakage`: after EPyT-Flow's split, each half gets **L/2**, and only the
  upstream half keeps the minor loss. `cleanup()` restores the original values before EPyT-Flow rebuilds the pipe.
- `add_events_with_mismatch`: non-leak events are added first (their `init` reads exactly what it read before), then the
  mismatch is applied to the **unsplit** network (the same draws, in the same order, as a fault-free run), then the leak
  splits its pipe, and both halves inherit the perturbed roughness.
- Selected by `AQUASCOPE_HYDRAULIC_MODEL` (default `aquascope-hyd-2`), never by the scenario spec, so scenario ids and
  dataset bytes do not change. The REST scenario cache refuses a scenario simulated under another model (HTTP 409).

Result (`tests/test_hydraulic_model.py`):

- Pre-onset deviation ≤ 0.0003 m for pipes 10, 31 and 121 at mismatch 0 and 0.15.
- Leak outflow is exactly 0 before onset and positive after it.
- **51 non-leak scenario comparisons are byte-identical** under both models (all non-leak classes, all mismatch
  levels, plus remediation runs).

## 5. Benchmark impact (same frozen models, same scripts; `backend/data/benchmarks/`)

The frozen artefacts (`data/artifacts/*`, `data/remediation/*`) were generated with the legacy model. They are
**unchanged** and still reproduce exactly:

- Each benchmark entry point runs under the model its artefact set declares. `simulation.artifact_hydraulic_model()`
  returns legacy for `data/artifacts`.
- The patched code regenerates a byte-identical `dataset.csv` to the untouched `4f87b6e`.
- The evaluation canonical hash reproduces (`f5203187…`).

Re-evaluated under `aquascope-hyd-2` (`backend/data/benchmarks/hydraulic_model_comparison.json`, produced by
`scripts/benchmark_summary.py` with source hashes):

| Metric                                      | Published (hyd-1) | Corrected (hyd-2) |
| ------------------------------------------- | ----------------- | ----------------- |
| RF macro-F1                                 | 0.923             | 0.928             |
| ECE                                         | 0.047             | 0.044             |
| Leak localisation top-1 / top-3 (n=120)     | 42.5% / 81.7%     | 41.7% / 75.0%     |
| Event detection / false alarms per day      | 96.1% / 0.2       | 95.9% / 0.2       |
| Measurement resolves truth                  | 132/134           | 144/145           |
| Gated pipeline ineffective or harmful (240) | **0.0%**          | **2.9% (7)**      |
| Gated pipeline acts / resolves              | 35.0% / 35.0%     | 34.2% / 31.3%     |
| Act-at-once baseline ineffective or harmful | 33.8%             | 34.2%             |
| Investigation confirmations correct         | 263/264           | 253/261           |

Decisions:

- **No retraining.** Retraining on corrected data with the same pipeline gave macro-F1 0.928, ECE 0.055 and localisation
  top-1/top-3 39.2%/72.5%. That is no clear gain, with worse calibration and localisation. The frozen models stay.
- **No re-tuning of the confirmation policy.** The pre-registered rule, re-run on the corrected **validation** split,
  selects the same policy (posterior ≥ 0.95, z ≤ 3, K-way ≥ 0.5; validation 1/165 wrong). The fresh test set was not
  used for any choice.
- **An honest regression.** All 7 ineffective or harmful cases are leaks on **pipe 112** confirmed by the investigation
  as **pipe 21** (adjacent pipes that both end at junction 22). "0% harmful" was partly a product of the defect and must
  not be quoted for the corrected model. See `AQUASCOPE_KNOWN_LIMITATIONS.md`.
- **Update 2026-12-16:** root-caused and largely fixed. The K-way check weighed only three leak locations. See
  `PIPE_112_CONFIRMATION_FIX.md`: 0.4% (1/240) on a new held-out split, then 0.0% (0/240) on a further held-out split
  after adding a second separating reading.

## 6. Reproduce

```
cd backend
.venv\Scripts\python -I <scratch>\p1_verify.py   # 1 µm leak: same pre-onset deviation (legacy)
.venv\Scripts\python -m pytest tests/test_hydraulic_model.py -q
# corrected-model re-evaluation, in a scratch artefact directory (never the frozen one):
set AQUASCOPE_ARTIFACT_DIR=<scratch>\art_hyd2 & echo aquascope-hyd-2> <scratch>\art_hyd2\hydraulic_model.txt
copy data\artifacts\models.joblib, physics_params.json, model_meta.json → <scratch>\art_hyd2
python -m aquascope.dataset && python -m aquascope.evaluation
```

The full procedure, including the remediation and validation-policy runs, is in `backend/data/benchmarks/hyd2/README.md`.
