# Docker: static review

**Status: NOT TESTED.** The Docker daemon is not running on this machine (`docker ps` fails). No image was built, no container was started, and no health check was observed. Nothing below is an execution result; it is reading of the files only.
Checked by inspection: `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `deploy.env.example`, both `.dockerignore` files, `backend/requirements.lock.txt`.

## What looks right
* Backend installs from `requirements.lock.txt` (the set the 499-test fresh-venv run used); the lock has no Windows-only packages (`colorama` is pure Python); `torch==2.16.0` resolves to the CPU wheel (`2.16.0+cpu`) because the CPU index is added and local versions sort higher.
* Non-root user (`aqua`, uid 10001); `data/ops` and `data/live` are `.dockerignore`d so the database, JWT key file and **reveal key are never baked into the image**; named volumes `aqua_ops` and `aqua_live` hold them (Docker seeds a new named volume with the image directory's ownership, so the non-root user can write).
* Required secrets use `${VAR:?}`: compose refuses to start without admin name/password and JWT secret; `deploy.env` is git-ignored; `deploy.env.example` has no values.
* Ports are published on host `127.0.0.1` only; `AQUASCOPE_AUTH` is forced to `on`.
* `HEALTHCHECK` calls `/api/city/health` (which does not require authentication).
* The frontend's `NEXT_PUBLIC_API_BASE` is a build argument (baked at build time), default `http://localhost:8077`, which is in the CORS allow-list.

## Risks I could not rule out (all unverified)
1. **Loopback guard bypassed inside the container.** Uvicorn is started directly on `0.0.0.0`, so `aquascope.serve`'s "refuse non-loopback" check does not run. Safety depends on compose publishing only `127.0.0.1`; `docker run -p 8077:8077` by hand would expose a service with no TLS.
2. `python:3.12-slim` may lack system libraries needed by `epanet-plus`/EPyT-Flow native code (e.g. `libgomp1`); unknown until a build is attempted.
3. `data/audit` (Net1 evidence log) and `data/scenarios` are not volumes, so they are lost when the container is recreated.
4. The image copies ≈ 36 MB of `backend/data` (models, 91 MB-class datasets live in `data/city`); build size and time are unmeasured.
5. Frontend runtime stage copies the whole build stage (including dev dependencies and sources) and runs `npx next start`; works if `npx` resolves the local `next` binary offline; unverified. I changed the copy to `--chown=node:node` so the non-root `node` user can write `.next/cache` (an untested edit made during this review).
6. SQLite on a Docker volume: fine on Linux named volumes; not appropriate on some network file systems.
7. No resource limits, log rotation or restart back-off configured beyond `restart: unless-stopped`.

## To close this item (needs a machine with Docker)
`docker compose --env-file deploy.env up --build`, then `curl http://127.0.0.1:8077/api/city/health`, log in at `http://127.0.0.1:3000`, create an alert, `docker compose down && up` and confirm the alert persists, then `docker compose down -v` only on a test machine.
