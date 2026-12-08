# AquaScope: Evaluation Plan

Pre-registered: fix this plan before running any new experiment. No new numbers appear here. Existing numbers are quoted only from stored artifacts, with their denominators.

Two independent tracks. **They never share data, charts or headline claims.**

---

## E2 (priority): drinking-water investigation, existing simulation

### Data
- The existing splits from `dataset.py`: 1,200 train / 450 val / 600 test. Leak, valve and demand scenarios are location-grouped; sensor, pump and normal scenarios are seed-grouped.
- The existing remediation fresh-test set (`data/remediation/fresh_test_*.csv`).
- **No new tuning on test.** Any new threshold (EIG stop rule, cost weights) is chosen on validation only, and that is recorded.
- Optional external set: LeakDB Net1 scenarios, **only if its licence is verified** and its sensor layout can be mapped. If the layout differs, report that as a domain shift, not as a like-for-like comparison.

### Systems compared
| ID | System | Exists? |
|---|---|---|
| A0 | Hydraulic diagnosis only, no measurement; act only if `CONFIDENT` (naive) | yes (`naive_top1` in remediation eval) |
| A1 | Gate-only: abstain, no measurement (the approach of Mu et al. 2026, reproduced *in spirit* on our simulator, not their method) | derivable from existing outputs |
| A2 | v1: top-2 separation, one gauge, confirmation gate | yes (`engine_pipeline`) |
| A3 | Random eligible node, one gauge | partly (`accuracy_random_eligible_node`) |
| A4 | Sensitivity-heuristic node (max predicted pressure spread, Cholewa-style, no uncertainty) | new, small |
| A5 | **Proposed:** K-hypothesis expected decision value per unit cost, with a stop-and-abstain rule | new |
| A6 | A5 with up to 2 sequential measurements | stretch |
| Oracle | Existing `oracle` and `engine_oracle_confirmation` | yes |

### Metrics (existing definitions reused from `remediation/metrics.py` and `evaluation.py`)
- **Safety first:**
  - wrong-location action rate;
  - ineffective-or-harmful rate;
  - constraint-violation rate when acting;
  - wrong-confirmation rate (currently 1 of 264 on fresh test, per `docs/known_limitations.md`).
- **Usefulness:** correct-action (resolved) rate, intervention rate, regret fraction.
- **Cost:** expected measurement cost per incident, from a **declared cost table** (e.g. relative units: co-located gauge 1, unmonitored junction 2, flow measurement 4). The table is an assumption, shown on every chart, with a sensitivity sweep over it.
- **Abstention:** abstention rate, and abstention among scenarios that are *truly* ambiguous (states that a spot reading cannot separate).
- **Denominators always shown.** For example, v1's 98.5% is 132/134 conditional scenarios, not 600.
- **Uncertainty:** bootstrap 95% CIs over scenarios (1,000 resamples), stratified by class and mismatch level.

### Sensitivity analyses
- Model mismatch: 0, 5 and 15% (existing levels).
- Gauge noise: 0.05, 0.1 and 0.2 m (the existing default is 0.1).
- The cost table (×0.5, ×1, ×2 per measurement type).
- Hypotheses truncated at K = 2, 4 and 6.

### Acceptance gate for replacing v1 in the demo
A5 replaces A2 in the guided demo only if:
- the wrong-location action rate is **not higher** (CI-overlapping is acceptable; a higher point estimate is not);
- the resolved rate is higher, **or** the mean cost is lower at an equal resolved rate;
- the full test suite and the regression snapshot pass.

---

## E1 (gated): sewer perception

**Proceeds only after the owner accepts the Sewer-ML terms** (see the [dataset decision](AQUASCOPE_DATASET_AND_LICENCE_DECISION.md)).

- **Splits:**
  - Use the official Sewer-ML split; the paper says it is video-random and states "no images from the same pipe are present between splits". Verify this on the real CSVs: check for shared IDs, if IDs exist.
  - Run a near-duplicate check across splits with perceptual hashes on a sample.
  - **Never** frame-randomise.
- **Subset:** a video-grouped subset sized to the measured GPU throughput. Subset selection is by video ID, with a recorded seed and file hash.
- **Baselines:**
  1. class-prior;
  2. frozen ImageNet backbone with a linear probe;
  3. a fine-tuned ResNet-50 or ConvNeXt-Tiny, with a weights licence that has been checked.
- **Metrics:** per-class AP and F1 with support; the paper's F2-CIW and F1-Normal, computed with the paper's definitions. Our results are **not** claimed as a reproduction unless the full protocol is reproduced.
- **Calibration:** per-class ECE (bins reported), Brier score, reliability diagrams; before and after temperature scaling.
- **Selective prediction:** risk-coverage curves and AURC; error at a coverage fixed in advance.
- **Conformal:** class-conditional split-conformal coverage vs the nominal level on test, plus the distribution of set sizes.
- **OOD:** AUROC vs an independent set (QV-Pipe or CCTV-Pipe, if access is granted). Otherwise state "OOD not evaluated".
- **Robustness:** blur, exposure, JPEG and occlusion perturbations of real test images, labelled as synthetic perturbations.
- **CIs:** bootstrap **by video**.
- **Aggregation:** inspection-level metrics with consecutive frames merged, compared with frame-level metrics.

---

## Reporting rules (both tracks)
1. Every chart carries a provenance caption, such as "Simulated, EPANET Net1, n = …, mismatch …" or "Sewer-ML (CC BY-NC-SA 4.0) test split, n videos = …".
2. No real-world savings, leak-reduction or field-accuracy figures.
3. No sewer metric appears on a drinking-water slide, and vice versa.
4. Results are stored as JSON in `backend/data/artifacts/` (Domain A) or `backend/data/sewer/` (Domain B, gitignored if it contains derived data), each with its commit hash and config.
