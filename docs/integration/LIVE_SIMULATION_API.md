> **SUPERSEDED (2026-12-15)** by [`docs/integration/AQUASCOPE_CONTRACT_2.0.md`](AQUASCOPE_CONTRACT_2.0.md), the single authoritative integration specification, implemented in Main (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D. Kept unchanged below for the record; do not implement against it.

# Live simulation execution interface for AquaScope 3D ("Introduce Leak") — proposal

*Status: **PROPOSED, NOT IMPLEMENTED.** It requires changes to this repository, which AquaScope 3D calls "Core"
(`docs/CORE_INTEGRATION_CONTRACT.md` in the 3D repo). Nothing here may be built until the Main/Core owner approves it
and the 3D developer confirms it replaces their request C3. Approval block at the end.*

## 1. Principle

AquaScope 3D sends a **request**. AquaScope Main validates it, injects the fault, runs every hydraulic calculation and
the diagnosis → investigation → confirmation → plan → verification chain, and returns documents. **3D runs no
hydraulic simulation and computes no physical value.** That rules out the current interim path, where 3D's
`scenario_runner.py` imports Main's internal `aquascope.simulation.hydraulic_run`.

The interface reuses only what Main already has: `ScenarioSpec` validation, `run_scenario`, the existing routes, and the
existing `hydraulic_run` output. It adds no model, algorithm or calibration change.

## 2. Endpoints (names follow 3D's request C3)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/live/capabilities` | what may be requested: fault types, valid components, severity presets, ranges, defaults, limits, versions |
| `POST` | `/api/jobs` | submit a simulation request → `202 {job}` |
| `GET` | `/api/jobs/{job}` | status and per-step progress |
| `GET` | `/api/jobs/{job}/result/operator` | operator-visible documents (no simulator truth) |
| `GET` | `/api/jobs/{job}/result/reveal` | simulator truth (ground truth, hidden hydraulic state, verification); separate URL so a client cannot fetch it by accident |
| `DELETE` | `/api/jobs/{job}` | cancel a queued job / delete a finished result |
| `GET` | `/api/scenarios/{id}/hydraulic_state` | 3D request C1+C2: full 72 h state of a scenario (truth) |
| `GET` | `/api/network/nominal_state` | 3D request C1: fault-free 72 h state (model output) |
| `GET` | `/api/version` | commit, dirty flag, artifact hashes, runtime versions (compatibility proposal P5) |

## 3. Request schema — `aquascope.sim.request` 1.0.0

```json
{
  "schema": "aquascope.sim.request",
  "schema_version": "1.0.0",
  "fault": {
    "type": "abrupt_leak",
    "component": {"kind": "link", "id": "31"},
    "severity": 0.5,
    "start_time_s": 144000
  },
  "seed": null,
  "mismatch": 0.05,
  "pressure_noise_m": 0.1,
  "chain": ["diagnosis", "investigation", "measurement", "confirmation", "plan", "verification"],
  "client": {"name": "aquascope-3d", "version": "0.1.0"}
}
```

| Field | Type | Required | Rule (enforced by Main) |
|---|---|---|---|
| `schema`, `schema_version` | string | yes | must equal the values above; unknown major → 422 |
| `fault.type` | enum | yes | v1 supports `abrupt_leak` and `incipient_leak` only (§4) |
| `fault.component.kind` | `"link"` | yes | explicit namespace, because Net1 node and link ids overlap (`"9"`, `"10"`, … exist as both) |
| `fault.component.id` | string | yes | ∈ `valid_locations(type)` = pipes `10 11 12 21 22 31 111 112 113 121 122`. Pipe `110` (tank riser) and the pump `9` are refused |
| `fault.severity` | number | one of | 0 ≤ s ≤ 1 (`ScenarioSpec.severity`) |
| `fault.severity_preset` | `"small" \| "medium" \| "large"` | one of | → 0.2 / 0.5 / 0.8 (3D's current presets). Exactly one of `severity` / `severity_preset` |
| `fault.start_time_s` | integer \| null | no | 108 000–158 400 s, multiple of 1800 (`ScenarioSpec.start_time`); null → derived from the seed by `resolve()` |
| `seed` | integer \| null | no | null → Main assigns one from the **live range** (§7). A client-supplied seed must lie in the live range; benchmark, fresh-test and demo seeds are refused |
| `mismatch` | number | no | 0–0.3, default 0.05 |
| `pressure_noise_m` | number | no | 0–2, default 0.1 (`config.DEFAULT_PRESSURE_NOISE_M`) |
| `chain` | string[] | no | ordered subset; each step requires the previous ones; default = all |
| `client` | object | no | recorded in provenance only |

Unknown fields → 422. No file paths, commands, model names, approaches or thresholds can be requested.

## 4. Supported fault types and severity mapping

Severity → physical magnitude is Main's existing `simulation.severity_params`. Nothing new is invented.

| Type | Component | Physical parameter | Severity mapping | Presets 0.2 / 0.5 / 0.8 |
|---|---|---|---|---|
| `abrupt_leak` | pipe (link) | orifice diameter `diameter_m` | 0.012 + 0.018·s m, constant from `start_time_s` to 72 h | 15.6 / 21.0 / 26.4 mm |
| `incipient_leak` | pipe (link) | `diameter_m`, `ramp_hours` | same diameter; linear ramp over 18 − 8·s h | 15.6 / 21.0 / 26.4 mm; 16.4 / 14.0 / 11.6 h |

Not offered in v1, deliberately: sensor faults, pump, valve and demand faults. They are supported by Main, but "Introduce
Leak" does not need them, and each would need its own component rules in the UI. They can be added later as a minor
version without changing the shape above.

Leak **outflow** is not a request parameter: it is a result of the pressure-driven hydraulics at that location. It is
returned as `leak_flow_L_s` (C2). The 3D effect should be sized from that, not from severity.

## 5. Simulation configuration (fixed by Main, echoed in every result)

Network `Net1.inp` (SHA-256 recorded); EPyT-Flow 0.17.4 / EPANET; 72 h, hydraulic step 900 s, report step 1800 s;
day 1 = reference period; 4 pressure + 2 flow sensors; flow noise 1 %; leak model = EPyT-Flow `AbruptLeakage` /
`IncipientLeakage` on the named pipe; model mismatch on roughness, base demand and demand pattern (uniform relative,
seeded); remediation runs 96 h pressure-driven with the decision at 72 h. The selected diagnosis approach and threshold
are Main's frozen ones (`selection.json`), not request parameters.

## 6. Execution status

```json
GET /api/jobs/{job}
{ "job": "8c1e…", "state": "queued|running|done|failed|timeout|cancelled",
  "request": { …validated, normalised request… },
  "scenario_id": null,
  "steps": [ {"name": "simulation", "state": "done", "seconds": 0.37},
             {"name": "diagnosis",  "state": "running", "seconds": null}, … ],
  "queued_at": "…Z", "started_at": "…Z", "finished_at": null,
  "error": null }
```

* Steps: `validate, simulation, diagnosis, investigation, measurement, confirmation, plan, verification, package`.
  A step not in `chain` is reported as `skipped`. A step that does not apply, e.g. `measurement` when no node is
  recommended, is `not_applicable`; that is not a failure.
* `scenario_id` stays `null` in this response, because its prefix is the true class. It is returned only by
  `/result/reveal`.
* One job runs at a time (Main's global `SIM_LOCK`). Queue length 1; a second submission while one is queued → 409.
* Timeout 240 s per job (3D's current proxy value; the measured full chain is 5–60 s), then `timeout`.

## 7. Seed policy and evidence isolation

Live seeds are drawn from **1 500 000 000 – 2 147 483 647**. That range is disjoint from every seed used as evidence:
benchmark 1–2250, fresh test 1 000 001–1 000 600, demo/preset seeds 3090, 108, 5000, 5002, and the bootstrap seed
20 261 204. Live runs never write into `data/artifacts`, `data/remediation`, `data/investigation_v2` or `data/regression`.
A live result can never be mistaken for, or silently added to, benchmark evidence.

## 8. Error handling

All errors use Main's existing envelope `{"error": {"code", "message"}}`, and the message is Main's own text (3D already
displays these unchanged).

| HTTP | `code` | When |
|---|---|---|
| 422 | `invalid_request` | schema, range, unknown field, component not valid for the fault type (message from `ScenarioSpec`, e.g. `location '110' invalid for abrupt_leak; expected one of [...]`) |
| 422 | `invalid_telemetry` | the simulated telemetry fails Main's input validation (added this phase; should not occur for simulated runs) |
| 404 | `not_found` | unknown job |
| 409 | `conflict` | queue full / job already finished or cancelled |
| 410 | `gone` | result expired (retention, §10) |
| 502 | `simulation_failed` | EPANET / EPyT-Flow error (`SimulationError`) |
| 503 | `disabled` | live execution not enabled on this Main instance |
| 500 | `internal_error` | anything else; details only in Main's log |

A failed step sets `state: "failed"`, names the step, and keeps the documents of the steps that succeeded. Nothing is
retried automatically, and no partial result is filled in.

## 9. Result

`/result/operator` returns, in one object, exactly the documents the existing routes return, with `scenario_id`
removed. Each is wrapped with its provenance:

```json
{ "job": "…", "classification": "operator",
  "provenance": { …§11… },
  "documents": {
    "network":      {"source": "GET /api/network",                          "visibility": "reference",    "data": {…}},
    "observed":     {"source": "GET /api/telemetry/{id}#telemetry",          "visibility": "observed",     "data": {…}},
    "nominal":      {"source": "GET /api/telemetry/{id}#nominal_model",      "visibility": "model_output", "data": {…}},
    "diagnosis":    {"source": "POST /api/diagnosis/{id}",                   "visibility": "model_output", "data": {…}},
    "investigation":{…}, "measurement": {…|null}, "confirmation": {…}, "plan": {…} } }
```

`/result/reveal` returns `scenario_id`, the normalised request, `ground_truth`, `hydraulic_state` (C1+C2: all 9
junction pressures, all 12 pipe + pump flows, `leak_flow_L_s`, 145 × 1800 s, `classification: "simulator_truth"`,
`source: "aquascope.simulation.hydraulic_run"`), and `verification` (incl. its 96 h series).

**Package generation:** on agreement of compatibility proposal P1, Main also writes a package in the agreed format
(3D contract v1.0) for the job. 3D can then import a live result through its normal validator instead of a special
path. Until that agreement, `/result/*` is the interface and no package is written.

## 10. Security and local-execution constraints

* **Off by default.** Enabled only with `AQUASCOPE_LIVE=1`, like the sewer module (`AQUASCOPE_SEWER=1`).
  Otherwise every live route → 503 `disabled`.
* **Loopback only.** When live execution is enabled, Main refuses to start unless bound to `127.0.0.1`/`::1`, and the
  live routes reject requests whose client address is not loopback. CORS allows only the configured 3D dev origin
  (`AQUASCOPE_LIVE_ORIGIN`, default `http://127.0.0.1:5173`).
* **No code or path input.** The request is a closed schema (§3). No field is used as a file name, module name,
  command or URL. The job id is a server-generated UUID.
* Body ≤ 4 KB; one running + one queued job; 240 s timeout; results kept 1 h in memory (and in
  `data/scenarios/`, gitignored), then 410.
* No outbound network access is needed or used.
* Audit: every live request and its outcome are appended through Main's existing audit middleware (`audit_router.py`).
* **No control interface.** Results are simulations on EPANET Net1 with `execution_status: "NOT VALIDATED FOR
  REAL-WORLD EXECUTION"`, as today. Nothing here can actuate equipment.

## 11. Provenance (every result)

`aquascope_commit` (40 hex), `commit_dirty`, `api_version`, `artifact_sha256` {models.joblib, selection.json,
physics_params.json, Net1.inp}, `runtime` {python, numpy, scikit-learn, epyt-flow, fastapi, pandas}, the normalised
request, the assigned seed, `simulation_config` (§5), per-step seconds, `started_at`/`finished_at` (volatile), and
`label: "Simulated on EPANET Net1 — not field data"`.

## 12. Core-side implementation requirements (for the Main/Core owner's approval)

| # | Change in this repository | Size | Touches algorithms? |
|---|---|---|---|
| R1 | `aquascope/live/router.py`: the endpoints of §2, request model of §3 (pydantic, extra=forbid), mapping to `ScenarioSpec` | ~200 lines | no |
| R2 | Single-worker job runner reusing `SIM_LOCK`; it calls the existing route functions in order (same code path as `scripts/export_package.py::run_pipeline`) | ~120 lines | no |
| R3 | `hydraulic_state`: keep the full `hydraulic_run` output of `run_scenario` in the stored scenario (today only `hidden_state.pressure` is kept), and expose it with C2 `leak_flow_L_s`. EPyT-Flow leak outflow on the 72 h run needs checking: it is available in the 96 h remediation simulator (`remediation/simulate.py`), and whether the scenario run can return it without changing results must be **verified, not assumed** | ~60 lines + test | no (additive output) |
| R4 | `/api/version` (P5) | ~30 lines | no |
| R5 | Loopback/feature-flag guard, CORS origin setting, body limit | ~30 lines | no |
| R6 | Tests: request validation (every rule in §3), seed range, truth separation (`/result/operator` passes 3D's `assert_no_truth`), loopback refusal, timeout, one-job-at-a-time, determinism (same request + seed → identical documents), and route-snapshot unchanged | ~200 lines | no |
| R7 | Main's route snapshot must remain unchanged. This interface adds routes and changes no existing payload | — | — |

Out of scope for this interface, and listed as open blockers: the pre-fault twin discrepancy (G3), which affects how a
live leak's "before" state may be presented, and the truth-separation changes to existing routes (compatibility P2).

## Approval

| | Approve | Approve with changes | Reject | Name / date |
|---|---|---|---|---|
| Main / Core owner | ☐ | ☐ | ☐ | |
| AquaScope 3D developer | ☐ | ☐ | ☐ | |
