# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Next.js 16, React 19, Tailwind 4 (frontend) · FastAPI, Python 3.12 (backend) · EPyT-Flow / EPANET for hydraulic simulation · Recharts for data visualisation.

## Users

**Primary:** Hackathon judges evaluating the prototype — people who understand AI/ML and infrastructure tech but need the intelligence and clinical precision of the system to read immediately from the UI without a walkthrough.

**Secondary (simulated context):** Water-network operators and engineers who run a drinking-water distribution system and need to detect, diagnose, investigate, and act on hydraulic faults with warranted confidence.

## Product Purpose

AquaScope is an evidence-driven water-network fault diagnosis and active investigation system. It ingests pressure and flow telemetry, weighs competing explanations (leak vs. sensor fault vs. operational disturbance vs. demand anomaly), expresses calibrated uncertainty, and — its signature feature — recommends a single extra pressure reading that maximally separates the leading hypotheses, then updates the posterior on that reading. A remediation engine proposes, simulates, and verifies corrective actions behind a confirmation gate so no intervention is suggested without adequate evidence.

Success means: a judge or operator opens the dashboard and immediately understands that a principled, uncertainty-aware engineering system is running behind it — not a demo with made-up numbers.

## Positioning

The mechanism a competitor cannot copy without also building the physics/ML stack: uncertainty-aware diagnosis that **abstains** when evidence is insufficient, combined with an active-investigation loop that tells you *where to look next* and updates its belief from the simulated reading — all gated so no harmful action is ever recommended on ambiguous evidence.

## Operating Context

- Hackathon demo setting: judges walk through a 5-step guided scenario (pick problem → diagnosis → one extra reading → recommended action → verify outcome).
- Expert tabs for operators: Overview, Telemetry, Network Explorer, Diagnosis, Investigation, Remediation, Evidence, Experiments.
- All data are simulated (Net1 benchmark network, EPyT-Flow); nothing is validated on real utility data.
- Backend must be running at port 8077; frontend at port 3000. `NEXT_PUBLIC_API_BASE` overrides the backend URL.
- Sewer inspection workspace is a manually-only adjacent domain that must not cross into drinking-water diagnosis.

## Capabilities and Constraints

- **What is built:** Simulation, physics/residual diagnosis (Approach A), Random Forest diagnosis (Approach B, selected), hybrid stacker (Approach C), temperature-calibrated uncertainty, abstention threshold, active investigation (top-2 hypothesis separation + measurement simulation), remediation candidates with EPANET simulation and constraint checks, evidence/audit log, evaluation on 600 held-out scenarios.
- **Not production software:** no SCADA integration, no real-world field validation, no multi-network generalisation, no persistent user accounts.
- **Selected model:** Random Forest (Approach B). The hybrid stacker (C) did not meet the pre-registered +0.05 macro-F1 improvement rule at 15 % mismatch and is not the primary model — do not label it "selected" anywhere in the UI.
- **Confirmation gates are hard constraints:** the remediation engine acts only after a decisive confirming measurement or explicit operator confirmation. Gates must never be bypassed or weakened in the UI.
- **Metric caveats:** all headline figures (RF macro-F1 0.923, 0 % harmful actions, 98.5 % investigation resolution) are on simulated Net1 data, n=600, no confidence intervals; never present them as broad real-world performance.

## Brand Commitments

- Name: **AquaScope**
- Aesthetic: mature industrial engineering platform — SCADA-inspired, information-dense, restrained. Deep charcoal/navy backgrounds, neutral grey surfaces, cyan/blue accents, clean technical typography, thin borders, consistent spacing.
- **Hard prohibitions (from dashboard.md):** no purple-blue gradients, no excessive glassmorphism, no glowing borders on every panel, no floating particles, no animated water effects, no decorative 3D backgrounds, no oversized hero headings, no emoji navigation, no fake AI assistant chat, no fabricated statistics, no buttons without functional actions.
- Semantic colours only: blue/cyan = network info; green = verified normal; amber = warning/investigation; red = critical fault; grey = offline/unknown.

## Evidence on Hand

- Trained Random Forest model and evaluation artefacts in `backend/data/artifacts/`.
- Held-out test results (600 scenarios) in `backend/data/artifacts/`.
- Investigation v2 results in `backend/data/investigation_v2/investigation_v2_eval.json`.
- Net1 `.inp` hydraulic network in `backend/data/networks/`.
- Full dashboard design spec in `dashboard.md`.
- Architecture docs in `docs/architecture.md`, experiment results in `docs/experiments.md`.
- Screenshots of the redesigned UI in `redesign-*.png` at repo root.
- **No real utility data, no field photographs, no licensed CCTV sewer dataset.**

## Product Principles

1. **Evidence before action.** Every displayed value, diagnosis, alert, and recommendation must trace to AquaScope Core or be explicitly labelled demonstration data. Nothing fabricated.
2. **Uncertainty is a feature.** Abstention and calibrated confidence are core outputs, not edge cases to hide. The UI must surface them clearly.
3. **Precision over decoration.** The interface earns trust through accuracy and restraint — not visual effects or generic dashboard patterns.
4. **The guided path and the expert path coexist.** A judge must be able to follow a 5-step walkthrough; an operator must be able to reach every expert view without friction.
5. **Gates hold.** Confirmation requirements in investigation and remediation are non-negotiable constraints that the UI reinforces, never softens.

## Accessibility & Inclusion

No product-specific accessibility standard was established. Semantic colour usage (not colour-only communication) is required by the brand constraint above.
