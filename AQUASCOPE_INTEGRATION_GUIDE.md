# AquaScope integration guide

The two repositories must sit side by side:

```
<parent>/aquascope       AquaScope Main
<parent>/Aquascope-3D    AquaScope 3D
```

Contract: `docs/integration/AQUASCOPE_CONTRACT_2.0.md`.

## Setup (Windows)

```
# Main
cd aquascope\backend
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.lock.txt
.venv\Scripts\python -m pytest -q                 # 329 passed expected

# 3D
cd ..\..\Aquascope-3D
npm ci
npm run build
```

## Run

```
# terminal 1: Main (binds 127.0.0.1 only; refuses other addresses)
cd aquascope\backend
.venv\Scripts\python -m aquascope.serve --port 8077

# terminal 2: 3D (production build; /api proxied to Main)
cd Aquascope-3D
npm run preview          # http://localhost:4173
```

| Variable                          | Where | Meaning                                                                 |
| --------------------------------- | ----- | ----------------------------------------------------------------------- |
| `AQUASCOPE_MAIN_URL`              | 3D    | Main's address for the dev/preview proxy (default `http://127.0.0.1:8077`) |
| `AQUASCOPE_REVEAL_KEY`            | Main  | facilitator key (≥16 characters); otherwise `backend/data/live/reveal_key.txt` (generated once, git-ignored) |
| `AQUASCOPE_HYDRAULIC_MODEL`       | Main  | `aquascope-hyd-2` (default) or `aquascope-hyd-1` (legacy, benchmark reproduction only) |
| `AQUASCOPE_ARTIFACT_DIR`          | Main  | alternative artefact set (benchmark studies); declares its model in `hydraulic_model.txt` |
| `AQUASCOPE_LIVE_DIR`              | Main  | live data directory (reveal key file and audit log)                     |
| `AQUASCOPE_LIVE_IDLE_TTL_S`, `..._ABSOLUTE_TTL_S`, `..._MAX_SESSIONS`, `..._MAX_PENDING`, `..._TIMEOUT_*_S` | Main | session limits (contract §9) |
| `AQUASCOPE_LIVE_ALLOW_REMOTE=1`   | Main  | **unsafe**: accept non-loopback peers and hosts (there is no TLS)       |

## Security

- **Loopback only, by default and enforced twice:** the launcher refuses non-loopback binds, and the middleware refuses
  non-loopback peers and Host names.
- **Session routes need the bearer token** returned at creation. The reveal also needs the facilitator key and a
  recorded decision, and locks after 5 failures.
- **The 3D client stores the session token in `sessionStorage`** (tab-scoped), to resume after a reload. It never stores
  the facilitator key.
- **Every live response is `no-store`.**
- **Privileged audit trail:** `backend/data/live/audit.jsonl` holds creations (including the true spec), decisions and
  reveal attempts. It is local and git-ignored. Treat it as truth-bearing.

## Producing packages

See contract §8. After a Main commit, regenerate the stamped artefacts so they carry the clean commit:

```
cd aquascope\backend
.venv\Scripts\python scripts\export_package.py examples
.venv\Scripts\python scripts\export_package.py library --out ..\..\Aquascope-3D\library
.venv\Scripts\python scripts\export_package.py export --inputs ..\private\incident-c.inputs.json --out ..\..\Aquascope-3D\packages\incident-c --replace
# then update Aquascope-3D/registry/ROOTS.txt with the printed roots, and rebuild 3D
```

Packages produced from an uncommitted tree say so (`commit_dirty: true`). Everything shipped was re-exported on
2026-12-16 from clean commit `612929a` (`commit_dirty: false`). Run `library` and `export` first and `examples` last:
the examples are written inside the Main repo, so any later export would see a dirty tree.

## Tests across the boundary

| Command (3D repo)       | Needs                    | Checks                                                       |
| ----------------------- | ------------------------ | ------------------------------------------------------------ |
| `npx vitest run`        | Main checkout beside it  | Main's examples through the 3D importer; library; Incident C |
| `npm run test:joint`    | Main checkout + its venv | starts its own Main (127.0.0.1:8079) and preview (4174)      |
| (Main) `pytest tests/test_contract_canonical.py` | 3D checkout beside it | Main's encoder against the 3D corpus           |
