# AquaScope demonstration runbook

About 10 minutes. Everything shown is a simulation of EPANET Net1, not field data.

## Before the audience arrives

1. Start Main: `cd aquascope\backend` then `.venv\Scripts\python -m aquascope.serve --port 8077`.
2. Start 3D: `cd Aquascope-3D` then `npm run preview`. Open `http://localhost:4173` in Chrome.
3. Check that the top bar shows **"Main live"**. Open `aquascope\backend\data\live\reveal_key.txt` (the facilitator key)
   but keep it off screen.
4. Optional rehearsal: `node scripts\journey-probe.mjs %TEMP%\rehearsal 121 <key>` runs the full journey in about 10 s.

## The journey

| Step | Do                                                                                       | Say                                                                 |
| ---- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| 1    | Orbit the twin; open **Components**; select **Pipe 121**, then **Junction 22**, then **Pump 9** and **Tank 2** | "Net1's real topology: 9 junctions, a reservoir, a tank, a pump, 12 pipes. Values are Main's model; missing data is said to be missing." |
| 2    | Press play                                                                               | "This is Main's model of the normal network: expected flow, not measured." |
| 3    | Select a pipe → **Introduce leak…** → Large → **Run on AquaScope Main**                  | "I know where the leak is. Main doesn't: it only sees 6 instruments." |
| 4    | Play through day 2–3; point to the sensor housings changing colour                        | "This is all the operator sees: readings drifting from the model."  |
| 5    | **Investigate**                                                                          | "Main diagnoses, chooses where to measure, applies its confirmation gate and decides." |
| 6    | Read Main's findings and decision: act now, investigate or abstain                       | "When the evidence is weak, it says so and abstains from acting."   |
| 7    | Approve the action Main allows, or, if it says investigate, **Confirm a fault yourself** (a named operator assertion) and then approve, or **Abstain** | "The gate cannot be bypassed: acting on an unconfirmed diagnosis needs a named person." |
| 8    | Read the outcome; **Show the 24 h after the decision**; toggle **With the action / No action** | "Main simulated the decision on the true network. If it failed, it would say so." |
| 9    | Type the facilitator key → **Reveal**                                                     | "The truth was committed before the decision; the app checks that it was not changed afterwards." |
| 10   | Show the leak at its real onset, the policy comparison table and "matches the truth"      | Name honest misses too: an incorrect location is shown as incorrect. |
| 11   | **Replay from the start**, then **Reset**                                                 | "Reset deletes the session on Main."                                |

**Fault-free baseline:** Analysis → Fault Laboratory → Live on AquaScope Main → Fault type "Normal operation" → Run. Main
usually abstains. Sometimes it reports an ambiguous diagnosis: that is a real false-alarm risk; do not hide it.

## If something goes wrong

| Symptom                                          | Meaning / action                                                           |
| ------------------------------------------------ | -------------------------------------------------------------------------- |
| "Main: not running"; Introduce leak offers only the recorded run | Main is stopped. Start it, or use the recorded library run (labelled). |
| Red panel "AquaScope Main cannot be reached"     | Main stopped mid-session. Restart it. The session is gone ("restarted"); **Start over**. |
| "The session expired"                            | Idle for more than 30 min. Start over.                                     |
| "reveal key is missing or wrong"                 | Re-type the key. After 5 failures that session's reveal is locked: start a new session. |
| Black canvas                                     | WebGL unavailable. Use Display → quality Low, or another browser profile. Analysis pages still work. |

## Offline demo (no Main)

Analysis → Fault Laboratory → Scenario Library (98 Main-produced runs), or the Operator Exercise (Incident C,
facilitator reveal from `packages\incident-c\reveal\`).
