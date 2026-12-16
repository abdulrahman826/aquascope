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

## The neighbour-separation gate (f1695c9): merged, then removed

A different fix for the same defect was pushed to `main` in parallel (`f1695c9`). It blocked a confirmation whenever
a topologically adjacent pipe was predicted less than 2.0σ away at the measurement node, at a fixed reference leak size
and regardless of the actual reading. It ran only inside `confirm_measurement`. The remediation benchmark calls
`from_investigation` directly, so it never exercised the gate, and the "0/240" in that commit came from its 7
regression cases, not from a benchmark run.

Measured with the gate applied in the benchmark path (`backend/data/benchmarks/hyd2_kway_family/neighbour_gate_comparison/`),
held-out `fresh_test_2`, 240 hydraulic faults:

| Code                           | Acts  | Ineffective or harmful | Wrong confirmations |
| ------------------------------ | ----- | ---------------------- | ------------------- |
| neither                        | 32.5% | 2.1% (5)               | 6 / 263             |
| complete-family K-way check    | 27.5% | 0.4% (1)               | 1 / 250             |
| neighbour-separation gate      | 24.6% | 0.0% (0)               | 1 / 244             |
| both                           | 24.2% | 0.0% (0)               | 0 / 242             |

The gate also blocks decisive readings. For the guided-demo leak preset (pipe 121, seed 108) under the default model,
the K-way posterior is 1.0 with every leak location weighed against the actual reading, but the gate puts adjacent
pipe 21 at 1.96σ and refuses. With both fixes the demo leak would never be isolated under either hydraulic model.

Decision (Mohammed Siddique Zain, 2026-12-16): keep the complete-family K-way check only. `f1695c9` was merged to
keep history, and the gate was then removed in a separate commit. Its 7 harmful-case regression tests
(`backend/tests/test_pipe112_regression.py`) were kept: 6 of them fail without the K-way fix, and all pass with it. Its
test-isolation fix in `test_sewer.py` was kept. Its route snapshots (recorded on macOS / Python 3.14) were replaced
by the Windows / Python 3.12 ones (the code they hash no longer includes the gate; `f1695c9` notes the hashes are also
platform-dependent).

## Second separating reading (pre-registered 2026-12-16, before any evaluation)

The one residual case on `fresh_test_2` needs a second measurement. Design, fixed before any evaluation:

1. Take the first reading exactly as before.
2. Use the same K-way state set as above: the K leading states plus every other location of the winner's family.
   Given the first reading, the strongest rival is the state with the highest equal-prior posterior other than the
   winner.
3. Take a second virtual reading at the junction (not the first one) that best separates the winner from that rival:
   `|mu_w - mu_r| / sqrt((sd_w^2 + sd_r^2) / 2)`. Do this only if that separation is at least `MIN_SEPARATION`
   (2.0σ, unchanged). Otherwise keep the single-reading behaviour.
4. Confirm only if both of these hold, in addition to the unchanged two-hypothesis checks:
   - the equal-prior K-way posterior given **both** readings is ≥ `CONFIRMATION_MIN_KWAY_POSTERIOR`;
   - the second reading is within `CONFIRMATION_MAX_Z` of the winner's prediction.

   The readings are treated as independent (the gauge noise is drawn per junction).
5. The second reading can only support or block the first reading's winner. It never switches the confirmation to
   another state.

No new thresholds. One place (`evaluate._pipeline_confirmation` → `confirmation.from_investigation`) serves the
benchmark, the REST API, live sessions and packages. The second reading appears in the confirmation's `evidence` and
`reason`, which are free text in contract 2.0, so the package format does not change.

Protocol:

- Re-run the pre-registered policy selection on **validation**, with the joint posterior and the second-reading z
  in the grid. If it selects a different policy, adopt that policy.
- Evaluate once on a new split, `fresh_test_3` (600 scenarios, seeds from 3 000 001, same design). Run both the code
  before this change and after it.
- Report ineffective-or-harmful, acts and wrong confirmations whatever they are. `fresh_test` and `fresh_test_2` are
  reported too, but are not held out.

## Second separating reading: results

Evidence: `backend/data/benchmarks/hyd2_second_reading/`. Policy re-selected on validation: unchanged (0.95 / 3 / 0.5).
Gated pipeline, 240 hydraulic-fault scenarios per split, corrected model. "Before" is the single-reading check above.

| Split                          | Code   | Acts  | Resolves | Ineffective or harmful | Wrong confirmations |
| ------------------------------ | ------ | ----- | -------- | ---------------------- | ------------------- |
| validation                     | before | 18.3% | 18.3%    | 0.0%                   | 1 / 159             |
| validation                     | after  | 33.9% | 33.9%    | 0.0%                   | 1 / 188             |
| **fresh_test_3 (held out)**    | before | 28.3% | 27.9%    | 0.4% (1)               | 1 / 243             |
| **fresh_test_3 (held out)**    | after  | **37.9%** | **37.9%** | **0.0% (0)**     | **0 / 268**         |
| fresh_test_2 (not held out)    | after  | 37.5% | 37.5%    | 0.0% (0)               | 0 / 278             |
| fresh_test (not held out)      | after  | 38.3% | 38.3%    | 0.0% (0)               | 0 / 275             |

On held-out data the second reading removes the last harmful action and wrong confirmation, and Main acts more often,
not less. The second reading also supports correct diagnoses that the single-reading K-way check had blocked: valve
disturbances go from 1.7% to 33.3% acted on, and abrupt leaks from 10.0% to 15.0%. On `fresh_test_3`, 26 scenarios
changed from unconfirmed to confirmed (all correct) and 1 from confirmed to unconfirmed (the wrong one). A second reading
was taken in 271 of the 364 measured scenarios.

The residual case `03b48e8364` is now blocked: the second reading, at junction 21, fits pipe 112 (117.08 m against
117.13 m predicted) and is 7.0σ from pipe 21's prediction. The guided-demo leak preset is still confirmed and isolated
under the default model (second reading at junction 21, z 0.28). On the route snapshots, the only payload change is the
added "second reading" line in the confirmation evidence; every status, location and plan is unchanged.

## What remains

- **Two readings, not one.** In the field each confirmation now costs a second gauge visit in most cases (271 of 364
  measured scenarios on `fresh_test_3`). The readings are treated as independent. Their gauge noise is, but the
  model error of the two predictions may be correlated, so the joint posterior can be somewhat over-confident.
- **Legacy-model behaviour changed.** Under `aquascope-hyd-1` the guided-demo leak preset (pipe 121, seed 108) is no
  longer confirmed, and the plan becomes `investigate_first`. The second reading does not change this. The published legacy
  remediation figures (35.0% acts, 0.0% harmful) were produced by code up to `295fb05` and are not reproduced by the
  current code. The frozen core benchmark (classifier, calibration, localisation) is unaffected.
- Under the default corrected model, the guided-demo leak preset is still confirmed and isolated, as before.

## Tests

`backend/tests/test_remediation_fixes.py`:

- `test_pipe_112_leak_is_not_confirmed_as_pipe_21` reproduces failing case `97b939f485`. It fails on the old code and
  passes on the new.
- `test_family_states_cover_every_leak_location` checks the family states.
- `test_fresh_test_2_is_disjoint_from_everything` checks the new split.

The route snapshots were re-recorded, with the verification described in `tests/test_route_snapshots.py`.
- `test_second_reading_blocks_the_residual_112_case` reproduces `03b48e8364`.
- `test_demo_leak_is_still_confirmed_with_a_second_reading` and `test_single_reading_k_way_is_unchanged_without_followup`.
