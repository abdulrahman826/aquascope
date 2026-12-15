# Frozen benchmark re-evaluated under the corrected hydraulic model (`aquascope-hyd-2`)

Same frozen models (`data/artifacts/models.joblib`, `physics_params.json`), the same pre-registered scripts and the same
seeds as the published benchmark. Only the hydraulic model differs (`docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md`). Nothing
here was used to tune anything.

| File                                       | Produced by                                                                    |
| ------------------------------------------ | ------------------------------------------------------------------------------ |
| `evaluation.json`, `selection.json`, `detector.json` | `python -m aquascope.evaluation` on a hyd-2 dataset (`python -m aquascope.dataset`) |
| `remediation_fresh_test_evaluation.json`, `remediation_fresh_test_scenarios.csv` | `remediation.evaluate.main("fresh_test")` |
| `remediation_val_confirmation_policy.json` | `remediation.evaluate.main("val")` then `remediation.select_policy.select()` (validation only) |
| `../hydraulic_model_comparison.json`       | `python scripts/benchmark_summary.py` (copies figures; lists source SHA-256)    |

## Reproduce (Windows, from `backend/`)

The frozen artefact directory is never written. Use a scratch copy that declares its model:

```
mkdir %TEMP%\art_hyd2
echo aquascope-hyd-2> %TEMP%\art_hyd2\hydraulic_model.txt
copy data\artifacts\models.joblib %TEMP%\art_hyd2\
copy data\artifacts\physics_params.json %TEMP%\art_hyd2\
copy data\artifacts\model_meta.json %TEMP%\art_hyd2\
set AQUASCOPE_ARTIFACT_DIR=%TEMP%\art_hyd2
.venv\Scripts\python -m aquascope.dataset
.venv\Scripts\python -m aquascope.evaluation
.venv\Scripts\python -c "import aquascope.remediation.evaluate as EV, pathlib; EV.OUT_DIR=pathlib.Path(r'%TEMP%\rem'); EV.main('fresh_test')"
.venv\Scripts\python -c "import aquascope.remediation.evaluate as EV, aquascope.remediation.select_policy as SP, pathlib; o=pathlib.Path(r'%TEMP%\remval'); EV.OUT_DIR=o; EV.main('val'); SP.OUT=o/'confirmation_policy.json'; print(SP.select(o/'val_scenarios.csv')['selected'])"
```

Runtimes on a Ryzen 7 8745HS: dataset 22 s, evaluation 45 s, remediation fresh test 2 min, validation 2 min.
