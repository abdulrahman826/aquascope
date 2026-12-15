> **SUPERSEDED (2026-12-15)** by [`docs/integration/AQUASCOPE_CONTRACT_2.0.md`](AQUASCOPE_CONTRACT_2.0.md), the single authoritative integration specification, implemented in Main (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D. Kept unchanged below for the record; do not implement against it.

# AquaScope Joint Package Contract Review

**Date:** 2026-12-14  
**Main at:** `541a68b` (post-P1 truth-separation fixes)  
**Status:** PENDING joint approval — neither developer has signed off  

---

## Purpose

This document is the agreed integration gate for Phase 2.  
Phase 2 (live API, 3D integration) must NOT begin until both developers have signed §6.

The source of record for the full compatibility analysis is
[`COMPATIBILITY_REPORT_3D.md`](COMPATIBILITY_REPORT_3D.md) (produced from 3D commit `7e712ee`).  
This document records what changed in Main's P1 phase and what agreement is still required.

---

## 1. What P1 Fixed

The following truth leaks were present in Main at `ff4e384` and are **closed** in `541a68b`:

| Leak | Before (`ff4e384`) | After (`541a68b`) | Test coverage |
|---|---|---|---|
| `scenario_id` encodes event class | `"abrupt_leak-a3f7b291c0"` | `"a3f7b291c0"` (pure hex hash) | `test_scenario_id_is_opaque_hex` |
| `manifest.spec` contains event_class / location / severity | present | removed — only `seed`, `mismatch` retained | `test_manifest_spec_no_ground_truth` |
| `GET /api/scenarios/run` response spec contains event_class / location / severity | present | removed — `api._redact_spec()` applied to `_summary()` | `test_api_run_spec_no_ground_truth` |
| `GET /api/scenarios` list spec contains event_class / location / severity | present | removed | `test_api_scenarios_list_spec_no_ground_truth` |
| `all_junction_pressures_m` in `operator/telemetry.json` | present | moved to `/api/privileged/hidden_state/{sid}` | `test_telemetry_no_hidden_state` |
| Audit log read event_class from redacted response | crash → `audit: failed` | reads from request body (unredacted spec) | `test_domain_a_journey_is_recorded_with_provenance` |

**257 tests pass at `541a68b`.** All truth-separation tests green.

---

## 2. Compatibility Matrix (Current State)

Legend: ✅ compatible · ⚠️ compatible with caveats · ❌ incompatible · ➕ Main-only · 🔒 out of scope (Phase 2)

### 2a. Data Layer (what the numbers are)

| Section | 3D section name | Status | Notes |
|---|---|---|---|
| `network.json` | `network` | ✅ | Identical field names, types, units. Validates against 3D schema. |
| `telemetry.{telemetry,units,reference_period_s}` | `observed` | ✅ | Identical payload. Main lacks explicit `time` unit (implicit s). |
| `telemetry.nominal_model` | `nominal` | ✅ | Identical payload. |
| `measurement.json` | `measurement` | ✅ | Same payload. 3D wraps as `{measurement: …}`. |
| `diagnosis/investigation/confirmation/plan.json` | `decisions` | ⚠️ | Payloads validate against 3D sub-schemas. Missing: `decisions.choices` (required by 3D). `scenario_id` now opaque but 3D's `assert_no_truth` rejects any `scenario_id` field in operator data. |
| `reveal/ground_truth.json` | `truth.ground_truth` | ✅ | Same 6 fields, same nullability. |
| `reveal/verification.json` | `verification` | ✅ | Validates. Main HEAD adds `series.*` (additive; allowed by schema). |
| `counterfactual.json` | (no equivalent) | ➕ | Main's act-now ablation. Different from 3D's outcome-based `counterfactuals` reveal section. |

### 2b. Packaging Layer (how the files are arranged)

| Aspect | Main 1.1.0 | 3D v1.0 d2 | Status | Blocking for Phase 2? |
|---|---|---|---|---|
| Directory layout | `manifest.json + operator/ + reveal/` | per-half `manifest.core.json + manifest.json + sections/` | ❌ | 🔒 tracked |
| `scenario_id` format | opaque hex (`541a68b`+) | forbidden in operator files | ⚠️ | No — 3D's `extract-interim` strips it |
| `manifest.spec` | `{seed, mismatch}` only (`541a68b`+) | truth-only (reveal) | ⚠️ | No — provenance fields are safe |
| Section envelope | none | `{schema, visibility, sources, units, data}` | ❌ | 🔒 tracked |
| Serialization | `json.dumps(indent=2, sort_keys=True)` | AquaScope Canonical JSON | ❌ | No — `extract-interim` re-serialises |
| Section hashes | SHA-256 of pretty-printed bytes | SHA-256 of canonical bytes | ❌ | No — `extract-interim` re-hashes |
| Reveal commitment | none | C + nonce (`link.json`) | ❌ | 🔒 tracked |
| `display_label` | absent | required | ❌ | No — added by `extract-interim` |
| `producer` | `exporter_version` string | `{name, version}` object | ⚠️ | No — rename |
| Commit provenance | `source_commit` (may be `"unknown"`) | `source.aquascope_commit` (40 hex, required) | ⚠️ | No — rename + fix |
| `all_junction_pressures_m` | moved to `/api/privileged/` (`541a68b`+) | `truth.hidden_state.pressure` (reveal only) | ✅ | — |
| `decisions.choices` | absent | required | ❌ | Yes — 3D needs this field |

---

## 3. What Remains Incompatible

Items that require active resolution (not just a rename in `extract-interim`):

### R1: `decisions.choices` missing (blocking)

3D's schema requires `choices: {act_now, investigate, abstain}` in the `decisions` section.  
3D computes this internally using `evaluate._naive`, `evaluate._rec_iv`, `Intervention()`.  
**Main cannot supply it today.** Either:
- (a) 3D continues generating `choices` from the same Main route outputs it already calls, or  
- (b) Main adds a `/api/remediation/{sid}/choices` route returning the three-way intervention comparison.

### R2: `scenario_id` in operator files triggers 3D's `assert_no_truth`

After `541a68b`, `scenario_id` is an opaque hex string — it no longer encodes fault type or location.  
However, 3D's `assert_no_truth` rejects the presence of a `scenario_id` field in any operator file.  
**This is a 3D-side policy question:** should `assert_no_truth` be relaxed for opaque identifiers,  
or should Main's operator files omit `scenario_id` entirely and use a separate session token?

### R3: `all_junction_pressures_m` for 3D's `truth.hidden_state`

3D needs the full 72 h hydraulic state to populate `truth.hidden_state.pressure`.  
Main now exposes this at `/api/privileged/hidden_state/{sid}`.  
**Decision required:** confirm this is the agreed route for 3D to call when building the reveal section.

### R4: Example packages are pre-P1 (stale)

`docs/integration/examples/` was exported before `541a68b`. They have:
- `scenario_id` with event_class prefix
- `spec` with `event_class`, `location`, `severity`

These should be regenerated against `541a68b` before the 3D developer uses them as reference.  
**Action:** Main re-exports three fresh example packages after P1 approval.

---

## 4. P1 Hydraulic Discrepancy Verification

Independent confirmation from `scripts/compare_hydraulics.py` at `541a68b`:

```
Scenario: abrupt_leak on 31  severity=0.11  mismatch=0.0  seed=3090
max |A-B| before fault start : 0.453926 m  (junction 32 — leak active from t=0s)
max |A-N| before fault start : 0.000000 m  (diagnostic baseline uncontaminated)
```

Root cause: EPyT-Flow `AbruptLeakage` applies from t=0 regardless of `start_time`.  
Diagnostic pipeline is NOT affected when `mismatch=0` because `nominal()` equals Run A exactly.  
Full report: [`docs/audit/P1_HYDRAULIC_DISCREPANCY_REPORT.md`](../audit/P1_HYDRAULIC_DISCREPANCY_REPORT.md).

---

## 5. Open Questions for Joint Discussion

| # | Question | Owner |
|---|---|---|
| Q1 | Should `scenario_id` be removed from operator/ files entirely, or is an opaque id acceptable? | Both |
| Q2 | Should `decisions.choices` be added to Main's `/confirm` route, or does 3D continue computing it internally? | Both |
| Q3 | Is `/api/privileged/hidden_state/{sid}` the agreed route for 3D's `truth.hidden_state`? | Both |
| Q4 | Is `7e712ee` the current 3D commit for contract purposes, or has it moved? | 3D developer |
| Q5 | Should example packages be regenerated (R4) before 3D tests integration? | Both |
| Q6 | Phase 2 live API scope: seed range 2251–4000, localhost-only initially — agreed? | Both |

---

## 6. Approval

**Phase 2 must not begin until this section is complete.**

| | Accept | Accept with changes | Reject | Reviewer / date / commit |
|---|---|---|---|---|
| Main developer | ☐ | ☐ | ☐ | |
| 3D developer | ☐ | ☐ | ☐ | |

If "Accept with changes": list changes in this section and re-submit for a second round.

---

## 7. References

- [`COMPATIBILITY_REPORT_3D.md`](COMPATIBILITY_REPORT_3D.md) — full field-by-field compatibility analysis
- [`PACKAGE_CONTRACT_1.1.0.md`](PACKAGE_CONTRACT_1.1.0.md) — 3D developer's view of the contract
- [`../PACKAGE_CONTRACT_1.1.0.md`](../PACKAGE_CONTRACT_1.1.0.md) — Main's package contract
- [`../audit/P1_HYDRAULIC_DISCREPANCY_REPORT.md`](../audit/P1_HYDRAULIC_DISCREPANCY_REPORT.md) — hydraulic root cause
- [`../LIVE_API_SPEC.md`](../LIVE_API_SPEC.md) — proposed live simulation API (Phase 2, pending approval)
