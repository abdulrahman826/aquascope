> **SUPERSEDED (2026-12-15)** by [`docs/integration/AQUASCOPE_CONTRACT_2.0.md`](AQUASCOPE_CONTRACT_2.0.md), the single authoritative integration specification, implemented in Main (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D. Kept unchanged below for the record; do not implement against it.

# AquaScope Main schema 1.1.0 ↔ AquaScope 3D package contract v1.0 draft 2 — compatibility report

*2026-12-14. Main at `a5ac326` (+ the uncommitted telemetry-validation correction, which changes no valid-input payload).
3D at `7e712ee`, read-only. **Neither contract was modified.** Every change proposed here needs agreement from both
developers (§6).*

## 0. Sources and method

| 3D source (read, not modified) | Used for |
|---|---|
| `docs/PACKAGE_CONTRACT.md` (v1.0 draft 2, "awaiting Core developer's acceptance") | layout, serialization, integrity, truth rules |
| `schemas/*.schema.json`, `schemas/sections/*.schema.json` | field types, required fields, nullability |
| `tools/extract-interim/extract.py` (`verify_package`, `assert_no_truth`, `OPERATOR_FORBIDDEN_KEYS`) | the validator actually used by 3D |
| `packages/incident-b/operator/*` | a real 3D package (pinned Core `c569ccc`, same `models.joblib` hash `9b7172ae…` as Main HEAD) |
| `docs/CORE_INTEGRATION_CONTRACT.md`, `docs/INTEGRATION_COMPATIBILITY.md` | requests C1–C5, gaps G1–G8 |

Note: the brief asked for the contract to be obtained **from the 3D developer**. What was available here is the
developer's committed repository on this machine. The comparison is against that committed version; it should be
confirmed with the developer that `7e712ee` is current.

Method, reproducible from the files in this repo:

1. Ran 3D's own `verify_package` and `assert_no_truth` against the three Main example packages
   (`docs/integration/examples/`).
2. Mapped each Main section onto the 3D section it corresponds to and validated it against 3D's JSON Schema
   (`jsonschema`, Draft 2020-12).
3. Compared the remaining fields by reading both specifications.

Steps 1–2 are reproducible with [`check_3d_compat.py`](check_3d_compat.py). It reads the 3D repository and writes nothing.

## 1. Verdict

**Main 1.1.0 packages are not accepted by AquaScope 3D, and should not be.** The incompatibility is in the **packaging
layer** (layout, integrity, serialization, truth separation, provenance), not the **data layer**: 5 of the 7 mappable
section payloads validate against 3D's schemas without any change, because both sides serialize the same Main route
outputs. A converter (adapter) from Main route outputs to the 3D format already exists: it is 3D's
`extract-interim`. The decision that remains is **who owns the producer**, not how to translate fields.

| Check (3D's own code / schemas) | Main 1.1.0 result |
|---|---|
| `verify_package` | **rejected**: `KeyError 'manifest.core.json'` (layout) |
| Canonical JSON (`canonical.parse`) | **rejected** for 7 of 8 operator files (`measurement.json` passes only when it is the literal `null`) |
| `assert_no_truth` on operator data | **rejected**: `scenario_id` in `telemetry, diagnosis, investigation, confirmation, plan`; `manifest.json` (shared root) contains `scenario_id` and `spec` |
| `network` schema | **valid** |
| `observed` schema (from `telemetry.telemetry/units/reference_period_s`) | **valid** |
| `nominal` schema (from `telemetry.nominal_model`) | **valid** |
| `measurement` schema (wrapped as `{measurement: …}`) | **valid** (incl. `null`) |
| `verification` schema (wrapped as `{verification: …}`) | **valid** |
| `decisions` schema | **invalid**: required `choices` missing |
| `truth` schema | **invalid**: required `scenario` object missing (Main has it as `manifest.spec`); `hidden_state.pressure` only obtainable from the operator-side `all_junction_pressures_m` |

Same result for all three examples (abrupt_leak, sensor_bias, normal).

## 2. Packaging layer, field by field

| Aspect | Main 1.1.0 | 3D v1.0 d2 | Status |
|---|---|---|---|
| Layout | `<id>/manifest.json`, `operator/*.json`, `reveal/*.json` | `<id>/operator/{manifest.core.json, manifest.json, sections}`, `<id>/reveal/{manifest.core.json, manifest.json, link.json, sections}` | **incompatible** |
| Manifest location | one manifest at package root, beside both halves | one per half | **incompatible**; Main's shared manifest carries truth (D1) |
| Section names | `network, telemetry, diagnosis, investigation, measurement, confirmation, plan, counterfactual` / `ground_truth, verification` | `network, observed, nominal, decisions, measurement` / `truth, verification, counterfactuals, evaluation` (+ `remediation`) | **differently named / regrouped** (§3) |
| Section envelope | none: the payload is the file | `{schema, schema_version, section, visibility, sources[], aquascope_commit, units, data}` | **missing in Main** |
| Visibility class | implicit in folder; some fields carry `provenance` strings | per section: `reference / observed / model_output / simulator_truth / evaluation` | **missing in Main** |
| Serialization | `json.dumps(indent=2, sort_keys=True, default=str)`, `allow_nan` default | AquaScope Canonical JSON Profile (no whitespace, sorted keys, ECMAScript numbers, \|n\| ≤ 2⁵³−1, no NaN/Inf) | **incompatible** |
| Section hash | SHA-256 of pretty-printed bytes, volatile top-level keys stripped before hashing | SHA-256 of canonical bytes; volatile fields not in sections at all | **incompatible** |
| Package hash | `root_hash` over `{meta, sections}` | `R_op` = sha256(operator `manifest.core.json`) | **incompatible** |
| Reveal binding | none | commitment `C` + nonce in operator core; `link.json` in reveal | **unsupported in Main** |
| Registry | none | `registry/ROOTS.txt` embedded in app build | 3D-side only |
| `package_id` | `pkg_<12 hex>`, random per export | `^[a-z0-9][a-z0-9_-]{0,62}$`, chosen, stable across re-exports | **different semantics**; Main ids satisfy the regex but change on every export |
| Re-export | section hashes identical, `root_hash` differs (random id) | byte-identical packages (nonce and id kept with the inputs) | **different** |
| Volatile fields | `latency_ms` (diagnosis), `generated_at` (counterfactual, manifest), `generation_latency_s`, `stage_latency_s` | only `created_utc` in `manifest.json` | **different** |
| `producer` | `exporter_version` | `{name, version}` | **differently named** |
| Commit | `source_commit` (or `"unknown"`) | `source.aquascope_commit` (40 hex, required) | **differently named**; Main may emit `"unknown"` |
| Dirty tree | not recorded | `source.commit_dirty`, must be `false` | **missing provenance** |
| API version / fingerprint | not recorded | `api_version`, `openapi_sha256` | **missing provenance** |
| Artifact hashes | `model_hash` (models.joblib), `physics_params_hash` | `artifact_sha256` for models.joblib, physics_params.json, selection.json, Net1.inp | **partially present**; same values for the two Main records (models.joblib `9b7172ae…`, physics_params `e76c679d…` match incident-b) |
| Runtime versions | not recorded | python, numpy, scikit-learn, epyt-flow, fastapi | **missing provenance** |
| Scenario spec | `manifest.spec` (beside operator) | reveal only | **truth placement conflict** |
| `display_label` | none | required | **missing in Main** |
| Limitations | `manifest.limitations[]` | per-section `disclaimer` (from Core) only | Main-only, harmless |
| Stage latency | `manifest.stage_latency_s` | omitted (wall-clock) | Main-only; 3D treats it as non-engineering |

## 3. Data layer, section by section

### network: **fully compatible**
Same route (`GET /api/network`), same field names, types and units (`length m, pressure m, flow L/s`), same nullability
(`diameter_mm` null for the pump). Validates against `network.schema.json`. Shared limitations: no roughness, material,
tank geometry (3D request C4); pump `length_m = 1.0` is a placeholder; `x,y` are unitless drawing coordinates.

### Main `telemetry.json` → 3D `observed` + `nominal`: **compatible after regrouping**
| Main | 3D | Note |
|---|---|---|
| `telemetry.{time,pressure,flow}` | `observed.data.telemetry` | identical; valid |
| `units {pressure, flow}` | `observed.units` + envelope `units.time = "s"` | Main has no time unit field (it is s) |
| `reference_period_s` | `observed.data.reference_period_s` | identical |
| `nominal_model` | `nominal.data.nominal_model` (visibility `model_output`) | identical; valid |
| `scenario_id` | **forbidden** | must be dropped |
| `all_junction_pressures_m` (since Main `d330c93`) | `truth.hidden_state.pressure` (reveal) | **truth placement conflict**: Main puts simulator truth in operator data (D2). Not in 3D's `OPERATOR_FORBIDDEN_KEYS`, so 3D's checker would **not** catch it if a future extraction passed the whole response through. 3D's pin `c569ccc` predates this field |
| Nullability | 3D allows `null` in series; Main never emits a null (it refuses the scenario) | compatible (Main is stricter) |

### Main `diagnosis/investigation/confirmation/plan.json` → 3D `decisions`: **compatible except `choices`**
All four payloads validate against their sub-schemas. Differences:
* `choices {act_now, investigate, abstain}` (each `{policy, intervention_from, intervention{kind,target}}`) is **required
  by 3D and absent in Main**. 3D computes it with Main's own functions (`evaluate._naive`, `evaluate._rec_iv`,
  `Intervention()`).
* `scenario_id` in all four: **forbidden** by 3D.
* `diagnosis.latency_ms`: Main keeps it (volatile, excluded from hash); 3D drops it.
* K-way posterior and verification-route readings exist only as text in `confirmation.evidence` (3D G2; Main D9).
* `investigation/v2` (EXPERIMENTAL): optional in 3D, not exported by Main.

### Main `measurement.json` → 3D `measurement`: **fully compatible**
Same payload; 3D wraps it as `{measurement: <payload|null>}`. Nullability identical.

### Main `counterfactual.json` (operator) ≠ 3D `counterfactuals` (reveal): **different feature, same word**
| | Main `counterfactual.json` | 3D `counterfactuals` |
|---|---|---|
| Visibility | operator | reveal (`evaluation`) |
| Content | act-now *confirmation status* derived from diagnosis status; investigation-first status; divergence flags; prose summary | for each of act-now / investigate / abstain: the intervention and its **outcome on the true network** (`TrueNetwork.outcome`), cross-checked against `fresh_test_rows.csv` |
| Verified on true network | no (stated in its own `limitations`) | yes |

They are not interchangeable. Main's section has no 3D equivalent; 3D's section has no Main equivalent.
**Recommendation:** treat Main's `counterfactual.json` as Main-only commentary, and adopt 3D's outcome-based
`counterfactuals` in the reveal half. 3D's version uses Core's own metric and is the stronger evidence.

### Main `ground_truth.json` + `manifest.spec` → 3D `truth`: **compatible after regrouping**
| Main | 3D `truth.data` |
|---|---|
| `manifest.scenario_id` | `scenario_id` |
| `manifest.spec` | `scenario` (object; required) |
| `reveal/ground_truth.json` | `ground_truth` (same 6 fields, same nullability: `location`, `start_time` nullable) |
| `operator/telemetry.all_junction_pressures_m.values` (9 junctions × 145, m) | `hidden_state.pressure` (9 junctions × 145, m, clean) |
G5 (tank/reservoir pressures) is open on both sides.

### Main `verification.json` → 3D `verification`: **fully compatible**
Same route; validates. Main HEAD adds `series.{with,without}.{junction_pressure_m, pipe_flow_L_s, units, provenance}`
(additive since 3D's pin; 3D's schema allows extra properties inside `series`). Units: time in **h** here vs **s**
in telemetry, the same on both sides.

### 3D-only sections: **unsupported in Main**
* `evaluation`: matching benchmark rows plus CSV hash. Main has the data (`data/remediation/*_rows.csv`) but no exporter.
* `remediation`: 96 h remediation timeline per intervention (`timeline: "remediation_96h"`).
* `library/sim` sidecar (`aquascope.sim` 1.0.0): full 72 h hydraulic state from the internal `hydraulic_run`. 3D asks Main to replace it with a supported route (C1).

## 4. Summary by category (as requested)

| Category | Items |
|---|---|
| **Fully compatible** | `network`; `observed` payload; `nominal` payload; `measurement`; `verification`; diagnosis/investigation/confirmation/plan payload fields; `ground_truth` fields; units (m, L/s, s for scenario series, h for remediation series); model and physics artifact hashes (identical values) |
| **Missing in Main** | per-half core manifests; `link.json`; reveal commitment and nonce; section envelope; visibility class; `display_label`; `producer{name,version}`; `commit_dirty`; `api_version`; `openapi_sha256`; `artifact_sha256` for `selection.json` and `Net1.inp`; runtime versions; `decisions.choices`; `truth.scenario` (present but in the wrong place); `counterfactuals` outcomes; `evaluation` |
| **Differently named** | `telemetry` → `observed` + `nominal`; `ground_truth` → `truth.ground_truth`; `manifest.spec` → `truth.scenario`; `all_junction_pressures_m.values` → `truth.hidden_state.pressure`; `source_commit` → `source.aquascope_commit`; `model_hash` / `physics_params_hash` → `artifact_sha256[...]`; `generated_at` → `volatile.created_utc`; `exporter_version` → `producer.version`; `counterfactual` vs `counterfactuals` (different content) |
| **Different units** | none in payloads. Main lacks an explicit time unit on telemetry (implicitly s); 3D's envelope states it |
| **Different data types** | `measurement` top-level `null` vs `{measurement: null}`; `package_id` random vs chosen; numbers: Python `repr` vs ECMAScript shortest form (bytes differ, values equal) |
| **Different nullability** | none incompatible. 3D permits `null` in telemetry series; Main never emits it (refuses the scenario instead) |
| **Missing provenance** | dirty flag, runtime versions, OpenAPI fingerprint, `selection.json` + `Net1.inp` hashes, per-section source route/function |
| **Truth-classification conflicts** | `scenario_id` (5 operator files + manifest); `manifest.spec`; `operator/telemetry.all_junction_pressures_m` |
| **Unsupported features** | canonical JSON; commitment/registry; byte-identical re-export; outcome-based counterfactuals; evaluation section; remediation section; full 72 h hydraulic state (C1); 72 h leak outflow (C2); job interface (C3); extra network properties (C4); leak position (C5); structured K-way posterior (G2); valid no-fault twin (G3, **reproduced** in Main this phase, see `FINAL_VALIDATION_REPORT.md`) |
| **Adapters required** | either (a) 3D keeps `extract-interim` as the producer (it already maps everything above and enforces 3D's truth rules), or (b) Main's exporter emits 3D's format. Not both |

## 5. Field set AquaScope 3D needs for the physical network and actual readings

Available today in both formats: node ids, types, `x`, `y`, `elevation_m`; link ids, types, `from`, `to`, `length_m`,
`diameter_mm`; sensor flags; 4 pressure + 2 flow series (145 × 1800 s); nominal model at the sensors; detector score;
96 h remediation series with all junction pressures and all pipe flows (reveal).
Missing for a full physical display: all-pipe flows and all-junction pressures on the **72 h scenario timeline as a
supported route** (C1); 72 h leak outflow (C2); roughness, material, tank geometry (C4); leak position (C5).

## 6. Proposals (none applied; each needs both developers' agreement)

| # | Proposal | Breaking? | Owner |
|---|---|---|---|
| P1 | **Adopt 3D's v1.0 contract as the integration format.** Main does not ship a competing format to 3D. Main's 1.1.0 exporter stays an internal debugging tool, marked "not for operator exercises" | no change to 3D; 1.1.0 is frozen as-is | both |
| P2 | Remove simulator truth from Main's operator-facing routes and exports: drop `scenario_id` from operator payloads (or make it an opaque id), move `all_junction_pressures_m` behind a truth route (C1's `hydraulic_state`, `classification: simulator_truth`) | Main exporter → 2.0.0 (major). Main's own frontend does **not** read `all_junction_pressures_m` (checked); it does key scenarios by `scenario_id` (`page.tsx`, `Overview.tsx`), so the id must stay in the scenario-management routes and be removed only from decision payloads and exports, or replaced by an opaque id | Main, with 3D sign-off |
| P3 | Add the 3D request C1 (`GET /api/scenarios/{id}/hydraulic_state`, `GET /api/network/nominal_state`) + C2 (`leak_flow_L_s`), returning existing `hydraulic_run` output, labelled `simulator_truth` / `model_output` | no (additive) | Main |
| P4 | Add a structured K-way posterior and the verification reading to `/confirm` (`kway_posterior: {posterior, n_states}`, `verification_reading: {node, reading_m}`) next to the existing text | no (additive) | Main |
| P5 | Main exposes `/api/version` returning commit, dirty flag, artifact hashes and runtime versions, so any producer can fill 3D's `source` block without fingerprinting OpenAPI | no (additive) | Main |
| P6 | The live execution interface (`LIVE_SIMULATION_API.md`) | no (additive) | Main, with 3D sign-off |
| P7 | 3D adds `all_junction_pressures_m` to `OPERATOR_FORBIDDEN_KEYS` before moving its pin past Main `d330c93` | 3D-side | 3D |
| P8 | Record the accepted Main commit in 3D's `INTEGRATION_COMPATIBILITY.md` after the 3D developer re-runs `extract-interim` against it | 3D-side | 3D |

Acceptance (to be filled by the developers, not by tooling):

| | Accept | Accept with changes | Reject | Name / date / commit reviewed |
|---|---|---|---|---|
| Main developer | ☐ | ☐ | ☐ | |
| 3D developer | ☐ | ☐ | ☐ | |
