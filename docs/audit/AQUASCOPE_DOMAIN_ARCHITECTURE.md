# AquaScope: Two-Domain Architecture

Status: **design proposal, not implemented.** "Existing" means verified in code (see [current state audit](AQUASCOPE_CURRENT_STATE_AUDIT.md)). Everything else is proposed.

## 1. Principle: two domains, one investigation pattern

```
                 ┌──────────── shared (proposed, small) ────────────┐
                 │ Evidence record + provenance · audit log ·         │
                 │ abstention vocabulary · review/confirmation UI     │
                 └───────────────┬───────────────────┬───────────────┘
                                 │                   │
   ┌─────────── Domain A: drinking water ───┐   ┌──── Domain B: sewer ────────────────┐
   │ EXISTING: simulation → diagnosis →      │   │ PROPOSED: image/inspection record →  │
   │ investigation → confirmation → remed.   │   │ quality gate → classifier (if data   │
   │ Evidence: telemetry, gauge readings,    │   │ gate passes) → calibration/conformal │
   │ operator assertions                     │   │ → OOD flag → inspection aggregation  │
   │ Decision: CONFIRMED gates unlock        │   │ → human review                       │
   │ simulated hydraulic actions             │   │ Decision: review priority only;      │
   │                                         │   │ never unlocks anything               │
   └─────────────────────────────────────────┘   └──────────────────────────────────────┘
              NO data path between A and B. No shared model, labels, metrics or claims.
```

**What is shared:** the evidence record schema, the provenance fields, an append-only audit log, the abstention status vocabulary, and the review UI pattern.

**What is separate:** data contracts, models, labels, validation data, metrics, decision logic, claims and limitations.

## 2. Corrections to the previous vision proposal (`docs/vision/`)

| Previous proposal | Problem | Correction |
|---|---|---|
| Fuse sewer-CCTV evidence into the Net1 hydraulic hypotheses via LR profiles (`VISION_INTEGRATION_PLAN.md`, `/api/vision/fuse/{sid}`) | Moves sewer-domain evidence into the drinking-water diagnosis; violates the locked rule | **Remove.** No cross-domain fuse endpoint. Domain B has its own inspection-level decision |
| E2 "semi-synthetic" benchmark that assigns real sewer images to simulated Net1 pipes | The same cross-domain transfer, dressed as an experiment | **Remove.** Domain A's evaluation uses only hydraulic evidence |
| "CCTV inspection as a costed measurement" next to the gauge | Valid *only* within one domain. For drinking water there is no public image data, so any likelihood would be invented | **Reframe.** In Domain A, compare *hydraulic* measurement options (gauge location, number of gauges, flow vs pressure) with explicit costs. In Domain B, recommend re-inspection or human review |
| Single `domain` field with a `DOMAIN_WARNING` | A warning is not isolation | **Enforce in code.** Domain-specific Pydantic models; Domain A endpoints reject any evidence whose `domain != "drinking_water"` |
| Health field on `/api/health` vs `/api/vision/health` (an inconsistency inside the previous plan, fixed late) | — | Sewer module has its own `/api/sewer/health`; `/api/health` unchanged |
| Feature flag, separate routes, manual entry, audit trail, expert panel | Still sound | **Keep**, renamed to the sewer domain |

## 3. Shared evidence contract (proposed: `backend/aquascope/evidence.py`)

```python
@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str               # uuid4
    domain: Literal["drinking_water", "sewer"]
    kind: str                      # e.g. "pressure_reading", "diagnosis", "operator_assertion", "cctv_image_assessment"
    origin: Literal["measured", "simulated", "model_generated", "manual"]
    source: str                    # e.g. "investigation.simulate_measurement", "operator:<id>", "sewer_model@<commit>"
    subject: str                   # scenario id / asset id / inspection id
    created_at: str                # ISO-8601 UTC
    observed_at: Optional[str]     # when the underlying observation happened, if known
    payload: dict                  # domain-specific, validated by a per-kind Pydantic model
    payload_sha256: str
    limitations: tuple[str, ...]   # always present; e.g. "simulated on EPANET Net1"
```

- **Simulated readings are labelled `origin="simulated"`** (all of today's Domain A readings). This is honest, and it matters: v1's "field reading" is drawn from the hidden simulated state.
- The audit log is append-only JSONL (`backend/data/audit/*.jsonl`, gitignored), written by a thin wrapper around existing route handlers. The handlers themselves are not changed.
- **Fail-safe:** invalid payload → HTTP 422; unknown domain or kind → 422; an audit write failure is logged and surfaced in the response as `audit: "unavailable"`, and the request **is not** silently treated as audited.

## 4. Domain A: drinking water (existing, additive changes only)

The existing flow stays untouched. Proposed additive work:
1. Wrap existing outputs as `EvidenceRecord`s (diagnosis, recommendation, measurement, confirmation, operator assertion) for the audit timeline.
2. **Investigation v2**, as a new function. `investigation.recommend` stays as it is:
   - K-hypothesis expected information gain (not just the top two);
   - an explicit measurement cost table (declared assumptions);
   - a "stop and abstain" rule when no affordable measurement can change the decision.
   - It must be compared against v1's separation criterion on the same scenarios before replacing anything in the UI.
3. Persist the operator id and note for `OPERATOR_CONFIRMED` in the audit log.

**Invariants (each becomes a test):**
- `HYDRAULIC_UNLOCK_STATUSES` is unchanged.
- `from_diagnosis` never returns CONFIRMED.
- Responses of existing routes are identical for fixed seeds (regression snapshot; `backend/scripts/regression_snapshot.py` already exists).

## 5. Domain B: sewer (proposed; gated on the Sewer-ML decision)

- `backend/aquascope/sewer/`: `contract.py` (Pydantic: image or inspection record, `asset_id`, `inspection_id`, `chainage_m`), `quality.py`, `model.py` (lazy torch import), `calibrate.py`, `aggregate.py`, `router.py` (`/api/sewer/*`).
- Statuses: `ABSTAIN_QUALITY`, `ABSTAIN_OOD`, `AMBIGUOUS`, `DEFECT_CLASSES_PRESENT`, `NO_DEFECT_FOUND`, `MODEL_UNAVAILABLE`.
- **Inspection aggregation:** frames from one inspection are correlated. A run of frames becomes one observation with a frame count. Frames are never multiplied as independent evidence.
- **Output is a review recommendation** ("needs human review: possible root intrusion at 12.4 m"), never a work order, never a leak claim.
- If torch is absent or the model is not loaded, `/api/sewer/*` returns `MODEL_UNAVAILABLE`. The manual-entry and quality-gate endpoints still work, and Domain A is unaffected.
- **If the Sewer-ML licence is rejected** (see the dataset decision), Domain B still ships as a review workflow: manual findings, quality gate, aggregation and audit. It ships *without* a classifier and says so.

## 6. Safety requirements traceability

| Requirement | Mechanism | Test |
|---|---|---|
| Hydraulic diagnosis/investigation unchanged | no edits to existing modules; regression snapshot | `test_regression_snapshot` (new) + existing 181 |
| Remediation gates intact | constant unchanged | assert on `HYDRAULIC_UNLOCK_STATUSES` |
| Vision never unlocks | sewer package imports nothing from `remediation` | import-graph test |
| No silent cross-domain fusion | Domain A endpoints validate `domain` | 422 test |
| Provenance on every item | `EvidenceRecord` required fields | schema test |
| Missing/invalid data fails safely | Pydantic + structured errors (existing `_err` pattern) | 422 tests |
| Model unavailability safe | lazy import, `MODEL_UNAVAILABLE` | test with torch absent |
| No weights/data in git | `.gitignore` entries before first download | CI-style check script |

## 7. Unresolved questions
1. Will the owner accept the Sewer-ML CC BY-NC-SA 4.0 terms for a hackathon demo? (See the dataset decision.)
2. Is a persistent audit log on local disk acceptable (it contains operator ids)?
3. Should Investigation v2 replace v1 in the guided demo if it wins, or sit alongside it?
