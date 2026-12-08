# AquaScope: Dataset and Licence Decision

Checked 2026-12-03. **Nothing was requested, downloaded or trained.** The Sewer-ML request form asks for the owner's email, organisation, department and country, and for acceptance of terms. Submitting it is the owner's action, not mine.

## 1. Sewer-ML: gate status

| Question | Finding | Source |
|---|---|---|
| How access is requested | Google Form linked from the project page | [project page](https://vap.aau.dk/sewer-ml/) → [form](https://forms.gle/hBaPtoweZumZAi4u9) |
| What the form requires | Email, Organisation, Department, Country (all required), and "Do you accept the dataset terms." (Yes/No) | form |
| **Licence** | Form text: "licensed under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0) license … must not be used for commercial purposes." | form |
| Citation requirement | Any publicly available text using it must cite Haurum & Moeslund, CVPR 2021 | form |
| Separate "terms of use" | The form asks you to accept "the dataset terms", **but the terms text itself is not shown on the form** | form. **Unresolved**: obtain the full terms before accepting |
| Redistribution | Not stated on the form. CC BY-NC-SA *permits* non-commercial redistribution with attribution and share-alike, but the extra terms may restrict it | **Unresolved** |
| Data-use logging | The provider stores the submitted info, and processed parts may be shared within the ASIR project | form |
| Split construction | "We randomly select videos until 80% of all annotations are in the training split…"; "no images from the same pipe are present between splits": **video- (and pipe-)disjoint** | [paper](https://arxiv.org/abs/2103.10895) |
| Video/pipe IDs in metadata | Not stated in the paper text read. **Must check the actual CSVs after access** | **Unresolved** |
| Labels | Image-level multi-label, 17 classes + water level (VA). One frame extracted per inspector annotation; labels within 0.3 m behind / 1.0 m ahead are merged; normal frames via heuristic rules | paper |
| Size | 1,300,201 images (690,722 normal, 609,479 defective) from 75,618 videos, 3 Danish utilities, 2011–2019 | paper + project page |
| Official metrics | F2-CIW (class-importance-weighted F2) and F1-Normal | paper |
| Code repo | Two guessed GitHub URLs returned 404; the code location must be taken from the project page | **Unresolved** |
| Domain | Danish gravity sewers (main and lateral). **Not drinking-water mains** | paper |

### What CC BY-NC-SA 4.0 means here (not legal advice)
- **NonCommercial:** a hackathon demonstration by students is very likely non-commercial. **If AquaScope is later pitched or used commercially (a startup, a paid pilot), a model trained on Sewer-ML becomes a licensing problem.** Whether trained weights are "adapted material" under CC is legally unsettled; treat the weights as restricted.
- **ShareAlike:** adapted material (e.g. a derived label file, possibly weights) must carry the same licence.
- **Attribution:** cite the paper in the README, the UI model card and the slides.
- **Practical rules:** no Sewer-ML images or weights committed to the public repo; show at most a few example images in the demo with attribution; the model card states CC BY-NC-SA and "non-commercial".

### Decision recommendation
**Conditionally GO for a non-commercial hackathon demo**, after three owner steps:
1. Read and accept the full terms.
2. Confirm the project is non-commercial for now.
3. Accept that the sewer classifier cannot be part of any commercial product without a separate licence.

If any step fails: **NO-GO for the classifier.** The sewer workflow ships without one (manual findings plus quality gate).

## 2. Other datasets: reassessed

| Dataset | Adds measurable value? | Decision |
|---|---|---|
| QV-Pipe / CCTV-Pipe ([qvpipe](https://videopipe.github.io/qvpipe/index.html), [cctvpipe](https://videopipe.github.io/cctvpipe)) | Yes, as an **independent OOD test set** (different country, equipment and annotators). Licence not stated; "copyright form for academic research" | **Postpone.** Request only if E1 is running and time allows |
| VIP ([Zenodo](https://zenodo.org/records/21990467)) | No for either target domain (insulated industrial pipe exterior) | **Drop** |
| IR leak set (GitHub, 93 images) | No: paid, no licence | **Reject** |
| VT corrosion, Mendeley, Kaggle, Roboflow | Off-domain or unverified provenance | **Reject** |
| TUBERS (EU 101070115) | No dataset published on [CORDIS](https://cordis.europa.eu/project/id/101070115/results) | Not available |
| Drinking-water internal imagery | None found publicly | **Gap.** No image work in Domain A |
| Defect↔confirmed-leak outcome data | None found | **Gap.** No visual leak claims anywhere |

## 3. Dependencies: existing (verified from installed package metadata)

| Package | Version | Licence |
|---|---|---|
| epyt-flow | 0.17.4 | MIT |
| EPANET (via EPyT) | — | public domain / MIT per [EPA](https://epa.gov/water-research/epanet). The Net1 file has no explicit licence statement found |
| fastapi 0.165.0, pydantic 2.14.4 | | MIT |
| scikit-learn 1.9.1, numpy 2.5.5, pandas 3.1.1, scipy 1.18.1, joblib, networkx, uvicorn, starlette | | BSD-family |
| matplotlib 3.11.2 | | PSF-based (matplotlib licence) |
| next 16.4.6, react 19.3.0, recharts 3.11.0, tailwindcss 4.3.3 | | MIT |
| remotion 4.0.547 (demo-video only) | | **Remotion licence**: free for individuals, non-profits and companies of up to 3 employees; company licence above that (`demo-video/node_modules/remotion/LICENSE.md`) |
| puppeteer-core | 25.18.1 | Apache-2.0 |

No copyleft dependency is present today.

## 4. Dependencies: proposed for Domain B

| Candidate | Code licence | Weights licence | Notes |
|---|---|---|---|
| PyTorch + torchvision | BSD-3 | **No explicit licence on the pretrained weights**; the torchvision docs note that pretrained models may have their own terms ([forum](https://discuss.pytorch.org/t/license-clarification-for-torchvision-resnet50-weights-and-fine-tuned-checkpoints/225542), [docs](https://docs.pytorch.org/vision/master/models.html)) | ImageNet-1k weights may inherit ImageNet's research-only terms |
| timm | Apache-2.0 | **Varies per checkpoint.** Some model cards say Apache-2.0; some weights are CC BY-NC 4.0 ([timm docs](https://huggingface.co/docs/timm/v1.0.13/models)); a maintainer says weights are likely governed by the dataset licence ([discussion](https://github.com/huggingface/pytorch-image-models/discussions/239)) | Pick one checkpoint and record its model-card licence |
| Ultralytics YOLO | **AGPL-3.0**, covering trained models too ([Ultralytics](https://www.ultralytics.com/license)) | same | **Do not adopt** without owner approval. Detection labels don't exist in Sewer-ML anyway |
| OpenCV | Apache-2.0 (to verify for the exact wheel) | — | Optional: pillow + numpy (already installed) cover the quality gate |

**Runtime fit:** torch is not installed. The RTX 3050 6 GB (checked with `nvidia-smi`) is adequate for fine-tuning a ResNet-50 or ConvNeXt-Tiny class model at 224 px with mixed precision. Actual throughput must be measured, not assumed. Install into a separate optional requirements file; `requirements.lock.txt` stays untouched.

**Combined licence picture for a Domain B model:** Sewer-ML (NC-SA) plus ImageNet-pretrained weights (research terms likely) gives a model usable for **non-commercial research and demonstration only**. This must be stated on the model card.

## 5. Missing repository LICENSE
The repo is public with no licence, so by default all rights are reserved and others may not legally reuse it. It does not block a hackathon. It does matter for:
- ShareAlike obligations if derived Sewer-ML artefacts are ever published;
- compatibility if any AGPL code were added (not recommended);
- judges who check for open-source hygiene.

**Owner decision:** choose a licence (e.g. MIT or Apache-2.0 for code), and keep dataset-derived artefacts out of the repo regardless.

## 6. Unresolved
1. The full Sewer-ML terms text (not shown on the form).
2. Whether the Sewer-ML CSVs expose video or pipe IDs.
3. The licence of the specific pretrained checkpoint chosen.
4. Whether the project will ever be commercial (this decides Sewer-ML usability).
5. The repository licence choice.
