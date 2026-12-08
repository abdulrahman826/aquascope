# AquaScope: Risk Register

Likelihood and impact use H/M/L, as judged by the reviewer. They are not measured.

| # | Risk | L | I | Evidence | Mitigation | Owner decision? |
|---|---|---|---|---|---|---|
| R1 | Judges dismiss the results as "toy network" (Net1: 9 junctions) | H | H | `config.py` | Say it first; show the LeakDB / BattLeDIM awareness; stretch: LeakDB Net1 check | — |
| R2 | Novelty challenged by prior work (Mu et al. 2026 abstention + gating; Cholewa 2024 mobile sensor) | H | H | research audit | Cite them on a slide; claim only the narrow measurement-before-action contribution | — |
| R3 | Headline number misread (98.5% is 132/134 conditional scenarios) | H | M | `artifacts/evaluation.json` | Always show the denominator | — |
| R4 | "Physics + ML hybrid" wording is inaccurate; the deployed model is RF | M | M | `artifacts/selection.json` | Reword: "RF classifier; physics for localisation, evidence and measurement planning" | Yes (pitch wording) |
| R5 | Weak leak localisation top-1 (42.5%) exposed by a judge | M | H | `docs/known_limitations.md` | Frame it as the reason the measurement step exists; show the after-measurement resolution with its denominator | — |
| R6 | Sewer-ML access delayed or declined | H | M | form-based access | Ship the sewer workflow without a classifier (P3b) | Yes |
| R7 | Sewer-ML NC-SA licence conflicts with future commercial use | M | H | form text | Model card + README notice; no weights in repo | Yes |
| R8 | Pretrained weights carry unclear or research-only terms | M | M | torchvision/timm sources | Choose one checkpoint with an explicit model-card licence | Yes |
| R9 | Accidental cross-domain fusion creeps in | M | H | previous plan proposed it | Schema-level domain validation and an import-graph test | — |
| R10 | v1 regression while adding features | M | H | — | No edits to core modules; regression snapshot; 181 tests | — |
| R11 | Frontend breaks live, with no automated UI tests | M | H | no frontend tests | Puppeteer smoke journey before each demo; offline rehearsal | — |
| R12 | Live demo latency (step 4 takes ~5–10 s per `DEMO.md`) | M | M | `DEMO.md` | Warm-up click; pre-recorded fallback video (exists: `submission/AquaScope_ZeroOne_demo.mp4`) | — |
| R13 | Public repo has no LICENSE | H | L–M | repo root | Owner picks a licence | Yes |
| R14 | Dataset images or weights committed by mistake | L | H | — | `.gitignore` entries before any download | — |
| R15 | Scope creep (3D twin, thermal, LLM) consumes the sprint | H | H | brief history | Gates in the roadmap; "not built" list | — |
| R16 | Investigation v2 shows no gain on Net1 | M | M | small network | Report it honestly; it is still a valid negative result; v1 stays | — |
| R17 | torch install breaks the backend venv | L | M | — | Separate venv / optional requirements file | — |
| R18 | Overclaiming in video, PDF or slides ("detects leaks in real cities") | M | H | earlier materials are mostly careful | Wording checklist (demo strategy doc) | — |
| R19 | Submitted materials out of sync with the repo (2 commits unpushed) | H | L | `git branch -vv` | Push after approval | Yes |
