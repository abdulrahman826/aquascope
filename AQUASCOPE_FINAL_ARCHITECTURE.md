# AquaScope: final architecture (2026-12-15)

AquaScope consists of two applications in two repositories, joined by one contract:

- **AquaScope Main** (`aquascope/`) is the engineering engine: simulation, diagnosis, decisions, packages and the live API.
- **AquaScope 3D** (`Aquascope-3D/`) is the operator's 3D workstation. It verifies and presents what Main produces and
  computes no engineering value.

The contract is `docs/integration/AQUASCOPE_CONTRACT_2.0.md`.

```
 Browser (AquaScope 3D, Vite build)                    AquaScope Main (FastAPI, 127.0.0.1:8077)
 ┌────────────────────────────────────┐   /api (same-  ┌──────────────────────────────────────────────────┐
 │ Twin (R3F/three.js)  LivePanel     │   origin proxy) │ live/router + security (loopback, Host, JSON,    │
 │ LiveContext ─ mainClient ──────────┼────────────────▶│   8 KB, tokens, reveal key)                      │
 │ liveDomain: canonical parse,       │                 │ live/sessions: state machine, 1 EPANET worker,   │
 │  schemas, verifyOperator/Reveal,   │◀── canonical ───│   deadlines, cancel, TTL, truth commitment       │
 │  truth-commitment check            │    section text │ engine.py: ONE pipeline (routes, exporter, live) │
 │ ScenarioContext: library packages  │                 │ contract/: canonical JSON, envelopes, packages   │
 │ Player: Operator Exercise          │   files         │ simulation.py: EPyT-Flow/EPANET, hyd-2 model      │
 └────────────────────────────────────┘◀── (library/, ──│ diagnosis/investigation/remediation (unchanged)  │
                                            packages/)   │ REST /api/* (expert UI, benchmark), Next.js UI   │
                                                         └──────────────────────────────────────────────────┘
```

## Main

| Module                     | Responsibility                                                                                     |
| -------------------------- | -------------------------------------------------------------------------------------------------- |
| `simulation.py`            | Net1 under EPyT-Flow. **`aquascope-hyd-2`**: corrected leak split and mismatch order, selected by environment; `aquascope-hyd-1` reproduces the frozen benchmark. The hidden state now keeps every link flow and the leak outflow. |
| `diagnosis`, `investigation`, `physics`, `models`, `remediation/*` | Unchanged algorithms: RF classifier with temperature scaling, abstention threshold, physics localisation, two-hypothesis measurement, confirmation gate (K-way ≥ 0.5), simulated ranking with constraints, verification |
| `engine.py` (new)          | The single pipeline implementation, used by the REST routes, the exporter and live sessions. It contains Main's **`choices`** and **`decision`** (R1), the eligibility gate for approvals, and outcomes in the contract's remediation format, with an operator-safe variant |
| `contract/` (new)          | Canonical JSON (the same algorithm as 3D, proven on a shared corpus); section envelopes; operator/reveal packages with commitments; truth guards; data-membership scan; provenance (commit, dirty flag, artefact hashes, hydraulic model) |
| `live/` (new)              | The session API (contract §9). Security guard middleware. A single-worker job runner under the global EPANET lock. Deadlines, cooperative cancellation, expiry, authorised reveal, and a privileged audit log in `data/live/` |
| `serve.py` (new)           | Loopback-only launcher                                                                               |
| `api.py`                   | The REST API (v0.2.0). Routes now delegate to `engine` (payloads proven identical under the legacy model). The privileged route needs the reveal key. Stale cache entries from another hydraulic model get HTTP 409 |
| `scripts/export_package.py`| `init`, `export`, `verify`, `examples`, `library` (contract 2.0)                                     |

**Decisions recorded:**

- **Main stays the only engine.** 3D's former path, a Node proxy running Main's private functions inside a copy of an
  old commit, was removed.
- **The hydraulic correction is the default, but the frozen benchmark is untouched and reproducible.** The models were
  not retrained (retraining showed no clear gain and worse calibration). The confirmation policy was re-selected on
  validation and came out unchanged.
- **The live API is staged** (observe → investigate → decide → outcome → reveal), so the operator acts at each step
  rather than receiving everything at once. Truth is committed after the simulation and released only through the
  facilitator key, after a decision.
- **One worker thread, not processes.** EPANET is not assumed thread-safe; jobs take 0.1–2 s. A process pool would add
  model-loading cost and memory without benefit at this scale. Deadlines discard late results.

## AquaScope 3D

| Area                     | Change                                                                                               |
| ------------------------ | ---------------------------------------------------------------------------------------------------- |
| `src/live/` (new)        | `mainClient` (typed, explicit error kinds); `liveDomain` (the same verifiers as packages, plus the truth commitment); `LiveContext` (state machine, abortable polling only during jobs, a 20 s restart probe, refresh resume, reset deletes the session on Main); `LivePanel` (operator-language incident card) |
| `src/twin/Twin.tsx`      | One view model for home, library and live. Before the reveal: instruments plus Main's **normal-network model** water, labelled "expected"; no leak drawn. After the reveal: the true network, and the leak from Main's onset sized by Main's leak outflow. After the decision: Main's 48–96 h outcome with closed pipes, with or without the action. Live changes keep the same canvas (no WebGL churn) |
| Contract layer           | Schemas 2.0 (`decision`, `hydraulic_model`, optional `remediation` reveal); `SUPPORTED_MAJOR = 2`; `verifyReveal` returns the verified sections |
| Library                  | 98 Main-exported packages, verified like the exercise package; the old sidecars and builder were removed |
| Exercise                 | Incident C (Main-exported); Incident B retired                                                        |
| Removed                  | `scripts/live-server.mjs`, `live-validate.mjs`, `tools/core-export/{build_library,scenario_runner}.py`, `tools/extract-interim/*`, `src/scenario/{liveClient,useNominal}.ts` |

## Data flow of the live journey

1. **Introduce leak** sends `POST /api/live/sessions {abrupt_leak, pipe, severity, mismatch 0.05}`.
2. Main validates the request, picks a seed (9,000,001+), simulates 72 h (about 0.4 s) and publishes the observation and
   the truth commitment.
3. 3D verifies the three sections and plays the instruments against the normal-network model.
4. **Investigate:** Main diagnoses, picks a measurement, applies the gate, plans, decides and packages (1–2 s). 3D
   verifies the operator half (L0–L4) and shows the decision and its uncertainty.
5. **Approve / reject / abstain** sends `POST /decision`. Only eligible actions can be approved; the decision is locked.
   Main simulates the outcome on the true network (about 0.1 s) and returns it operator-safe.
6. **Reveal** sends `POST /reveal` with the key. 3D checks both commitments, then draws the true network and the leak.
7. **Replay** runs on the client from verified data. **Reset** sends `DELETE` to Main.
