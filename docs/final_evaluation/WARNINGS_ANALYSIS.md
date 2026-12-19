# pytest warnings: analysis

**Observed counts for the same suite:** 1 warning (most runs), 368, and 4,433 (one run). The count was *intermittent*, which was the first clue.

| Group | Source | Count when present | Nature |
|---|---|---|---|
| `sklearn.utils.parallel.delayed should be used with sklearn.utils.parallel.Parallel` (UserWarning) | scikit-learn 1.9.1 `_FuncWrapper.__call__`, triggered by `RandomForestClassifier.predict_proba` with `n_jobs=-1` | 366 / 4,399 (test_remediation_rank / test_route_snapshots, different tests in different runs) | **Thread race, not a deprecated API, leak or config error.** Each RF worker thread runs `warnings.catch_warnings(); resetwarnings()`, which swaps the *process-wide* filter list; another thread then reads an empty `warnings.filters` and sklearn takes its "no config/filters" branch and warns. The same swap also defeats `pytest.ini`'s `ignore::UserWarning`, which is why the message was visible at all. Predictions are unaffected (identical arrays, verified) |
| `No pattern for pump '9' found` (UserWarning, EPyT-Flow) | pump-actuator events in the Net1 remediation tests | 32 (when the filter was lost) | informational third-party message; normally filtered by `simulation.py:35` |
| `WARNING: Pumps cannot deliver enough flow or head` (RuntimeWarning, EPANET) | `pump_degraded` scenarios | 1 | **expected domain behaviour**: at severity 0.6 the degraded pump cannot deliver (see KNOWN_LIMITATIONS 8). Kept visible on purpose |
| `Error 240: nonexistent source` (RuntimeWarning, EPANET) | Net1 snapshot test | 1 (when filter lost) | EPANET toolkit message, already filtered in `pytest.ini` |

Resource leaks, unclosed connections or configuration problems: **none found** (no ResourceWarning in any run).

## Fix applied (behaviour-preserving)
1. `city/models.py` `bundle()`: the loaded RF is set to `n_jobs=1` for inference (`h2h3/predict_equivalence.py`: identical probabilities, median 65.8 ms → 17.3 ms for one row). Removes the threads, hence the race, on the City diagnosis path.
2. `city/features.py` `_nm()`: removed a per-call `warnings.catch_warnings()` (not thread-safe, executed thousands of times per diagnosis); numpy's all-NaN warning was already prevented by the finite-count guard.

Result: full suite **500 passed, 1 warning** (the expected pump one), `test_run.log`.

## Remaining / not changed
* `aquascope/remediation/rank.py:54` still wraps a simulation in `warnings.catch_warnings()` (same non-thread-safe pattern; single request path).
* Net1's `aquascope/models.py` RF still uses `n_jobs=-1`: I tried the same one-line change and reverted it because the repository's own guard test (`test_net1_and_its_frozen_benchmark_are_untouched`) forbids edits to the frozen Net1 code. The race can therefore still appear intermittently on Net1 routes; it is cosmetic.
