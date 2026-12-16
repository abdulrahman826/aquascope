# Pipe 112 confirmed as pipe 21: root cause and fix (2026-12-16)

Open item 2 of the 2026-12-15 integration. Evidence: `backend/data/benchmarks/hyd2_kway_family/`.

## The defect

Under the corrected hydraulic model (`aquascope-hyd-2`) the gated pipeline was ineffective or harmful in 2.9% (7/240)
of hydraulic faults on the first fresh test split. All 7 were leaks on pipe 112 that the investigation confirmed as
pipe 21, so pipe 21 was isolated and the leak kept running.

## Root cause

A confirmation needs three things: a decisive two-hypothesis reading (posterior ≥ 0.95, |z| ≤ 3), and the K-way check,
in which the confirmed state must keep an equal-prior posterior ≥ 0.5 among the leading physical states given the same
reading.

The K-way states come from `investigation.candidate_hypotheses`, which keeps at most **three** locations per fault
family. In the failing cases the physics fit ranked pipe 112 fourth to sixth. It was never weighed. The other K-way
slots went to demand, pump and "nominal" states that a reading at junction 23 rejects trivially. Pipes 21 and 112
both end at junction 22 and predict nearly the same pressure at junction 23 (e.g. 120.995 m vs 121.024 m,
σ = 0.078 m). The check passed with K-way posteriors 0.54–0.87.

The legacy model hid this: its leak placement doubled the leaking pipe's length, and that separated the signatures.

## The fix

`remediation/verification.py::family_states`: the K-way check now also includes **every other location of the
confirmed state's fault family** (leak, valve or demand), each at its own physics-fit magnitude.

- `physics.diagnose` now also returns `location_fits`, the untruncated fits.
- `diagnosis.py` passes it through as `diag["physics"]["location_fits"]`. This is an additive field on the expert
  `/api/diagnosis` payload.
- `localization` (top 5) is unchanged, and so is everything that reads it.
- Packages and the live operator API do not carry physics localisation, so the contract is unaffected.

This is a design change, not a threshold change. Nothing was tuned:

- The pre-registered selection rule (wrong confirmations ≤ 3%, maximise confirmations) was re-run on the
  **validation** split with the new statistic. It selects the same policy: posterior ≥ 0.95, z ≤ 3, K-way ≥ 0.5.
- The first fresh split was used to find the defect. It no longer counts as held out for this change.
- A **second fresh split** (`fresh_test_2`: 600 scenarios, seeds from 2 000 001, the same design) was generated and
  evaluated once, before and after.

## Results (gated pipeline, 240 hydraulic-fault scenarios per split, corrected model)

| Split                           | Code   | Acts  | Resolves | Ineffective or harmful | Wrong confirmations |
| ------------------------------- | ------ | ----- | -------- | ---------------------- | ------------------- |
| validation                      | before | 21.7% | 21.7%    | 0.0%                   | 1 / 165             |
| validation                      | after  | 18.3% | 18.3%    | 0.0%                   | 1 / 159             |
| fresh_test (not held out)       | before | 34.2% | 31.3%    | 2.9% (7)               | 8 / 261             |
| fresh_test (not held out)       | after  | 28.8% | 28.8%    | 0.0% (0)               | 1 / 248             |
| **fresh_test_2 (held out)**     | before | 32.5% | 30.4%    | 2.1% (5)               | 6 / 263             |
| **fresh_test_2 (held out)**     | after  | 27.5% | 27.1%    | **0.4% (1)**           | 1 / 250             |

On held-out data, harmful or ineffective actions fall from 5 to 1. The price is a lower intervention rate (32.5% to
27.5%): in those cases Main now says "investigate" instead of acting. That is the intended trade-off of a gated system.
Act-at-once (naive top-1) stays at 32.5% ineffective or harmful on the same split.

## What remains

- **One residual case** on `fresh_test_2` (`03b48e8364`: abrupt leak on 112, severity 0.91, no model mismatch). The
  reading at junction 23 favoured pipe 21 with K-way posterior 0.555 among 14 states. One spot reading cannot reliably
  separate 21 from 112. The real remedy is a second, separating measurement. That is a larger design change and was
  not made. Changing the threshold to catch this case would be tuning on the test set.
- **Legacy-model behaviour changed.** Under `aquascope-hyd-1` the guided-demo leak preset (pipe 121, seed 108) is no
  longer confirmed, and the plan becomes `investigate_first`. The published legacy remediation figures (35.0% acts,
  0.0% harmful) were produced by code before this change (commit `295fb05` and earlier). They are not reproduced by the
  current code. The frozen core benchmark (classifier, calibration, localisation) is unaffected.
- Under the default corrected model, the guided-demo leak preset is still confirmed and isolated, as before.

## Tests

`backend/tests/test_remediation_fixes.py`:

- `test_pipe_112_leak_is_not_confirmed_as_pipe_21` reproduces failing case `97b939f485`. It fails on the old code and
  passes on the new.
- `test_family_states_cover_every_leak_location` checks the family states.
- `test_fresh_test_2_is_disjoint_from_everything` checks the new split.

The route snapshots were re-recorded, with the verification described in `tests/test_route_snapshots.py`.
