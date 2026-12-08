# AquaScope Vision: Independent Architecture Review

Status: **proposal only. Nothing in this folder is implemented.** No vision code, model, dataset or result exists in this repository as of commit `f8dee3e` (2026-12-03).

Companion documents: [dataset audit](VISION_DATASET_AUDIT.md) · [evaluation protocol](VISION_EVALUATION_PROTOCOL.md) · [roadmap](VISION_IMPLEMENTATION_ROADMAP.md) · [integration plan](VISION_INTEGRATION_PLAN.md)

---

## 0. What exists today vs. what the brief assumes

The brief describes "AquaScope 2.0" as if a 3D digital twin, a Research Arena and an evidence-history store already exist. **None of these are in this repository or on this machine.** What exists (AquaScope v1):

| Exists (verified in repo) | Assumed by the brief, **not present** |
|---|---|
| FastAPI backend (`backend/aquascope/api.py`): scenarios, telemetry, diagnosis, investigation, evaluation routes | 3D digital twin |
| EPANET Net1 simulation via EPyT-Flow, simulated faults | "Research Arena" |
| Diagnosis: physics residuals + RF/calibrated hybrid, abstention (`diagnosis.py`) | Persistent evidence history / audit store |
| Investigation: value-of-information choice of one pressure-gauge location (`investigation.py`: `candidate_hypotheses`, `recommend`, `simulate_measurement`) | Any image, video, thermal or CV code |
| Remediation with confirmation states; only `CONFIRMED_BY_INVESTIGATION` and `OPERATOR_CONFIRMED` unlock hydraulic actions (`remediation/config.py:44`) | torch, opencv, any GPU pipeline |
| Next.js 16 frontend: `NetworkMap` (2D), `DiagnosisView`, `InvestigationView`, `RemediationView`, `Experiments`, `GuidedDemo` | Geotagged imagery linked to Net1 pipes |
| 181 backend tests | Pipe-material / asset metadata for Net1 |

Everything below separates **existing** functionality from **proposed** functionality. All integration is planned against v1 as it is.

Hardware checked: RTX 3050 6 GB Laptop GPU (`nvidia-smi`), 16 GB RAM. `torch` is not installed.

---

## 1. Assessment of the brief as written

**Verdict: the evidence-fusion and abstention idea is defensible and genuinely interesting. The scope is not.** About 70% of the listed features are either unsupported by public data or mostly presentation. The core reasons:

1. **There is no public internal-inspection image dataset for pressurised drinking-water mains.** A targeted search found sewer CCTV datasets only (Sewer-ML, QV-Pipe, CCTV-Pipe). Water mains are typically inspected by acoustic, in-line (live-insertion) or ultrasonic tools, not routine CCTV. Any "internal inspection" model trained here is a **sewer** model. Applying it to water mains is an unvalidated domain transfer and must be labelled as one.
2. **No public dataset links a visible defect to an active leak.** The fusion step therefore cannot *learn* `P(visual evidence | leak at pipe p)`. That likelihood has to be an **elicited, declared and sensitivity-tested assumption**. This is the single most important design constraint, and the brief does not mention it.
3. **No imagery is associated with Net1 pipes.** Net1 is a synthetic benchmark. Any vision↔hydraulics pairing is a **semi-synthetic protocol**: real images and real model outputs, assigned to simulated pipes by a declared rule. It is legitimate if labelled. It is not field validation.
4. **Localisation and segmentation need box or mask labels.** Sewer-ML (the only large set) is image-level multi-label. QV-Pipe is video-level. CCTV-Pipe has one annotated frame per defect. The one mask dataset found (VT corrosion) is bridge steel, and it is 403-blocked to automated access, so it is unverified.
5. **Thermal leak data is effectively unavailable.** The only "public" set found is 93 images, one class, sold for $89, with no licence. It is not usable for research claims.
6. **"External inspection" of mostly buried mains is a niche case.** It covers exposed pipe, pump stations and bridge crossings. The external RGB dataset found (VIP) is insulated industrial pipe, and access is restricted on request.

---

## 2. Answers to the ten critique questions

**Q1. Is the architecture defensible?**
Partly. The **fusion, uncertainty and abstention layer** is defensible, and it is the part that fits AquaScope's identity ("admit when unsure, recommend the next measurement"). The **perception layer as specified** (internal plus external plus thermal, segmentation, localisation, reports) is not defensible on available data in 3–7 days. It would produce demos whose numbers cannot be backed.

**Q2. Is it too much for 3–7 days?**
Yes, by roughly a factor of three. Realistic scope on an RTX 3050 6 GB is one modality (internal sewer CCTV stills), one task (image-level multi-label defect classification), calibration plus abstention, and fusion via the existing investigation framework. Dataset access approval (a Google form for Sewer-ML, a signed agreement for VIP, a copyright form for QV-Pipe and CCTV-Pipe) can itself take days. It is the critical-path risk.

**Q3. Which features have the most research value?**
1. **Visual inspection as a costed measurement option** inside the existing value-of-information loop: "send a CCTV crew to pipe p" versus "place a pressure gauge at junction j". This builds directly on `investigation.recommend`, and as far as this review found it is not done in the cited literature.
2. **Robust decisions under an unknown defect→leak likelihood.** Act only if the decision is the same across the whole declared likelihood range; otherwise abstain and recommend the next measurement.
3. **Calibrated, abstaining multi-label defect evidence** with conformal coverage measured under **video-grouped** splits, plus an honest domain-shift (OOD) check.

**Q4. Which are mostly presentation?**
3D twin overlays; PDF inspection reports; Grad-CAM heatmaps (explanatory only, not validated localisation); a thermal "leak detector" on 93 paid images; segmentation masks without mask training data; endoscopic imagery (no dataset identified).

**Q5. Is there a better architecture?**
Yes. Invert the priority. Build the **evidence and decision layer first**, behind a typed *vision-evidence contract*, then plug the smallest credible perception model into it. See §3.

**Q6. Separate or shared models for internal and external?**
**Separate.** They differ in domain (sewer interior versus pipe exterior), label space (cracks, roots, deposits versus holes, open insulation, corrosion), optics (wide-angle fisheye with artificial light versus daylight) and modality (RGB versus thermal). A shared backbone would only share ImageNet pretraining, which each model already gets for free. A shared model adds coupling and makes failures harder to attribute. The two models share only the **evidence contract** and the quality gate.

**Q7. How should association and fusion work?**
- **Association is by metadata, never by image content.** An observation binds to an asset through `(asset_id, chainage_m, inspection_id)` from the inspection record. Consecutive frames are strongly correlated, so a *run* of frames over one section is aggregated into **one** observation. It is not counted as N independent pieces of evidence.
- **Fusion works in log-odds, on the existing hypothesis set** from `investigation.candidate_hypotheses`. A vision observation on pipe p contributes `log LR = log P(obs | leak at p) − log P(obs | no leak at p)`, where:
  - the LR comes from a **declared profile** (conservative, central, permissive), *not* from the classifier's softmax;
  - it is **capped** (e.g. |log LR| ≤ log 3) so vision can never dominate the hydraulics;
  - it is **discounted** for possible dependence (a crack and a pressure residual can share a cause);
  - "no defect visible" is weak evidence and is capped harder, because many leaks are at joints or fittings that may not look defective.
- **Never average or multiply raw model confidences.** Naive averaging and naive products appear only as *negative baselines* in the evaluation.

**Q8. How should uncertainty and abstention work?**
There are four uncertainty sources, each with its own gate:

| Source | Mechanism | Outcome if triggered |
|---|---|---|
| Image quality | Blur (Laplacian variance), exposure, obstruction, water-level heuristics | `ABSTAIN_QUALITY` |
| Domain shift | OOD score on backbone features (energy or Mahalanobis), validated on held-out other datasets; `domain` field ≠ `sewer` | `ABSTAIN_OOD` or `DOMAIN_WARNING` |
| Classifier uncertainty | Per-class temperature scaling, then class-conditional split-conformal thresholds | Prediction *set*; `AMBIGUOUS` if the set is not a singleton |
| Defect→leak semantic gap | Elicited LR range, robust-decision test | Abstain and recommend the next measurement if the decision flips within the range |

Hard policy: **vision evidence alone can never produce a CONFIRMED status.** It may re-rank hypotheses, change which measurement is recommended, and be shown to an operator, who may cite it when *they* choose `OPERATOR_CONFIRMED`. `HYDRAULIC_UNLOCK_STATUSES` is not touched.

**Q9. Which dataset/model combinations are realistic?**
- **Realistic:** a Sewer-ML subset, grouped by video, with a torchvision or timm classifier (ResNet-50, EfficientNet-B0 or ConvNeXt-Tiny), 224 px, mixed precision, on 6 GB. This is a fine-tune, not training from scratch.
- **Conditional:** a QV-Pipe or CCTV-Pipe frame set as an out-of-distribution test only, if the copyright form is approved.
- **Conditional, low value for water mains:** VIP (external, insulated industrial pipe) with a small detector, if the signed agreement is approved.
- **Not realistic:** thermal leak detection (no usable licensed data); segmentation (no relevant mask data); water-main internal models (no data).
- **Licence caution:** Ultralytics YOLO is AGPL-3.0, including trained models (verified on ultralytics.com). The repo is public but has **no LICENSE file**, so AGPL obligations are unresolved. Prefer torchvision or timm classifiers. Their licence terms are still to be re-verified per checkpoint before use.

**Q10. What should be removed or postponed?**
- **Remove** from this phase: 3D twin integration, thermal, segmentation, endoscopic, PDF inspection reports, live video streaming.
- **Postpone:** external RGB (pending VIP access and a real use case), box-level localisation, frame-sampling from long videos (start with stills).
- **Keep:** quality gate, internal still-image classifier, calibration, conformal sets, OOD flag, fusion via LR profiles, inspection-as-measurement, audit records, one expert-view UI panel.

---

## 3. Proposed alternative architecture

```
                 ┌────────────────────────── EXISTING (unchanged) ───────────────────────────┐
 telemetry ──▶   │ diagnosis.py ──▶ investigation.candidate_hypotheses ──▶ recommend (gauge) │
                 │                                   │                                       │
                 │                       remediation/confirmation.py (unlock policy)         │
                 └───────────────────────────────────┼───────────────────────────────────────┘
                                                     │ read-only calls
 ┌──────────────────────────── PROPOSED  backend/aquascope/vision/ ─────────────────────────────────┐
 │                                                   ▼                                              │
 │ image + inspection   ┌──────────┐   ┌───────────┐   ┌────────────┐   ┌──────────────┐            │
 │ metadata ──────────▶ │ quality  │──▶│ classifier│──▶│ calibrate +│──▶│ VisionEvidence│──┐        │
 │ (asset_id, chainage, │ gate     │   │ (internal)│   │ conformal +│   │ record (audit)│  │        │
 │  domain, modality)   └──────────┘   └───────────┘   │ OOD flag   │   └──────────────┘  │        │
 │                         │abstain                    └────────────┘                     ▼        │
 │                         ▼                                                ┌──────────────────┐   │
 │                    ABSTAIN_QUALITY                                       │ fusion.py        │   │
 │                                                                          │ log-odds, LR     │   │
 │                                                                          │ profiles, caps,  │   │
 │                                                                          │ robust-decision  │   │
 │                                                                          └────────┬─────────┘   │
 │                                                                                   ▼             │
 │                                                       voi.py: gauge vs CCTV inspection          │
 └──────────────────────────────────────────────────────────────────────────────────────────────────┘
                                   │ advisory only, no write path to controls
                                   ▼
                     frontend: "Vision evidence" panel (expert view)
```

### Components (all proposed)

| Module | Responsibility | Depends on |
|---|---|---|
| `vision/quality.py` | Deterministic image-quality checks; no ML | pillow (already locked) + numpy; opencv optional |
| `vision/model.py` | Load a frozen classifier checkpoint; inference only at runtime | torch, torchvision (optional extra) |
| `vision/calibrate.py` | Per-class temperature, conformal thresholds, OOD reference stats; fitted offline, stored as JSON | numpy |
| `vision/evidence.py` | `VisionEvidence` dataclass + sha256, model version, thresholds, timestamps | stdlib |
| `vision/fusion.py` | LR profiles, caps, dependence discount, robust-decision test; pure functions | numpy, reads `investigation.candidate_hypotheses` output |
| `vision/voi.py` | Adds "inspect pipe p" as a costed candidate next to existing gauge recommendations; never edits `investigation.py` | `investigation.recommend` output |
| `vision/router.py` | `/api/vision/*`, mounted with one `include_router` line, like remediation | FastAPI |

### Data flow (one observation)

1. Upload a still image plus inspection metadata. A missing `asset_id` means the observation can be assessed but **cannot be fused**.
2. The quality gate runs and either fails (`ABSTAIN_QUALITY`) or passes.
3. The classifier produces logits, then per-class temperature scaling gives calibrated probabilities, then the conformal thresholds give a prediction set, and an OOD score is computed.
4. A `VisionEvidence` record is written: the inputs' hash, the outputs, the model card id, `domain_warning` if the image is not from a sewer, and the abstain reason.
5. On request: fusion with the current diagnosis for scenario `sid`, using a chosen LR profile. The result shows the prior and posterior per hypothesis, each contribution, the assumptions, and `vision_cannot_unlock: true`.
6. The robust-decision test runs. If the top action differs across LR profiles, the result is `INSUFFICIENT_EVIDENCE` plus a next-measurement recommendation (gauge or inspection, by expected information per unit cost).

### Model rationale

- **Image-level multi-label classification**, because that is what the largest real label set (Sewer-ML) supports. Detection or segmentation would require labels that do not exist at scale in the sewer domain publicly.
- **ImageNet-pretrained CNN or ConvNeXt fine-tune** (ResNet-50 / EfficientNet-B0 / ConvNeXt-Tiny). These fit 6 GB at 224 px with mixed precision and are well understood, and the Sewer-ML benchmark paper compares CNN baselines, so there is published context. Exact throughput on this GPU must be **measured on day 1, not assumed**.
- **No large vision-language models.** They do not fit the hardware, they are not calibrated, and their reasoning cannot be audited.
- **No Ultralytics** unless the project owners accept AGPL-3.0 for the repo.

---

## 4. Dataset assessment (summary)

The full audit is in [VISION_DATASET_AUDIT.md](VISION_DATASET_AUDIT.md). In short: **Sewer-ML is the only dataset that is large, real, multi-utility and properly labelled**. It is sewer-only, image-level only, and access is by request form, with **the licence not stated on the project page**. Everything else is small, restricted, off-domain or of unknown licence.

## 5. Research contribution (what could honestly be claimed)

If implemented and evaluated per the protocol:

1. A **decision-theoretic integration of visual inspection into hydraulic fault investigation**: CCTV as a costed measurement, compared with pressure gauges by expected information gain per unit cost.
2. A **robust-decision policy under unknown cross-modal likelihoods**: acting only when the action is invariant across the declared LR range, with quantified unlock-rate and harmful-action trade-offs.
3. **Video-grouped conformal and selective-prediction results** for multi-label sewer defect classification, with an explicit domain-shift check.

What could **not** be claimed: field validation, water-main defect detection, leak detection from images, or thermal leak detection.

## 6. Unresolved assumptions (must be answered by the project owners)

1. Is the target pipe class sewer, drinking-water mains, or both? This decides whether internal vision is in scope at all.
2. Will a utility partner provide any real water-main imagery? Without it, water-main claims are impossible.
3. Is AGPL-3.0 acceptable for the repo? The repo currently has no LICENSE file.
4. Who sets the LR profiles? A domain expert should; the defaults proposed here are placeholders for sensitivity analysis, not facts.
5. Is a semi-synthetic fusion benchmark (real vision outputs, declared assignment to simulated Net1 pipes) acceptable as the evaluation of fusion?
6. Is a ~2–3 GB optional torch install acceptable on the target machine?
