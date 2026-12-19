# Deployment and setup

Status legend: **verified** = executed in this audit; **written, not run** = files exist but could not be executed here.

## Prerequisites
Python 3.12, Node 22 (build), ~3 GB disk (PyTorch CPU, EPANET toolkit), Docker Desktop (optional).

## A. Local, without Docker (verified)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.lock.txt   # the pinned, tested set (see note)
$env:AQUASCOPE_ADMIN_USERNAME = "admin"
$env:AQUASCOPE_ADMIN_PASSWORD = "<at least 12 characters>"       # first start creates this admin if the user table is empty
$env:AQUASCOPE_JWT_SECRET     = "<at least 32 random characters>" # optional: otherwise a per-install key is generated in data/ops/
.venv\Scripts\python -m aquascope.serve --port 8077               # binds 127.0.0.1 only
# extra users
$env:AQUASCOPE_NEW_PASSWORD = "<12+ chars>"; .venv\Scripts\python -m aquascope.ops.cli create-user engineer1 engineer
cd ..\frontend; npm ci; npm run build; npx next start -H 127.0.0.1 -p 3000
```
Open http://127.0.0.1:3000 → sign in. Database: `backend/data/ops/aquascope.db` (override `AQUASCOPE_DB`). Shutdown: stop the two processes (Ctrl+C).

> **Use `requirements.lock.txt`.** Installing the unpinned `requirements.txt` into a fresh environment pulled newer dependencies and broke the model files
> (`TypeError: __cinit__() takes exactly 4 positional arguments` while unpickling the trained models): the cause is **scikit-learn 1.10.0 vs the 1.9.1 the models were saved with** (my first diagnosis, `epanet-plus`, was wrong; see `TEST_AND_COVERAGE_REPORT.md`). `requirements.txt` now pins `scikit-learn==1.9.1`. Retraining the models would lift the restriction.

## B. Docker Compose (written, **not run**: the Docker daemon is not running on the audit machine)
```
copy deploy.env.example deploy.env      # fill in the three values
docker compose --env-file deploy.env up --build
```
* `core` (FastAPI, non-root user, health check on `/api/city/health`) is published on `127.0.0.1:8077`; `web` (Next.js) on `127.0.0.1:3000`.
* Volumes: `aqua_ops` (database + JWT secret), `aqua_live` (reveal key). Backups: copy the `aqua_ops` volume (SQLite WAL: use `sqlite3 .backup` for a consistent copy).
* Model artifacts (`backend/data/city/*`, tracked in git, ≈ tens of MB) are copied into the image; no developer-machine path is referenced.
* `NEXT_PUBLIC_API_BASE` is baked in at build time (`http://localhost:8077`); change the build arg to deploy behind another host name, and add the origin to CORS in `api.py`.
Shutdown: `docker compose down` (add `-v` to delete data: destructive).

## C. Tests
`scripts\run_tests.ps1` (Windows) or `sh scripts/run_tests.sh`: full backend suite + per-module coverage; fails if any `aquascope/ops/*` module is below 60 %.
End-to-end browser workflow: `node docs/final_evaluation/e2e_workflow.cjs <credentials.json>` (needs Core and the UI running; Playwright from `aquascope-3d/node_modules`).

## D. Environment variables
| Variable | Purpose | Default |
|---|---|---|
| `AQUASCOPE_AUTH` | `on`/`off`. `off` disables authentication and roles (development only) | `on` |
| `AQUASCOPE_ADMIN_USERNAME` / `_PASSWORD` | create the first admin when no user exists | none (no default account) |
| `AQUASCOPE_JWT_SECRET` | token signing key, ≥ 32 chars | generated per install |
| `AQUASCOPE_TOKEN_TTL_MIN` | token lifetime | 30 |
| `AQUASCOPE_DB` | SQLite file | `backend/data/ops/aquascope.db` |
| `AQUASCOPE_LOGIN_USER_LIMIT`, `_LOGIN_IP_LIMIT`, `AQUASCOPE_API_RATE_LIMIT` | rate limits per minute | 5, 20, 600 |
| `AQUASCOPE_STALE_AFTER_S` | age after which ingested readings are STALE | 300 |
| `AQUASCOPE_NEW_PASSWORD` | password for the CLI (else prompted) | – |

## E. Troubleshooting
| Symptom | Cause / fix |
|---|---|
| UI redirects to /login forever | token expired or backend down: sign in again; check `/api/city/health` |
| 401 on every call | `AQUASCOPE_JWT_SECRET` changed after tokens were issued; sign in again |
| `neural_model: not_available` in health | PyTorch not installed in the environment (install from the CPU index) |
| 429 at login | rate limit (5/min per user); wait 60 s |
| `AQUASCOPE_ADMIN_PASSWORD` ignored | it only applies when the users table is empty; use the CLI |
| 3D app cannot reach the API | it has no login; run Core with `AQUASCOPE_AUTH=off` for it (insecure) |
| Docker build slow | PyTorch CPU wheel is large |

## F. Operations (assessment)
* Logging: Python `logging` to stdout; credentials are never logged (checked by grep of the live log and by tests). No log shipping or monitoring stack is provided.
* Health: `/api/city/health` (public) and the container health check. No metrics endpoint.
* Backup/recovery: SQLite file or volume copy; restore by replacing the file while Core is stopped. Not automated, not tested.
* Retention: no automatic deletion of alerts, audit or readings (policy is an owner decision).
