# Second separating reading, evaluated under `aquascope-hyd-2`

Evidence for `docs/audit/PIPE_112_CONFIRMATION_FIX.md` ("Second separating reading"). The design and protocol were
committed in `eac9982` before any of these runs. Same frozen models and the same policy-selection rule as `../hyd2/`.

| Files                    | Code                                             | Split                                                       |
| ------------------------ | ------------------------------------------------ | ----------------------------------------------------------- |
| `after_val_*`            | after                                            | validation; policy re-selected here: unchanged, 0.95 / 3 / 0.5 |
| `before_val_*`           | before                                           | validation                                                  |
| `before_fresh_test_3_*`, `after_fresh_test_3_*` | both                      | **held out**: seeds from 3 000 001, never used before. Run once each |
| `after_fresh_test_2_*`, `after_fresh_test_*`    | after                     | earlier fresh splits, not held out for this change          |

"Before" is the committed code with the second reading switched off (`run_single.py`), i.e. the single-reading
complete-family K-way check of `669be4e`.

## Reproduce (from `backend/`, Git Bash)

Prepare the artefact directory `$A` as in `../hyd2_kway_family/README.md` (it must contain `selection.json`), then:

```
export AQUASCOPE_ARTIFACT_DIR=$A PYTHONPATH=.
.venv/Scripts/python data/benchmarks/hyd2_second_reading/run_eval.py   $TEMP/sr_after  val fresh_test_3 fresh_test_2 fresh_test
.venv/Scripts/python data/benchmarks/hyd2_second_reading/run_single.py $TEMP/sr_before fresh_test_3 val
```

About 2 minutes per split on a Ryzen 7 8745HS.
