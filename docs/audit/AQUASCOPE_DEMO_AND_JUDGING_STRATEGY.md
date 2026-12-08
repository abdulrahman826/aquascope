# AquaScope: Demo and Judging Strategy

## 1. Live demonstration sequence (target 5 minutes, with fallback)

| t | Screen | Point made | Proof shown |
|---|---|---|---|
| 0:00 | Incident board | "An alarm. Leak, sensor, pump, valve or demand? Where?" | Live telemetry with residuals |
| 0:40 | Hypothesis panel | It ranks competing explanations, with evidence for and against each | `diagnosis.evidence` lists, calibrated probabilities |
| 1:20 | Abstention | "It's sure there's a leak but not which pipe, so it says so" | Status `AMBIGUOUS` / not confirmed |
| 1:50 | Measurement compare | "Where to measure, and what it costs." v1 vs v2 candidates, with the cost table visible | Predicted readings per hypothesis, separation / decision value |
| 2:40 | Simulated reading | The reading resolves it; the evidence timeline updates; the confirmation gate opens | Audit timeline entry with `origin=simulated` |
| 3:10 | Remediation | Every option simulated; unsafe ones rejected; "SIMULATION ONLY" label | Constraint table |
| 3:40 | Broken-sensor case (fast) | "Blames the sensor, so no digging" | — |
| 4:00 | Experiments dashboard | Safety-vs-action trade-off with CIs and denominators; v1 vs v2 vs gate-only | Charts with provenance captions |
| 4:30 | Sewer workspace (only if P3 is done) | A separate domain: image quality gate, prediction set or abstain, human review. "Not leak evidence, not drinking water" | Model card with licence |
| 4:50 | Limits slide | Net1, simulation-only, advisory-only, prior work cited | — |

**Fallback:** if anything stalls for more than 10 s, switch to the recorded video (`submission/AquaScope_ZeroOne_demo.mp4`) at the matching scene. Warm up the backend with one Burst-pipe run before going on stage (`DEMO.md`).

## 2. Likely judge questions and honest answers

| Question | Honest answer |
|---|---|
| "Is this tested on real data?" | No. All results are simulated on EPANET Net1, with model mismatch up to 15%. We name the next step: LeakDB / BattLeDIM, then a utility pilot. |
| "Net1 is tiny. Does it scale?" | Unknown. Net1 has 9 junctions; investigation cost grows with the number of hypotheses; we have not tested larger networks. |
| "What's new? Mu et al. 2026 already abstains and gates excavation." | They show gate-based abstention at scale with a real repair replay. Our focus is the step before acting: which single portable measurement to take next, and at what cost, so the gate opens more often without more wrong actions. [Only say this after P2 shows it.] |
| "98.5%? Really?" | That is 132 of the 134 test scenarios where the truth was one of the two hypotheses compared and a measurement location existed. A random node gives 81.7% on the same subset. |
| "Localisation accuracy?" | Top-1 pipe before measurement is 42.5%. That weakness is why we measure before acting. |
| "Is it ML or physics?" | The deployed classifier is a random forest on residual features. The physics model localises, explains, predicts readings and tests actions. The hybrid stacker did not pass our pre-set selection rule, so we don't ship it. |
| "Can it close valves?" | No. It has no connection to equipment; actions are simulation results for an operator. |
| "Why not just act on the top guess?" | On 240 simulated hydraulic-fault scenarios, acting on the top guess was ineffective or harmful 33.8% of the time; our gated pipeline was 0%, but it acted on only 35% of faults. That trade-off is deliberate. |
| "Does the CCTV model detect leaks?" | No. It flags visible sewer defect classes for human review. Sewer-ML is gravity-sewer data under CC BY-NC-SA; it says nothing about drinking-water mains. |
| "How are probabilities calibrated?" | Temperature scaling on validation. The test ECE is in the Experiments tab; calibration on real data is unknown. |

## 3. Wording checklist (use / avoid)

| Use | Avoid |
|---|---|
| "in simulation on EPANET Net1" | "in real networks", "deployed" |
| "recommends", "advisory" | "controls", "automatically fixes" |
| "selective / abstains" | "never wrong" |
| "visible sewer defect" | "leak detected" from images |
| "we found no prior work combining X" | "first ever", "novel" (unqualified) |
| "RF classifier + physics model" | "hybrid AI" (the hybrid is not deployed) |
| exact n and denominators | percentages without n |

## 4. What wins and what loses (reviewer view)
- **Wins:**
  - a working end-to-end loop that refuses to act without evidence, shown live;
  - one clear quantitative trade-off chart with CIs;
  - prior work named before a judge raises it;
  - a polished, calm interface.
- **Loses:**
  - a stage claim that a judge can falsify from the repo (the "hybrid" wording, the unconditioned 98.5%);
  - a flashy feature (3D, thermal) with no evaluation behind it;
  - a demo crash with no fallback.
