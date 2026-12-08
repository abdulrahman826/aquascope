# AquaScope Vision: Implementation Roadmap

Status: **plan only. Awaiting approval.** No step has been started. Durations are estimates for one developer on a Lenovo LOQ (RTX 3050 6 GB, 16 GB RAM). Day 1 includes measuring real GPU throughput, and later estimates must be revised against that measurement.

## Critical-path dependency: dataset access
Sewer-ML (request form), QV-Pipe and CCTV-Pipe (academic copyright form) and VIP (signed agreement) are **all gated**. Approval time is outside our control. The plan therefore puts the **data-independent** work first, so that the 3-day plan delivers value even if no access arrives.

The pre-approval work below uses **no images at all**. Fusion and value-of-information code is tested with unit tests on hand-written likelihood values, the same way v1 tests use simulated pressure readings. These tests are not a dataset, not a benchmark and not model predictions, and nothing from them is reported as a vision result.

---

## 3-day plan: "evidence layer first" (minimum credible scope)

| Day | Work | Output | Depends on |
|---|---|---|---|
| 0 (today) | Submit dataset access requests; add `backend/data/vision/` to `.gitignore`; owners answer the open questions in review §6 | Requests sent | Owner approval of this plan |
| 1 | `vision/evidence.py` (record and audit fields), `vision/quality.py` (pillow + numpy quality gate), unit tests | Tested modules, no ML | none |
| 2 | `vision/fusion.py`: LR profiles, caps, dependence discount, robust-decision test; `vision/voi.py`: inspection-as-measurement on top of `investigation.recommend` output; unit tests including "vision alone never unlocks" | Tested decision layer | Day 1 |
| 3 | `vision/router.py` behind a feature flag; one expert-view "Vision evidence" panel that accepts a manually entered observation (defect class + asset) and shows the before/after hypothesis ranking; full v1 test suite still green | Working demo of fusion with **manual** evidence, clearly labelled | Day 2 |

The 3-day deliverable makes **no vision-accuracy claim**, because no model exists yet.

## 5-day plan: add the perception model (if Sewer-ML access is granted by day 2)

| Day | Work |
|---|---|
| 1–3 | As in the 3-day plan |
| 3 (parallel, GPU) | Install the optional torch extra in a separate venv; download a video-grouped Sewer-ML subset; **verify the real label format and video IDs**; build the split file; measure throughput |
| 4 | Fine-tune the baselines (linear probe, ResNet-50, candidate); temperature scaling; conformal thresholds; quality-gate ablation |
| 5 | Wire the frozen checkpoint into `/api/vision/assess`; E1 evaluation written up with confidence intervals, limitations and model card |

## 7-day plan: robustness and decision evaluation

| Day | Work |
|---|---|
| 1–5 | As in the 5-day plan |
| 6 | Robustness perturbations; OOD flag fitted and evaluated on QV-Pipe/CCTV-Pipe frames if that access is granted; otherwise OOD is reported as **not evaluated** |
| 7 | E2 semi-synthetic decision benchmark (systems 1–6, sensitivity sweep); add results to the Experiments tab with the semi-synthetic label; docs update |

**Not in any plan:** thermal, segmentation, the 3D twin, endoscopic imagery, PDF inspection reports, live video. External RGB (VIP) is added only if access arrives and the owners confirm a real exposed-pipe use case. It would then be a separate model behind the same evidence contract.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Dataset access delayed or refused | High | Perception work blocked | Evidence-layer-first ordering; the 3-day plan stands alone |
| Licence turns out non-commercial or non-redistributable | Medium | Cannot ship weights in a public repo | Keep weights and data out of git; document how to reproduce |
| Sewer-ML split not video-disjoint, or no video IDs | Medium | Inflated metrics | Build our own grouped split; otherwise state that leakage cannot be excluded |
| torch install too heavy or conflicts | Low–medium | Environment breakage | Separate optional requirements file and venv; core lock untouched |
| 6 GB VRAM too small at the chosen resolution | Low | Slower training | 224 px, mixed precision, gradient accumulation, smaller backbone |
| Results tempt an over-claim ("detects leaks") | Medium | Credibility | Fixed wording in the UI and docs; `DOMAIN_WARNING`; the "vision cannot unlock" test |
| v1 regression | Low | Breaks the submitted prototype | No edits to existing modules; full suite on every change; feature flag defaults off |
| Scope creep toward 3D or thermal | Medium | Nothing finished | This document's "not in any plan" list |
