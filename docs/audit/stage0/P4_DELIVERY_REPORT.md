# P4 Delivery Report: UI for evidence, v1 vs v2, and the sewer workspace

Date: 2026-12-08. Base `312cf37`; working-tree changes only. **Nothing committed or pushed.**

Simulated on EPANET Net1. Every number shown in these views comes from the API; none is hard-coded.

## Headline
- Three new things in the UI: an **Evidence** tab (timeline of every record for the current scenario), a **v1 vs v2 measurement comparison** in the Investigation tab, and **held-out v1 vs v2 results with 95% CIs** in the Experiments tab. Plus the **Sewer** tab for P3.
- Each tab's content is wrapped in an error boundary: a crash in one view shows a message and a "Try again" button instead of blanking the app.
- v1 stays the primary measurement method everywhere. v2 is labelled "Experimental method." and only offers an optional reading at its junction when that junction is also a v1 candidate (the unchanged gate still decides).

## Not done
| Item | Status | Note |
|---|---|---|
| Separate HypothesisPanel | Not built | The existing Diagnosis view already shows every hypothesis with supporting and contradicting evidence; a second panel would duplicate it. |
| A6 (two sequential readings) | NOT IMPLEMENTED | Optional stretch; not planned. |
| Sewer classifier UI | UNAVAILABLE | Blocked with P3c; the tab shows `MODEL_UNAVAILABLE`. |

## 1. Files created
| File | Lines | Purpose |
|---|---|---|
| `frontend/src/components/EvidenceTimeline.tsx` | 75 | Evidence tab: reads `/api/audit/{scenario}`; shows kind, origin (simulated / model-generated / manual), summary, limitations and the retention note. |
| `frontend/src/components/MeasurementCompare.tsx` | 76 | v1 vs v2 cards and a per-junction table: v1 separation, v2 decision value, cost, value − cost, and information gain marked "diagnostic" (not used to choose). Shows the declared cost and utility assumptions. |
| `frontend/src/components/V2Results.tsx` | 69 | Experiments panel: A0–A5g and oracle on the held-out fresh test set, for each gauge noise level; fractions, percentages, 95% CIs, the pre-registered gate and the paired difference. Says "v1 stays primary" only when the CI includes zero. |
| `frontend/src/components/SewerWorkspace.tsx` | 125 | Sewer tab: finding form, optional image quality check, inspection summary. If the backend flag is off it says so instead of failing. |
| `demo-video/scripts/smoke.mjs` | 52 | Headless browser smoke test: runs the Burst preset, opens all 10 tabs, computes v1 and v2 plans, and fails on any uncaught page error, error box or backend 5xx. |

## 2. Files modified
| File | Change |
|---|---|
| `backend/aquascope/investigation_v2.py` | New `GET /api/investigation_v2/results` (trimmed copy of `data/investigation_v2/investigation_v2_eval.json`; 404 if missing). `POST /api/investigation/{id}/v2` now serves **A5g**, the variant chosen on validation by the rule declared in the config before any run; it previously served the config default (A5, which failed: 29/240). The response gains a `variant` field. The config file is unchanged. |
| `frontend/src/lib/api.ts` | Types and client calls for audit, v2 plan, v2 results and the sewer routes. |
| `frontend/src/app/page.tsx` | Evidence and Sewer tabs; per-tab error boundary. |
| `frontend/src/components/InvestigationView.tsx`, `Experiments.tsx` | Render the new panels (2 lines each). |
| `README.md` | New routes, the sewer flag, new tabs, test count, smoke test. |

## 3. Verification (run 2026-12-08)
- `pytest -q`: **234 passed**. `regression_snapshot.py --check`: **PASS**.
- `eslint`, `tsc --noEmit`, `next build`: clean.
- `node scripts/smoke.mjs`: **passed** (all 10 tabs, no errors).
- Checked by hand in the browser on the Burst scenario (`abrupt_leak-5626327110`):
  - v1 recommends J-32. v2 (A5g) also recommends J-32: decision value 0.508 against cost 0.100.
  - The Evidence timeline lists every step: scenario, diagnosis, v1 and v2 recommendations, reading, confirmation, plan and verification.
  - The Experiments table matches the evaluation file. At 0.1 m gauge noise: A2 84/240, A5g 87/240, paired difference +1.3 points (95% CI −2.5 to 5.0). Switching to 0.2 m updates the table.
- The only console errors were connection-refused while the backend restarted, and the intended 404 for a sewer inspection with no findings yet.

## 4. Limitations
- The evidence log is append-only. Re-running the same preset adds new records under the same scenario id, so the timeline shows every run.
- v2 results are simulated outcomes on the hidden true network, not real-world validation.
