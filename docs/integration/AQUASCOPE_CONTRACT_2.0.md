# AquaScope Integration Contract 2.0 (authoritative)

**Status:** implemented and tested in both repositories, 2026-12-15. Merged to `main` at the owner's request.
**Awaiting sign-off by both developers:** see [`CONTRACT_2.0_SIGNOFF.md`](CONTRACT_2.0_SIGNOFF.md).

This document, Main's producer code (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D's JSON
Schemas (`Aquascope-3D/schemas/`) are one contract. Tests on both sides keep them aligned (§12).

It **supersedes**:

- Main's "package contract 1.1.0" (`docs/PACKAGE_CONTRACT_1.1.0.md`, `docs/integration/PACKAGE_CONTRACT_1.1.0.md`);
- `docs/LIVE_API_SPEC.md` and `docs/integration/LIVE_SIMULATION_API.md`;
- the 3D contract "v1.0 draft 2" (`Aquascope-3D/docs/PACKAGE_CONTRACT.md`) and its interim extractor;
- the 3D "core integration requests" C1–C5 (`Aquascope-3D/docs/CORE_INTEGRATION_CONTRACT.md`).

## 1. Ownership

| Concern                                                                         | Owner                                                         |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| Hydraulic simulation, diagnosis, investigation, confirmation, plan, **decision**, **choices**, outcomes, truth | **AquaScope Main** (`aquascope.engine`, one implementation) |
| Producing packages and serving live sessions                                    | **Main** (`aquascope.contract`, `aquascope.live`)             |
| Verifying, importing and presenting packages and sessions; the 3D twin          | **AquaScope 3D**; it computes no engineering value            |

## 2. The four resolved issues

### R1: `decisions.choices` and the decision belong to Main

- **Alternatives considered:**
  - (a) 3D keeps computing `choices` by calling Main's private functions (`_naive`, `_rec_iv`) inside a copy of Main;
  - (b) a separate Main route for choices;
  - (c) Main computes `choices` **and** an explicit operator `decision` in the same engine call that produces the plan.
- **Chosen: (c).** It gives one source, no duplicate calculation and no private-function coupling, and the decision can
  never disagree with the plan it was derived from.
- `aquascope.engine.choices()` returns the three compared policies: `act_now` = `naive_top1`, `investigate` =
  `engine_pipeline`, `abstain` = `do_nothing`. Each has `policy`, `intervention_from`, `intervention` and
  `description`.
- `aquascope.engine.decision()` maps Main's own plan recommendation, with no new thresholds:

| Plan recommendation                                       | Decision      |
| --------------------------------------------------------- | ------------- |
| isolate / restore (gate unlocked, benefit > minimum, constraints passed) | `act_now`     |
| `investigate_first` (insufficient evidence, or confident but unverified) | `investigate` |
| `none`, fault without hydraulic action (sensor, demand)   | `investigate` (Main's field task) |
| `none`, no fault diagnosed                                | `abstain`     |
| `none`, nothing safe or beneficial enough                 | `abstain`     |

- `decision.uncertainty` carries:
  - the diagnosis status, reason and threshold;
  - the three leading hypotheses with their probabilities and locations;
  - the confirmation status and probability, the confirmed class and location, and the alternatives;
  - the probability semantics.
- **The confirmation gate cannot be bypassed.** Only interventions Main ranks `eligible` (gate unlocked, not screened
  out, all constraints passed) can be approved in a live session. To act on an unconfirmed diagnosis, a named operator
  must record an `OPERATOR_CONFIRMED` assertion (Main's existing state). Main then re-plans and keeps the automatic
  result (`decisions.automatic`) for comparison.

### R2: identifiers

| Identifier                       | Form                                     | Where it may appear                                       |
| -------------------------------- | ---------------------------------------- | --------------------------------------------------------- |
| Live session id                  | `ls-` + 128 random bits                  | live API only                                             |
| Session token                    | 256 random bits, returned once           | client memory and sessionStorage (tab-scoped); Main stores only its SHA-256 |
| Package id                       | random (`live-<64 bits>`) or chosen (`incident-c`) | everywhere; carries no scenario information     |
| Internal scenario id             | `sha1(spec)[:10]`, deterministic         | Main internally, and the reveal `truth` section only       |

- **Never** anywhere in operator data: the internal scenario id (opaque or not), the seed, the start time, the spec, the
  ground truth or the hidden state.
- Main's producer refuses a package containing the key `scenario_id`, `spec`, `seed`, `start_time`, `ground_truth`,
  `hidden_state`, `true_fault`, `diagnosis_matched_truth`, `fault` or `model_mismatch`, or any string containing the
  scenario id. The 3D importer re-checks independently (`findTruth`).
- **Why not the opaque hash?** `sha1(spec)` with the seed, mismatch and start time in the operator data can be inverted
  by enumerating a few fault classes, locations and severities.
- **A live-only regression guard:** `metrics.evaluate` returns the run's true fault. The operator-safe outcome strips it,
  together with EPyT-Flow's derived `leak_pipe_<id>` names.

### R3: privileged hidden state and the reveal

- **The operator never receives truth during ordinary use.**
  - Live sessions publish a **truth commitment** right after the simulation:
    `sha256("aquascope.truth.v1:" + nonce + ":" + sha256(truth.json))`.
  - The reveal half of the package is also bound to the operator half by `reveal_commitment`.
- **The authorised reveal** is `POST /api/live/sessions/{id}/reveal`. It needs **all** of:
  - the session's bearer token (ownership);
  - the facilitator key in `X-AquaScope-Reveal-Key`: `AQUASCOPE_REVEAL_KEY`, else `backend/data/live/reveal_key.txt`
    (git-ignored, generated once);
  - a recorded decision;
  - fewer than 5 failed attempts.

  The key is compared in constant time and never logged. Every attempt, successful or not, is appended to the privileged
  audit log `backend/data/live/audit.jsonl`.
- **The 3D client** verifies the returned truth against the earlier commitment **and** the reveal half against the
  package commitment. Any mismatch is refused.
- **`GET /api/privileged/hidden_state/{sid}`** (REST scenarios, expert use) now needs the same facilitator key and a
  loopback peer. AquaScope 3D never calls it.
- **Every** `/api/live` and `/api/privileged` response carries `Cache-Control: no-store`.

### R4: examples

`docs/integration/examples/` contains four contract-2.0 packages, both halves, regenerated by
`scripts/export_package.py examples`:

- `example-leak-act` (act_now);
- `example-leak-investigate`;
- `example-baseline` (abstain);
- `example-sensor-bias` (investigate: field task).

`INDEX.json` records their roots. They are verified by Main's verifier (`tests/test_contract.py`) and by AquaScope 3D's
verifier (`tests/unit/main-examples.test.ts`). They are public demonstration packages: their reveal halves are published
on purpose. The pre-P1 1.1.0 examples were removed; they leaked the truth in their ids and specs.

## 3. Canonical JSON (unchanged from 3D v1.0 §3)

- UTF-8, no BOM, no whitespace.
- Keys are printable ASCII, sorted, unique.
- Only `"`, `\` and controls are escaped; everything else is literal UTF-8.
- Numbers use ECMAScript shortest form with |x| ≤ 2^53−1, no NaN or Infinity; `-0` becomes `0`.
- **A missing value is `null`, never 0, and never absent where the schema requires the key.**

The producer is `backend/aquascope/contract/canonical.py` and the consumer `Aquascope-3D/src/contract/canonical.ts`. Both
run the same 45k-number / 3,000-document / malformed-input corpus (`tests/test_contract_canonical.py`,
`tests/unit/canonical.test.ts`).

## 4. Package layout and integrity (3D v1.0 §2/§4, unchanged)

```
<id>/operator/  manifest.core.json  manifest.json  network.json observed.json nominal.json decisions.json measurement.json
<id>/reveal/    manifest.core.json  manifest.json  link.json  truth.json verification.json counterfactuals.json evaluation.json
                [remediation.json   recorded packages only]
```

The integrity chain:

1. The reveal core holds the 32-byte nonce and the reveal section hashes. **C** = sha256(reveal core).
2. The operator core holds the operator section hashes and `reveal_commitment = C`. **R_op** = sha256(operator core).
3. `link.json` = {R_op, C}.
4. `manifest.json` (in both halves) holds only `created_utc`.

Re-export from the same private inputs (spec + nonce + time) is **byte-identical** (tested). Integrity is not
authenticity.

## 5. Source block (operator core)

```
{ aquascope_commit: 40-hex, commit_dirty: bool (honest), api_version: "0.2.0", openapi_sha256, artifact_sha256,
  runtime, hydraulic_model: "aquascope-hyd-2" | "aquascope-hyd-1" }
```

`hydraulic_model` is new in 2.0 and required (§11).

## 6. Section envelope

`{schema: "aquascope.package.section", schema_version, section, visibility, sources[{kind, name}], aquascope_commit,
units, data}`. `visibility` ∈ `reference | observed | model_output | simulator_truth | evaluation`. Operator sections never
carry `simulator_truth` or `evaluation`.

## 7. Sections

| Section          | Half     | Visibility      | Content                                                                                              |
| ---------------- | -------- | --------------- | ---------------------------------------------------------------------------------------------------- |
| network          | operator | reference       | `GET /api/network`: 11 nodes, 13 links (12 pipes + pump `9`), sensors, units                         |
| observed         | operator | observed        | telemetry: 145 samples × (4 pressure + 2 flow), units, reference period                              |
| nominal          | operator | model_output    | Main's nominal model at the sensors **+ `full_state`** (new in 2.0): every junction pressure and every link flow over 0–72 h, from `simulation.nominal()` |
| decisions        | operator | model_output    | diagnosis (no `latency_ms`, no scenario id), investigation, confirmation, plan, **choices**, **decision** (new), optional `automatic` and `operator_confirmation` |
| measurement      | operator | observed        | the simulated field reading, or `null` when Main recommended none                                    |
| truth            | reveal   | simulator_truth | scenario id, spec, ground truth, hidden state: junction pressures **+ link flows + `leak_flow_L_s` + time axis** (new in 2.0); `hydraulic_model` |
| verification     | reveal   | simulator_truth | `/verify` for the recommended action, every field present (nulls when not applicable)               |
| counterfactuals  | reveal   | simulator_truth | each choice's `TrueNetwork(spec).outcome`; `cross_check` `not_applicable` for demonstrations         |
| evaluation       | reveal   | evaluation      | `rows: []`, `case_status: demonstration_not_evaluation`, membership scan of Main's committed data   |
| remediation      | reveal   | simulator_truth | optional, recorded packages: runs (48–96 h, 3 dp) for no action, every approvable action and the three choices |

Demonstration packages use seeds **7,000,001–9,999,999**, above every benchmark seed:

- benchmark: 1–2,250 and 1,000,001–1,000,600;
- Operator Exercise: 7,000,001+;
- Scenario Library: 8,000,001+;
- live sessions: 9,000,001+.

Main refuses a package whose scenario id or seed appears in any git-tracked file under `backend/data`.

## 8. Producer commands

```
cd backend
python scripts/export_package.py init --spec '{…}' --label "…" [--package-id ID]   # private inputs in ../private/
python scripts/export_package.py export --inputs ../private/ID.inputs.json --out DIR [--operator-only]
python scripts/export_package.py verify --package DIR
python scripts/export_package.py examples                                          # docs/integration/examples
python scripts/export_package.py library --out ../../Aquascope-3D/library          # 98-scenario library + ROOT.txt
```

## 9. Live session API (`/api/live`, Main ≥ api 0.2.0)

| Route                                             | Auth             | Result                                                         |
| ------------------------------------------------- | ---------------- | -------------------------------------------------------------- |
| `GET /health`                                     | –                | `{status, instance_id, started_utc, contract}`; `instance_id` changes on every Main start |
| `GET /ready`                                      | –                | 200, or 503 with the failing check (models, network file, provenance, worker) and capacity |
| `GET /capabilities`                               | –                | classes and locations, severity, mismatch levels {0, 0.05, 0.15}, start-time range and step, seed ranges, limits, hydraulic model |
| `POST /sessions`                                  | –                | 202 `{session_id, session_token, instance_id, status}`; body `{event_class, location?, severity?, start_time?, mismatch?, pressure_noise? (≤0.5), seed? (demo range)}`, unknown fields refused |
| `GET /sessions/{id}`                              | bearer           | state, job, steps (real durations), error, available, truth_commitment, decision, supported_interventions, expires_in_s |
| `GET /sessions/{id}/observation`                  | bearer           | `{files}`: network, observed, nominal (canonical text)          |
| `POST /sessions/{id}/investigate`                 | bearer           | 202; diagnosis → investigation → measurement → confirmation → plan → choices → decision → package |
| `GET /sessions/{id}/operator`                     | bearer           | `{files}`: the complete operator half                           |
| `POST /sessions/{id}/operator-confirmation`       | bearer           | 202; `{event_class, location, operator_id, note}` → `OPERATOR_CONFIRMED`, re-plan |
| `POST /sessions/{id}/decision`                    | bearer           | 202; `{action: approve, intervention}` (must be supported) or `{action: reject \| abstain}`; once per session |
| `GET /sessions/{id}/outcome`                      | bearer           | `{verdict: resolved \| not_resolved \| no_action \| not_applicable, summary, remediation (operator-safe runs), label}` |
| `POST /sessions/{id}/reveal`                      | bearer + key     | `{files: reveal half, truth_nonce, truth_commitment}`; needs a recorded decision |
| `DELETE /sessions/{id}`                           | bearer           | cancels any job, forgets the session                            |

**States:** `simulating → observed → decision_ready → decided → verified`, or `failed | timeout | cancelled`.

**Errors:** `{error: {code, message}}`. Codes:

- `invalid_request` 422, `unsupported_intervention` 422, `invalid_confirmation` 422;
- `forbidden` 403, `reveal_denied` 403, `loopback_only` 403, `bad_host` 403;
- `session_not_found` 404;
- `wrong_state` 409, `busy` 409, `decision_locked` 409, `decision_required` 409, `not_ready` 409;
- `body_too_large` 413, `unsupported_media_type` 415;
- `too_many_sessions` 429, `reveal_locked` 429;
- `simulation_failed` and `job_failed`, reported in the session's `error`.

**Security and limits (`aquascope.live.security`, `aquascope.live.sessions`):**

- Loopback peers and loopback `Host` names only; this is a DNS-rebinding guard. `AQUASCOPE_LIVE_ALLOW_REMOTE=1`
  overrides it and is unsafe.
- `python -m aquascope.serve` refuses to bind a non-loopback address.
- JSON bodies only: any POST must send `Content-Type: application/json`, which forces a CORS preflight for cross-site
  callers.
- Bodies are at most 8 KB, buffered and checked before parsing.
- One EPANET worker thread under the global EPANET lock; at most 4 pending jobs.
- Job deadlines: simulate 60 s, investigate and operator confirmation 120 s, intervene 120 s. A late result is
  discarded.
- Cancellation is cooperative, between steps.
- Sessions expire after 30 min idle or 2 h absolute; at most 16 sessions.
- Live runs never touch `backend/data/scenarios`, the REST cache or the benchmark.

## 10. Hydraulic model

`aquascope-hyd-2` is the default: the corrected leak split and mismatch order (`docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md`).
Packages and live sessions record it. `aquascope-hyd-1` exists only to reproduce the frozen benchmark.

## 11. Versioning and migration

- The `schema_version` is semver. Consumers refuse an unknown **major**. 2.0 is a major change from both predecessors:
  - Main 1.1.0 had a different layout and no envelopes;
  - 3D 1.0 had a different producer, no `decision`, no `hydraulic_model`, and leak values from the defective model.
- **3D 1.0 packages** (Incident B, the old 98-scenario library) are rejected with "unsupported package version". Incident
  B moved to `Aquascope-3D/retired/incident-b/` and was replaced by Incident C, exported by Main. The library was
  regenerated by Main.
- **Main 1.1.0 packages** are not importable. Re-export them with `export_package.py`. The private inputs keep the spec.
- Additive changes within 2.x (new optional fields) are minor versions. Field meaning, units or truth classification
  changes need 3.0.

## 12. Conformance tests

| Repository | Test                                                                                     | What it proves                                                   |
| ---------- | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| Main       | `tests/test_contract.py`, `tests/test_truth_separation.py`                              | truth separation, integrity, determinism, R1 mapping, examples verify |
| Main       | `tests/test_contract_canonical.py`                                                      | the producer encodes the 3D corpus byte-for-byte                |
| Main       | `tests/test_live_api.py`                                                                | validation, security, ownership, lifecycle, reveal, isolation   |
| 3D         | `tests/unit/main-examples.test.ts`, `verify.test.ts`, `library.test.ts`                  | the consumer verifies Main's examples, Incident C and the library |
| 3D         | `tests/joint/journey.spec.ts` (`npm run test:joint`)                                     | real Main and real 3D: the journey, the reveal, restarts, invalid requests, repeated runs |
