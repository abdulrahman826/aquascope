# Test and coverage report

## One command
`scripts\run_tests.ps1` (Windows) or `sh scripts/run_tests.sh`: runs `pytest tests` with coverage, prints per-module coverage, and fails if any `aquascope/ops/*` module is below 60 %.
Last run (this machine, main venv): **500 passed, 1 warning, exit 0** in 428 s (`test_run.log`). The one warning is EPANET's expected "pumps cannot deliver" message for the `pump_degraded` scenario. Earlier runs showed up to 4,433 intermittent warnings from a thread race; analysed and fixed in `WARNINGS_ANALYSIS.md`.

## Coverage by module (Phase-2 code, the 60 % requirement)
| Module | Coverage |
|---|---|
| `aquascope/ops/db.py` | 100.0 % |
| `aquascope/ops/ingest.py` | 98.8 % |
| `aquascope/ops/service.py` (alerts, work orders, history, reports) | 94.5 % |
| `aquascope/ops/router.py` | 91.9 % |
| `aquascope/ops/security.py` (auth, RBAC, limiter, audit) | 90.9 % |
| `aquascope/ops/cli.py` | 95.0 % |
| **ops total** | **93.7 % (671 / 716 statements)** |

Whole backend package (`--cov=aquascope`, see `test_run.log` for every module): about 85 % of ~6,600 statements, including legacy Net1/City code. Frontend code is **not** counted.

## Test inventory (new)
| File | Tests | Covers |
|---|---|---|
| `test_ops_security.py` | 39 | authentication, tokens (expiry, revocation, forgery, alg=none), Argon2id, 20-row role × action matrix (403), 429 login/API, validation, SQL injection, audit append-only and redaction, CLI, auth-off mode, bootstrap |
| `test_ops_workflow.py` | 26 | alert creation/dedup/traceability/timing, state machines, work-order lifecycle and invalid transitions, verifier ≠ completer, assignment history, history per element, monthly report (boundaries, time zones, empty month, incomplete repair), restart persistence, full HTTP workflow from a real diagnosis |
| `test_ops_ingest.py` | 17 | payload validation, unit conversion, duplicates, STALE/UNAVAILABLE states, permissions, health data-source label, loud fusion-config fallback |
| existing | 418 | simulation, fault injection, diagnosis, evaluation, truth separation, contract, remediation, live API, 3D bridge contracts |
| `e2e_workflow.cjs` (Chrome, live Core + UI) | 18 checks | login redirect, alert, work order lifecycle through the UI, 403s, audit log; last run 18/18 (`e2e_workflow_result.json`) |
| `merge_check.cjs` | 7 routes | every route renders, no console errors (`img/merge_*.png`) |

The legacy suite runs with `AQUASCOPE_AUTH=off` (set in `tests/conftest.py`); ops tests turn it on per test. The production default is on.

## Clean-environment checks
| Check | Result |
|---|---|
| Fresh venv from `requirements.txt` **with `epanet-plus` pinned but `scikit-learn` unpinned** (`fresh_unpinned_*`) | **61 failed, 30 errors, 402 passed** (`logs/fresh_unpinned_pytest.log`). **Correction:** my earlier note blamed `epanet-plus`; that was wrong. The pin was already in place and installed (0.3.2) and the same failures occurred. Real cause: `scikit-learn 1.10.0` was installed and cannot unpickle the committed `models.joblib` files, which were written by 1.9.1 (`TypeError: __cinit__() takes exactly 4 positional arguments` in `sklearn.tree._tree.Tree`). Fix: `scikit-learn==1.9.1` in `requirements.txt` |
| **Fresh venv from the updated `requirements.txt`** (new directory, `pip install --extra-index-url …cpu -r requirements.txt`; installed scikit-learn 1.9.1, epanet-plus 0.3.2, numpy 2.5.5, torch 2.16.0+cpu; other packages unpinned and newer than the lock: fastapi 0.168.3, pandas 3.1.2, starlette 1.11.1, uvicorn 0.58.0) | **500 passed, 1 warning, 0 failed** in 164 s (`logs/fresh_pinned_pytest.log`, `logs/fresh_pinned_freeze.txt`). The scikit-learn pin resolves the clean-install failure |
| Fresh venv from `requirements.lock.txt` (+ CPU torch index) | **499 passed** (`clean_venv_lock_pytest.log`) |
| Docker image build / compose up | **NOT TESTED** (Docker daemon not running) |

## Defects found by testing and fixed
* Flaky assertion in `test_audit_never_contains_secrets` (a random hex request id can contain "abc"): test fixed, not a leak.
* Missing runtime dependencies in `requirements.txt` (`torch`, `argon2-cffi`, `PyJWT`, `pytest-cov`) and the unpinned EPANET binding (above).
* Login rate-limit interfering with a test that logged in repeatedly: test helper caches tokens; the limiter itself behaved correctly.

## Not tested
Frontend unit tests (none exist), accessibility/Lighthouse, 360 px layout (R5), load/soak, multi-worker deployment, Docker.
