# P3 Delivery Report: Sewer inspection workspace (manual-only)

Date: 2026-12-08. Base `312cf37`; working-tree changes only. **Nothing committed or pushed.** Status of the feature: **MANUAL-ONLY.** Automatic classification: **UNAVAILABLE** (P3c blocked, see below).

## Headline
- A separate sewer domain (Domain B) for recording and reviewing **visible sewer defects** by hand. It is behind the feature flag `AQUASCOPE_SEWER=1` and is **off by default** (routes return 404).
- Sewer findings never enter drinking-water diagnosis. There is no sewer-to-water fusion endpoint. The sewer package imports only `audit` and `evidence`; a test checks this import graph in a clean subprocess.
- Every output carries "Visible sewer defect." (or "No visible defect recorded."), "Human review required." and "Not evidence about drinking-water pipes." Nothing claims that a visible defect proves an active leak.

## Blocked and not done
| Item | Status | Why |
|---|---|---|
| P3c automatic defect classifier | **BLOCKED** | Needs the Sewer-ML dataset, whose licence terms must be accepted by the owner. I did not accept terms, download data or train anything. `/api/sewer/classify` returns `MODEL_UNAVAILABLE`. |
| Retention policy | **UNRESOLVED** | Owner decision. Records are kept until deleted manually; the API says so. |

## 1. Files created
| File | Lines | Purpose |
|---|---|---|
| `backend/aquascope/sewer/__init__.py` | 1 | package |
| `backend/aquascope/sewer/quality.py` | 64 | Image quality gate: decode (8 MB / 40 MP limits), grayscale, brightness, contrast, sharpness (Laplacian variance). Thresholds declared a priori (min side 64 px, brightness 25–230, contrast ≥ 12, sharpness ≥ 20), **not calibrated on sewer imagery**. Returns `OK` or `ABSTAIN_QUALITY` with reasons. The image is not stored. |
| `backend/aquascope/sewer/aggregate.py` | 59 | Inspection summary. Excludes quality-abstained findings; merges consecutive findings of the same defect on the same asset within 1 m chainage or adjacent frames. Status: `ABSTAIN_QUALITY`, `DEFECT_CLASSES_PRESENT`, `AMBIGUOUS`, `NO_DEFECT_FOUND`. |
| `backend/aquascope/sewer/router.py` | 83 | `/api/sewer/health`, `/quality`, `/classify`, `/findings`, `/inspections/{id}`. Findings are written to the existing append-only evidence log (domain `sewer`, origin `manual`), operator id stored only as the salted pseudonym; a failed audit write returns 503 instead of pretending success. |
| `backend/tests/test_sewer.py` | 104 | 11 tests: flag off → 404; import graph; health and classify; quality gate (good, dark, too small, blurred, bad base64, non-image); merging; every summary status; all-abstained; invalid defect code and negative chainage → 422; unknown inspection → 404; operator pseudonymised. |

## 2. Files modified
| File | Change |
|---|---|
| `backend/aquascope/evidence.py` | `SewerManualFinding` gains optional `defect_code` (fixed vocabulary), `frame_index`, `image_quality`. Existing fields and records unchanged. |
| `backend/aquascope/api.py` | Router included only when `AQUASCOPE_SEWER=1`. CORS exposes `x-aquascope-audit` so the browser can read it. No handler changed. |

**Not touched:** `diagnosis.py`, `investigation.py`, `simulation.py`, the `remediation/` package and `HYDRAULIC_UNLOCK_STATUSES` (empty `git diff` on these paths).

## 3. Verification (run 2026-12-08)
- `pytest -q`: **234 passed** (223 before + 11 new).
- `scripts/regression_snapshot.py --check`: **PASS**.
- Live in the browser with the flag on: two crack findings at 12.0 m and 12.8 m on SW-7 merged into one observation "12–12.8 m, 2 findings", status `DEFECT_CLASSES_PRESENT`; a generated all-black image returned `ABSTAIN_QUALITY` (too dark, too little contrast, blurred).

## 4. Limitations
- Quality thresholds are declared, not validated on real sewer footage.
- The 1 m merge distance is a declared assumption.
- No real sewer data was used anywhere; the workspace records what a human inspector enters.
