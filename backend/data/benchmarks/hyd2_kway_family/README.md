# Complete-family K-way confirmation check, evaluated under `aquascope-hyd-2`

Evidence for `docs/audit/PIPE_112_CONFIRMATION_FIX.md`. Same frozen models and the same pre-registered policy-selection
rule as `../hyd2/`. Only `remediation/verification.py` (`family_states`) changed.

| File                                   | Code   | Split                                                          |
| -------------------------------------- | ------ | -------------------------------------------------------------- |
| `before_val_evaluation.json`           | before | validation                                                     |
| `after_val_*`                          | after  | validation (policy re-selected here: unchanged, 0.95 / 3 / 0.5) |
| `after_fresh_test_*`                   | after  | first fresh split. **Not held out for this change** (the failure was diagnosed on it) |
| `before_fresh_test_2_*`, `after_fresh_test_2_*` | both | second fresh split, seeds from 2 000 001, never used before. Run once |

"Before" is the committed code with `family_states` disabled (`run_nofix.py`). On the first fresh split it reproduces
`../hyd2/remediation_fresh_test_evaluation.json` exactly.

## Reproduce (from `backend/`, Git Bash)

```
A=$TEMP/art_hyd2; mkdir -p $A; printf 'aquascope-hyd-2' > $A/hydraulic_model.txt
cp data/artifacts/{models.joblib,physics_params.json,model_meta.json,dataset.csv} $A/
cp data/benchmarks/hyd2/{selection.json,evaluation.json,detector.json} $A/     # selection.json is required
export AQUASCOPE_ARTIFACT_DIR=$A PYTHONPATH=.
.venv/Scripts/python data/benchmarks/hyd2_kway_family/run_eval.py $TEMP/rem_fix val fresh_test_2 fresh_test
.venv/Scripts/python data/benchmarks/hyd2_kway_family/run_nofix.py $TEMP/rem_nofix fresh_test_2
```

Without `selection.json` in the artefact directory, diagnosis silently falls back to the "hybrid" approach and every
number differs. Runtime on a Ryzen 7 8745HS: about 2 minutes per split.
