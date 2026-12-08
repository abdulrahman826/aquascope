# AquaScope Vision: Evaluation Protocol

Status: **protocol only, written before any experiment, so that results cannot shape the method.** No numbers appear here because none exist. Any future result must cite the commit, dataset version, split file hash and seed it was produced with.

Two separate evaluations, which must never be mixed in reporting:

- **E1, perception (real data).** How well does the classifier recognise sewer defects, and how well does it know when not to answer?
- **E2, decision (semi-synthetic).** Does adding vision evidence to the existing hydraulic investigation improve decisions without increasing harm?

---

## E1. Perception

### Splits
- **Group by video or inspection, never by frame.** Neighbouring frames are near-duplicates.
- Preferred: the official Sewer-ML split, **if** metadata confirms it is disjoint by video. Otherwise build our own split with group-aware partitioning by video ID: 80/10/10 train/calibration/test, with the calibration set used only for temperature, conformal and OOD fitting.
- If utility or pipe IDs exist, also run a **leave-one-utility-out** test.
- Persist the split as a file of video IDs, record its sha256 hash in every result, and fix the seed.
- If no video IDs exist at all, report that leakage cannot be excluded, and do not compare our numbers with published ones.

### Baselines (in order)
1. **Prior baseline:** predict the training-set class frequencies (the floor).
2. **Frozen ImageNet backbone with a linear probe.**
3. **Fine-tuned ResNet-50** (a reference CNN).
4. **Fine-tuned ConvNeXt-Tiny or EfficientNet-B0** (the candidate).
- Published Sewer-ML benchmark numbers may be **cited from the paper** as context. They may not be presented as reproduced unless we reproduce them under the same split.

### Metrics
- **Per class:** AP, F1 at the calibrated threshold, support count. Report the worst-recognised classes explicitly; the dataset page names OS and RB.
- **Aggregate:** macro-AP, plus the metrics the Sewer-ML paper defines (a class-importance-weighted F2 and the normal-class F1, *per the paper; verify the exact definitions before use*).
- **Calibration:** per-class ECE (fixed binning, bin count reported), Brier score, reliability diagrams; before and after temperature scaling.
- **Selective prediction:** risk–coverage curve and AURC; the error rate at a fixed coverage chosen in advance (e.g. 80%).
- **Conformal:** empirical per-class coverage against the nominal level (e.g. 90%) on the test set, plus the distribution of prediction-set sizes. Exchangeability holds only at video level, so the conformal calibration must also be grouped by video.
- **OOD:** AUROC for separating Sewer-ML test images from QV-Pipe or CCTV-Pipe frames, and from VIP images if accessible. Report what happens to accuracy on OOD images that are *not* flagged.
- Report all confidence intervals by **bootstrap over videos**, not over frames.

### Ablations
- Without temperature scaling, and with one global temperature instead of per-class temperatures.
- Without the quality gate: error rate on images the gate would have rejected.
- Input resolution of 224 versus 320, if VRAM allows.
- Run-level aggregation (one observation per run of frames) versus treating every frame as independent.

### Robustness (synthetic perturbations of *real* test images, labelled as such)
Gaussian blur, motion blur, under- and over-exposure, JPEG compression, partial lens occlusion, and simulated water-line occlusion of the lower image. For each, report metric degradation, and whether the quality gate or the OOD flag catches the degraded image before the classifier is confidently wrong.

---

## E2. Decision (fusion with hydraulics)

### Why semi-synthetic
No public data links pipe imagery to hydraulic telemetry or to confirmed leak outcomes, and no imagery maps to Net1. E2 therefore combines:
- **real classifier outputs** on real held-out test images, never fabricated;
- **simulated hydraulic scenarios** from the existing generator; and
- a **declared assignment rule**. In each scenario, the pipe under inspection receives a real test image drawn from a pool conditioned on an *assumed* defect-given-leak rate.

That rate is the unknown quantity, so it is swept over a range, not fixed. Every E2 figure is labelled **"semi-synthetic: real image outputs, simulated network, assumed defect–leak coupling"**.

### Systems compared
1. **Hydraulic only.** The existing v1 pipeline, unchanged. This is the reference.
2. **Plus naive averaging** of hydraulic probability and classifier probability. A **negative baseline**, kept to show why it is wrong.
3. **Plus naive product** (independence assumed, uncapped likelihood ratio from the classifier score). Also a negative baseline.
4. **Plus a capped log-LR from a declared profile.** The proposal.
5. **Plus the capped log-LR and the robust-decision test** (abstain if the action changes across profiles). The proposal.
6. **Plus 5 with inspection-as-measurement.** The value-of-information step chooses between a gauge and a CCTV inspection.

### Metrics (reuse the v1 definitions where they exist)
- The existing diagnosis and investigation metrics, recomputed with identical code: macro-F1, resolution rate, harmful or ineffective action rate, constraint violations.
- **Unlock rate:** the fraction of faults reaching a CONFIRMED state. Vision cannot unlock by itself, so any change here comes through the investigation path.
- **Wrong-pipe action rate:** the most important safety metric.
- **Abstention rate** and **next-measurement cost** (cost units declared beforehand).
- **Sensitivity:** every metric plotted against the assumed defect–leak rate and the LR cap. A conclusion counts only if it holds across the plausible range.

### Acceptance criteria (set before running)
- Systems 4–6 must not increase the harmful-action or wrong-pipe action rate compared with system 1, at any point in the swept range.
- If systems 2 or 3 look better than system 4 in some region, report it, and explain why that region is unsafe (overconfidence when the coupling assumption is wrong).
- Inspection-as-measurement is reported as useful only if it reduces expected cost to resolution at equal or lower harm.

---

## Limitations to state with every result
1. The perception results are sewer-only. Nothing is claimed about drinking-water mains.
2. E2 is semi-synthetic, and the defect–leak coupling is assumed, not measured.
3. Sewer-ML labels come from heuristics over inspector reports and are noisy.
4. Net1 is a small benchmark network, and this is not field validation.
5. Thermal, external RGB, segmentation and localisation are not evaluated, because they are not built.
