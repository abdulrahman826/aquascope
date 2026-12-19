# Demo runbook (about 10 minutes)

Everything shown is **simulated** (EPANET model of a synthetic 74-junction city). Say so first.

## Before the audience arrives
1. Start the stack (see `DEPLOYMENT_AND_SETUP.md`). Create three accounts: `operator1` (operator), `engineer1` and `engineer2` (engineer), plus the admin from the environment.
2. `GET /api/city/health` shows `status: ok`, `neural_model: available`, `data_source: SIMULATED`.
3. Open `http://localhost:3000`; you land on **/login**.

## Script
| # | Who | Action | What the audience should see |
|---|---|---|---|
| 1 | engineer1 | Sign in. Wrong password first: "Invalid username or password"; repeated attempts → 429 | authentication and rate limiting |
| 2 | engineer1 | **Scenario lab** → leak, severity 0.8, "Start at simulated hour 54" ticked → Start | the red "injected fault" box is the facilitator's own input: **untick it for a blinded run** |
| 3 | engineer1 | **Network** and **Live telemetry** | 74 junctions, 24 sensors on the map, header "SIMULATED data", 10 s refresh |
| 4 | engineer1 | **Diagnosis** (auto-diagnoses) | family, confidence %, evidence list, top-5 suspect pipes in amber; `INVESTIGATE`/`ACT-NOW` wording; "not confirmed" |
| 5 | engineer1 | **Alerts** | one alert `AL-…` with severity, status NEW, "persisted in N ms". Run diagnosis again: still one alert, occurrences ×2 |
| 6 | operator1 (second window) | Alerts → Acknowledge → *Create work order*. Try Admin: no menu entry; direct API call → 403 | role separation |
| 7 | engineer1 | **Work orders** → assign "Crew North" | ASSIGNED, history shows who and when |
| 8 | operator1 | Start work → Record repair complete (notes required) | REPAIR_COMPLETED; the alert is still open (a repair is not a verified fix) |
| 9 | operator1 | Try to Verify | 403 |
| 10 | engineer1 | Verify → refused 409 if engineer1 recorded the repair; **engineer2** verifies (note required) → Close | VERIFIED then CLOSED; the alert becomes RESOLVED |
| 11 | any | **Reports & history**: monthly report (counts, repair vs resolution time, outstanding) and history of the pipe | traceability |
| 12 | admin | **Admin & audit**: audit log of every step with request ids | R4 |
| 13 | admin | `POST /api/ops/ingest/readings` with a gateway-style payload | validation, unit conversion, STALE/UNAVAILABLE states (no live SCADA is connected; say so) |

## Honest talking points
* Diagnosis independence was audited (`docs/final_evaluation_audit/`): the diagnosis sees only sensor data. Exact pipe is right ~29 % of the time; within two nodes ~91 % (synthetic test set).
* A sensor ACT-NOW can name the wrong sensor id (~1 in 5); a very large leak was once called a zone demand change (see `KNOWN_LIMITATIONS.md`).
* Normal operation is reported as ABSTAIN, not "all clear".

## If something breaks
Core restarted → sessions are in memory: start a new scenario. 401 → sign in again (30 min tokens). 429 → wait one minute.
