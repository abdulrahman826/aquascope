# AquaScope: Implementation Roadmap

**Status: plan only, awaiting owner approval. No code has been changed.** Effort is in focused developer-days for one person on this machine. These are estimates, not promises. Each priority has an acceptance gate, and the next priority does not start until the gate passes.

## Minimum viable competition build vs stretch

| | Minimum (≈ 6–8 dev-days) | Stretch (≈ +5–8 dev-days) |
|---|---|---|
| Domain A | P0 + P1 + P2 (EIG-with-cost recommender, evaluation vs v1, CIs, honest citations) | Sequential 2-measurement investigation; LeakDB Net1 external check |
| Domain B | Sewer review workspace with manual findings, quality gate and audit (no classifier) | Sewer-ML classifier with calibration, conformal sets and OOD, **if** the licence gate passes |
| UI | Command-centre restyle of existing tabs; evidence timeline; experiments dashboard; rehearsed guided demo | Sewer CCTV workspace with model output; polished motion |
| Not built | 3D twin, thermal, external RGB, cross-domain fusion, real-equipment control | — |

---

## P0: stabilise and rehearse (0.5–1 day)
- **Change:** nothing, unless a reproducible defect is found.
- **Do:**
  - clean-clone startup test, following `DEMO.md`;
  - `pytest` (181 passing today);
  - `next build` (not yet verified);
  - `backend/scripts/sweep_journey.py 0` (the existing 4-button check);
  - two timed demo rehearsals.
- **Push the 2 unpushed commits** (owner approval needed).
- **Acceptance:** a cold start-to-demo works on this laptop with no network access beyond localhost; all checks are green.
- **Risks:** `next build` errors surface. **Rollback:** none needed.

## P1: shared evidence contract, domain isolation, audit (1.5–2 days)
- **New files:**
  - `backend/aquascope/evidence.py` (`EvidenceRecord`, validation, sha256);
  - `backend/aquascope/audit.py` (append-only JSONL writer, fail-visible);
  - `backend/aquascope/audit_router.py` (`GET /api/audit/{subject}` timeline);
  - `backend/tests/test_evidence.py`, `test_audit.py`, `test_invariants.py`.
- **Files changed (minimal):**
  - `api.py`: one `include_router` line, plus calls that *record* existing outputs after they are computed; return values unchanged;
  - `remediation/router.py`: persist the operator id and note into the audit log.
- **Tests:**
  - schema;
  - `domain` validation (422);
  - invariant asserts (`HYDRAULIC_UNLOCK_STATUSES`; `from_diagnosis` never CONFIRMED);
  - regression snapshot of existing route payloads for fixed seeds;
  - audit-failure path.
- **Acceptance:** 181 existing tests plus the new ones pass; snapshot identical; every Domain A step appears in the timeline with `origin="simulated"` where applicable.
- **Risks:** response-shape drift. **Rollback:** revert the single router line plus the new files.

## P2: stronger drinking-water investigation (2–3 days)
- **New files:**
  - `backend/aquascope/investigation_v2.py`: K-hypothesis expected decision value, a cost table, a stop rule. It reuses `physical_states`, `_predict`, `hypothesis_run`; `investigation.py` is not edited;
  - `backend/aquascope/eval_investigation.py`: systems A0–A5 from the evaluation plan, bootstrap CIs;
  - `backend/data/artifacts/investigation_v2_eval.json`;
  - tests.
- **New route:** `POST /api/investigation/{sid}/v2`. v1 stays.
- **Acceptance:** the evaluation plan's gate for replacing v1 in the demo. If it fails, v2 stays as an "experimental" comparison and the result is reported honestly.
- **Risks:**
  - K-way re-simulation is slower (each hypothesis is an EPANET run; the cache exists);
  - the gain over v1 may be nil on a 9-junction network.
- **Rollback:** delete the route; v1 untouched.

## P3: sewer domain (gated)
- **P3a (0.5 day, owner):** read the full Sewer-ML terms, accept or decline, submit the form. Choose the repo licence.
- **P3b (1.5 days, no ML):**
  - `backend/aquascope/sewer/` with `contract.py`, `quality.py` (pillow + numpy), `aggregate.py`, `router.py` (`/api/sewer/*`, feature flag `AQUASCOPE_SEWER=1`);
  - manual findings;
  - an audit hook;
  - tests, including "sewer imports nothing from remediation".
  - Ships regardless of the licence outcome.
- **P3c (3–4 days, only if P3a = accept and data arrives):**
  - `backend/requirements-sewer.txt` (torch, torchvision, pinned after an install test) in a separate venv;
  - verify the CSV schema and IDs;
  - subset; baselines; calibration; conformal; model card; `model.py` with lazy import and a `MODEL_UNAVAILABLE` fallback.
  - Weights and data stay in gitignored `backend/data/sewer/`.
- **Acceptance (P3c):** the evaluation plan's E1 items are done with CIs by video; the model card states the licence and the sewer-only scope.
- **Risks:** access delay (high); the torch install; time sink.
- **Rollback:** the feature flag off; the sewer package is independent.

## P4: product experience and presentation (2–3 days, overlaps P2/P3)
- **Files changed:**
  - `frontend/src/app/page.tsx` (tab structure);
  - `globals.css` (design tokens);
  - existing components restyled.
- **New components:**
  - `IncidentBoard`, `HypothesisPanel` (from the existing diagnosis payload);
  - `EvidenceTimeline` (P1 audit);
  - `MeasurementCompare` (v1 vs v2 candidates, with the cost assumptions shown);
  - `SewerWorkspace` (P3);
  - an Experiments dashboard upgrade (CI bars, denominators).
- **No new UI dependencies.** Recharts, Tailwind and the SVG `NetworkMap` are enough.
- **Tests:** add Playwright? **No**: it is a new dependency. Instead, extend the existing `demo-video/scripts/capture.mjs` journey (puppeteer-core, already installed) as a smoke test.
- **Acceptance:** the guided demo runs end to end in under 4 minutes; no element claims more than the evaluation supports (checked against the [demo strategy](AQUASCOPE_DEMO_AND_JUDGING_STRATEGY.md) wording list).
- **Rollback:** git revert of the frontend commits; the backend is unaffected.

## Ordering and parallelism
P0 → P1 → P2, and P4 can start once P1's timeline API exists. P3a (owner action) should happen **today**, because access latency is the longest pole. P3b can run in parallel with P2.

## Explicitly postponed
- 3D digital twin.
- Thermal or external-RGB imagery.
- Any sewer→drinking-water fusion.
- Multi-network retraining.
- Authentication.
- A real SCADA connector.
- LLM components.
- Live control of anything.
