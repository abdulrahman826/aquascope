# AquaScope Vision: Dataset Audit

Status: **audit of public sources only.** No dataset has been downloaded, requested or inspected locally. Facts come from the dataset pages, which were read on 2026-12-03. "Not stated" means the page did not say. **Unverified** means the page could not be read (blocked or rendered by JavaScript) and the claim must be checked by a human before use.

Each label format below is what the page **claims**. The rule in the brief, "verify actual label formats", requires opening the real files after access is granted. That check is step 1 of the roadmap and has **not** been done.

---

## 1. Summary table

| Dataset | Domain | Size | Labels (as stated) | Licence | Access | Verdict |
|---|---|---|---|---|---|---|
| **Sewer-ML** | Sewer CCTV, 3 Danish utilities | 1,300,201 images from 75,618 videos | Image-level multi-label, 17 classes, derived "based on a set of heuristic rules" from inspector annotations | **Not stated** on project page | Google request form | **Primary candidate** (internal) |
| **QV-Pipe** (VideoPipe) | Urban pipe CCTV video | 9.6k videos, >55 h | Video-level multi-label, 1 normal + 16 defect classes, 1–5 labels per video | Not stated; "copyright form for academic research" | Via CodaLab competition + form | OOD / secondary test only |
| **CCTV-Pipe** (VideoPipe) | Urban pipe CCTV video | 575 videos, 87 h | One annotated frame per defect, 16 classes | Not stated; same copyright form | Via CodaLab competition + form | Frame-sampling research; postpone |
| **VIP** | Insulated industrial pipelines, 7 European sites | 3,400 images | Bounding boxes, 2 classes (hole, open insulation); file format not stated | CC BY 4.0 shown in the Zenodo record, **plus** a separate signed licence agreement | Written request + signed agreement emailed to the dataset owner | External RGB, conditional, low relevance to buried mains |
| **IR water-pipe leakage** (lonlonago, GitHub) | Infrared, "water pipe leakage" | 93 images, 640×640 | 1 class "leak", 265 boxes, VOC + YOLO | **None stated** | **Paid** ($89 via Stripe); only previews are public | **Reject** |
| **VT Corrosion Condition State** | Bridge steel corrosion | 440 images, 4 classes (from search snippets) | Semantic segmentation (from search snippets) | **Unverified** (page returned 403) | data.lib.vt.edu, DOI 10.7294/16624663 | Off-domain; postpone |
| **Mendeley kcyn4nhv2c** | Unknown (corrosion, per earlier search) | Unknown | Unknown | **Unverified** (JavaScript page) | Mendeley Data | Unknown; do not use until checked |
| **Kaggle "Pipeline Defect Dataset"** | Unknown | Unknown | Unknown | **Unverified** (JavaScript page) | Kaggle | Unknown; do not use until checked |
| **TUBERS (EU 101070115)** | Pipe inspection robots | n/a | Deliverable D7.1 is titled "Visual and Ultrasonic Datasets for leak and corrosion detection" | n/a | CORDIS results page lists **no dataset**, only a poster and a paper | **Not available** |
| Roboflow Universe pipe sets | Mixed | Small | Boxes | Per-project, often unclear | Open | Not recommended: unknown provenance and annotation quality |

**Gap:** no public **internal** image dataset for **pressurised drinking-water mains** was found. A dedicated search returned sewer datasets only.

---

## 2. Per-dataset notes

### 2.1 Sewer-ML (primary candidate)
- **Source:** https://vap.aau.dk/sewer-ml/ ; paper arXiv:2103.10895 (CVPR 2021).
- **Stated facts:**
  - Split: 1,040,129 train / 130,046 val / 130,026 test.
  - 17 defect classes, annotated "following the Danish sewer inspection standard, *Fotomanualen*".
  - The page says "we do not manually balance the defect classes".
  - It also says "the sewer defect classification problem is not yet solved". The worst-recognised classes are OS and RB.
- **Licence: not stated on the project page.** The page links to a request form, and the form's terms were not read. **Action:** read the terms in the form or the download before any use. Assume non-commercial and research-only until shown otherwise.
- **Annotation quality:** labels were extracted from inspector reports by heuristic rules, not re-annotated per image. Expect label noise, especially for a defect that is visible in some frames of a video but not in others.
- **Split risk:** the page does not say whether the official split is disjoint by video or by pipe. **Action:** after download, check whether the metadata includes video or inspection IDs. If it does, verify that the splits do not share any video. If it does not, the leakage risk cannot be ruled out, and this must be stated with every result.
- **Domain relevance:** Danish **gravity sewers**: concrete and clay pipes, wastewater, roots, deposits, infiltration. **This is not equivalent to pressurised drinking-water mains** (ductile iron, PVC, AC, internal tuberculation, no roots), and it must never be presented as such.
- **Practicality on this machine:** the full set is large. Plan on a **video-grouped subset**. Check the download size before committing.

### 2.2 QV-Pipe / CCTV-Pipe (VideoPipe, ICPR 2022)
- **Sources:** https://videopipe.github.io/qvpipe/index.html, https://videopipe.github.io/cctvpipe.
- QV-Pipe:
  - Split is video-level train/test at 2:1.
  - Stated as "natural long-tailed".
  - Video lengths range from 0.7 s to 385.2 s.
- CCTV-Pipe:
  - Average video duration is 545 s.
  - Per-class counts range from 8 to 2,770.
  - Labels mark a single frame per defect, not segment boundaries.
- **Licence:** not stated; access requires signing a "copyright form for academic research".
- **Use:** an **out-of-distribution test** for a Sewer-ML-trained model, from a different country, equipment and annotation protocol. The 16 classes are not listed on the pages, so a label mapping to Sewer-ML can only be built after access, and it may be partial.

### 2.3 VIP (external RGB)
- **Source:** https://zenodo.org/records/21990467.
- The record shows CC BY 4.0 in its Rights field. It *also* requires a signed licence agreement, and says "All requests for access to/use of the dataset must be submitted in writing by researchers". **Treat it as research-only until the agreement text has been read.**
- Bounding boxes for 2 classes. The keywords mention "Semantic Segmentation", but the description says boxes only, so whether masks exist is **unverified**.
- **Relevance:** insulated industrial pipe exterior. Most water mains are buried, so external RGB applies only to exposed assets. Low priority.

### 2.4 Thermal
- The only dataset found that is specific to water-pipe leaks is the paid 93-image GitHub set. It has no licence, and its title says "93 Categories" while its README says 1. **Rejected.**
- **Physics caveat for any future thermal work:** a surface thermal anomaly is caused by water temperature, soil moisture, shading, buried services or pavement. A thermal anomaly is not a leak until confirmed independently. This is consistent with the brief's own rule.

### 2.5 Corrosion
- The VT bridge-steel set and the Mendeley set are **off-domain** (atmospheric corrosion on exposed steel) and **unverified**. Internal tuberculation in iron mains looks different. Postpone.

---

## 3. Cross-cutting limitations

1. **Sewer ≠ drinking water.** Every internal-vision result is a sewer result. The API will carry a `domain` field and emit `DOMAIN_WARNING` for anything not marked `sewer`.
2. **No defect→leak ground truth anywhere.** No dataset pairs imagery with confirmed leak or no-leak outcomes. Fusion likelihoods are therefore assumptions (see the integration and evaluation documents).
3. **No imagery mapped to Net1.** Any fusion experiment is semi-synthetic and must be labelled as such.
4. **Licences are mostly unverified.** No dataset was found with a plain open licence and open access. Until the terms are read, treat everything as research-only and non-redistributable. **Do not commit any dataset images to the public GitHub repo.**
5. **Frame correlation.** Neighbouring frames from one video are near-duplicates. Random frame-level splits inflate every metric, so splits must be grouped by video or inspection (see the evaluation protocol).

## 4. Actions before any training (human steps)

- [ ] Submit the Sewer-ML request form, and record the licence terms shown there.
- [ ] Read the VIP licence agreement `.docx` before signing.
- [ ] Decide whether the QV-Pipe/CCTV-Pipe academic copyright form is acceptable.
- [ ] After download: open the real label files, record the actual schema, and check for video or inspection IDs and for split disjointness.
- [ ] Add `backend/data/vision/` to `.gitignore` before the first download.
