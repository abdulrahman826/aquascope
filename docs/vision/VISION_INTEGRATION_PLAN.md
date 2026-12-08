# AquaScope Vision: Integration Plan

Status: **design only. No application code has been modified.** File paths marked *(new)* do not exist yet.

## Principles
1. **Additive only.** Nothing in `diagnosis.py`, `investigation.py`, `simulation.py`, `remediation/*` or the hydraulic engine changes. The vision package only *reads* their outputs.
2. **Off by default.** The env var `AQUASCOPE_VISION=1` enables the router. If it is unset, or if torch is missing, the app behaves exactly like v1.
3. **No path to controls.** The vision package imports nothing from remediation's plan or verify actions and exposes no write endpoint to anything hydraulic. v1 itself controls no real infrastructure; this stays true.
4. **Vision cannot unlock.** `remediation/config.py:HYDRAULIC_UNLOCK_STATUSES` stays `("CONFIRMED_BY_INVESTIGATION", "OPERATOR_CONFIRMED")`. A test asserts that no vision output ever yields a CONFIRMED status.

## Existing modules reused (read-only)

| Existing | How vision uses it |
|---|---|
| `investigation.candidate_hypotheses(diag)` | Hypothesis set that fusion re-weights |
| `investigation.recommend(sc, diag)` | The gauge option that `voi.py` compares against a CCTV inspection |
| `diagnosis.diagnose_scenario` via existing `/api/diagnosis/{sid}` | Prior over hypotheses |
| `remediation/confirmation.py` `Status`, `ConfirmedDiagnosis` | Types only, for display; vision never constructs a CONFIRMED instance |
| `api.py` `app.include_router(...)` pattern | One added line, guarded by the flag (the only edit to an existing file) |
| pillow 13.0.0 (already in `requirements.lock.txt`) | Image decoding and quality gate; no new dependency for days 1–3 |

## New modules *(new)*

```
backend/aquascope/vision/
  __init__.py
  evidence.py     VisionEvidence dataclass, sha256, model card id, timestamps
  quality.py      blur / exposure / obstruction checks (pillow + numpy)
  fusion.py       LR profiles, caps, dependence discount, robust-decision
  voi.py          inspection-as-measurement vs existing gauge recommendation
  model.py        lazy torch import; frozen checkpoint inference (day 4+)
  calibrate.py    offline: temperature, conformal thresholds, OOD stats -> JSON
  router.py       /api/vision/*
  profiles.json   declared LR profiles (placeholders, owner-reviewed)
backend/requirements-vision.txt   optional: torch, torchvision (versions pinned after a day-1 install test)
backend/tests/test_vision_*.py    skip model tests if torch is absent
backend/data/vision/              gitignored: datasets, checkpoints, split files
```

## API contracts *(new)*

### `POST /api/vision/assess`
Multipart fields: `image` (jpeg/png), `asset_id?`, `chainage_m?`, `inspection_id?`, `domain` (`sewer|water_main|unknown`), `modality` (`rgb_internal` only in this phase).
```json
{
  "evidence_id": "ve_…",
  "image_sha256": "…",
  "quality": {"passed": true, "blur": 0.0, "exposure": "ok", "reasons": []},
  "status": "DEFECT_VISIBLE | NO_DEFECT_VISIBLE | AMBIGUOUS | ABSTAIN_QUALITY | ABSTAIN_OOD | MODEL_UNAVAILABLE",
  "probabilities": {"<class>": 0.0},
  "prediction_set": ["<class>"],
  "ood_score": 0.0,
  "domain_warning": "Model trained on sewer CCTV; not validated for water mains.",
  "model_card": "sewer-ml-convnext-t@<commit>",
  "fusable": false,
  "note": "A visible defect is not evidence of an active leak by itself."
}
```
The numbers above show field types only; they are not results. `fusable` is false without an `asset_id`.

### `POST /api/vision/evidence` (manual entry, available from day 3)
Body: `{asset_id, observed: "DEFECT_VISIBLE"|"NO_DEFECT_VISIBLE", defect_class?, source: "manual", operator_id}` → a `VisionEvidence` record. This lets fusion be demonstrated without any model, and it is labelled as manual.

### `POST /api/vision/fuse/{sid}`
Body: `{evidence_ids: [...], lr_profile: "conservative|central|permissive"}`
```json
{
  "hypotheses": [{"id": "leak@P121", "prior": 0.0, "posterior": 0.0, "log_lr_vision": 0.0, "capped": true}],
  "robust": false,
  "decision": "INSUFFICIENT_EVIDENCE",
  "next_measurement": {"type": "gauge|cctv_inspection", "target": "J32|P121", "expected_info_per_cost": 0.0},
  "assumptions": ["LR profile 'central' is an elicited placeholder", "semi-synthetic association to Net1"],
  "vision_cannot_unlock": true,
  "confirmation_status_unchanged": "CONFIDENT_BUT_UNVERIFIED"
}
```

### `GET /api/vision/model_card`
Returns: training data and its licence, split hash, metrics with CIs (once they exist), known failure classes, domain scope, and date.

### Audit
Every `VisionEvidence` and every fuse call is appended to `backend/data/vision/audit.jsonl` (gitignored), with inputs hash, model card, profile, thresholds and outputs. This is a new, minimal, local evidence history. It is not the "evidence history" the brief assumes exists.

## Frontend *(new)*
- A **"Vision evidence"** panel in the expert `Explorer`, next to Investigation. It is **not** added to `GuidedDemo` until E1/E2 results exist.
- The panel offers upload or manual entry, then shows the quality result, prediction set, domain warning, a before/after hypothesis bar chart (Recharts, already a dependency), and the robust/abstain banner.
- `NetworkMap`: an optional outline on the inspected pipe; no new map library.
- Fixed wording: "visible defect", never "leak detected"; "semi-synthetic" on every E2 chart.
- If `/api/vision/health` is absent or reports disabled, the panel is hidden, so v1 renders identically.

## Backward compatibility checklist
- [ ] All 181 existing backend tests pass unchanged, with the flag both off and on.
- [ ] `requirements.lock.txt` is unchanged; vision dependencies are only in `requirements-vision.txt`.
- [ ] No major dependency upgraded.
- [ ] Existing API responses are byte-identical for existing routes (snapshot test on `/api/diagnosis` and `/api/investigation` for fixed seeds).
- [ ] GuidedDemo and the demo-video capture script still work (they don't touch vision).
- [ ] No dataset images or weights committed to the public repo.

## Integration risks and open assumptions
1. **Asset association.** Net1 pipes have no real imagery, so the association is a declared mapping (semi-synthetic). A real deployment needs utility asset IDs and chainage from inspection software.
2. **Defect→leak LR values are unknown.** The placeholder profiles need owner or domain-expert review, and every decision output lists them as assumptions.
3. **Health endpoint change.** Adding a `vision_enabled` field to `/api/health` is an additive change to an existing response. It needs owner approval, or vision gets its own `/api/vision/health` instead (the default choice, to keep v1 byte-identical).
4. **torch wheel size and CUDA compatibility** on the target machine are untested.
5. **The repo has no LICENSE file.** This must be resolved before choosing any copyleft model code or publishing weights.
