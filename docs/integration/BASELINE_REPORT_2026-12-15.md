# Baseline report: state of both repositories before the completion mission

Recorded 2026-12-15, before any code change. Everything here was observed directly in the checkouts. Nothing comes
from earlier reports.

## Environment

| Item     | Value                                                                                       |
| -------- | ------------------------------------------------------------------------------------------- |
| OS       | Windows 11 Pro 10.0.26300                                                                   |
| Python   | 3.12 (Main `backend/.venv`: EPyT-Flow 0.17.4, epanet-plus 0.3.2, FastAPI, scikit-learn 1.9) |
| Node     | v24.21.0, npm 11                                                                            |
| Browsers | Installed Google Chrome; Playwright 1.66.0 uses `channel: "chrome"`                         |

## Repositories

| Repo              | Path                                         | Branch | HEAD at start | Remote                                    |
| ----------------- | -------------------------------------------- | ------ | ------------- | ----------------------------------------- |
| AquaScope Main    | `C:\Users\origi\OneDrive\Zain\New folder\aquascope`    | `main` | `59c6259` → fast-forwarded to `4f87b6e` | `github.com/abdulrahman826/aquascope`    |
| AquaScope 3D      | `C:\Users\origi\OneDrive\Zain\New folder\Aquascope-3D` | `main` | `7e712ee` (unchanged)                   | `github.com/abdulrahman826/Aquascope-3D` |

### The Main commit discrepancy (`4f87b6e` vs `541a68b`)

- The local `main` was at `59c6259`. That is the tip of the remote branch `final-validation-3d-readiness`, and the local
  clone did not contain `4f87b6e` or `541a68b` at all.
- `git ls-remote` showed remote `main` at `4f87b6e`. `git fetch` (read-only for local branches) brought in 14 commits:
  `ff0e160 … 541a68b → 4f87b6e`.
- `541a68b` ("P1: close scenario-ID and API spec truth leaks") is the parent of `4f87b6e` ("P3/P4: joint contract review
  document"). `4f87b6e` only adds `docs/integration/JOINT_CONTRACT_REVIEW.md`. The review names `541a68b` because it
  was written about that commit's code. **Both references are correct. `4f87b6e` is the current Main HEAD; it has the same
  code as `541a68b` plus one document.**
- `origin/main..main` was empty, so local `main` was fast-forwarded to `4f87b6e` (`git merge --ff-only`). Nothing was
  rewritten or lost.
- Safety branches were created: `backup/pre-mission-59c6259` (Main) and `backup/pre-mission-7e712ee` (3D).

### AquaScope 3D commit

`7e712ee` is both the local and the remote `main` HEAD (`git ls-remote`). It is current.

### Working trees

- Main: clean, except the untracked `new-task.md` (the mission brief; left untouched). The git-ignored folders
  `backend/.venv`, `backend/data/scenarios` (run cache) and `backend/data/audit` are present.
- 3D: clean. `node_modules` was missing. `npm ci` installed it from the lockfile, with no dependency changes.

## Test results at the baseline (executed)

| Suite                                                 | Command                                             | Result                                       |
| ----------------------------------------------------- | --------------------------------------------------- | -------------------------------------------- |
| Main backend                                          | `backend\.venv\Scripts\python -m pytest -q`         | **256 passed, 1 failed** (37 s)              |
| 3D typecheck                                          | `npx tsc --noEmit`                                  | pass                                         |
| 3D lint                                               | `npx eslint .`                                      | pass                                         |
| 3D unit                                               | `npx vitest run`                                    | **108 passed, 13 skipped**                   |
| 3D build                                              | `npm run build`                                     | pass (`check-dist OK`)                       |
| 3D browser (Playwright, installed Chrome)             | `npx playwright test`                               | **43 passed, 8 skipped**                     |

The 13 skipped unit tests and the 8 skipped browser tests need the facilitator's local reveal files. Those files are
deliberately not in the repository.

### The Main failure: `tests/test_route_snapshots.py::test_route_payloads_unchanged`

**Diagnosis: a stale snapshot, not a defect.** The snapshot was recorded at `ff4e384`. At the next commit, `541a68b`, two
things changed on purpose: the scenario-ID format (`abrupt_leak-5626327110` became `5626327110`) and the redacted run
spec. To check this, the full route payloads were dumped at `ff4e384` (in a temporary `git worktree`) and at `4f87b6e`,
then diffed field by field.

The only differences are:

- `scenario_id` in every response;
- `spec.event_class`, `spec.location` and `spec.severity` removed from `POST /api/scenarios/run`.

No engineering value changed.

## Defects and gaps found during the baseline inspection

| #   | Area                  | Finding                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| --- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1  | Hydraulics (critical) | **The P1 report's root cause is wrong.** A 1 µm leak gives exactly the same pre-onset deviation as the real leak. So the deviation does not come from the leak being active from t=0: the emitter is 0 until `start_time`, as EPyT-Flow's code says. The real cause is that `epanet_plus 0.3.2 split_pipe` gives **both** halves the **full** original length, so the leaking pipe is twice as long for the whole run: up to 0.45 m on pipe 31, 2.4 m on pipe 121, 21 m on pipe 10. See `docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md`. |
| B2  | Hydraulics            | With model mismatch, EPyT-Flow applies the random perturbation after the split. The added pipe and the re-indexed links shift the draws, so a leak scenario's "true network" is not the fault-free network with the same seed (up to 13 m before onset at mismatch 0.15).                                                                                                                                                                                                                                                                                             |
| B3  | Identifiers           | `scenario_id = sha1(spec)[:10]` is deterministic. The operator-visible run spec carried `seed`, `mismatch`, `pressure_noise` and `start_time`. With those, the hidden class, location and severity can be recovered by enumerating the few possible values and comparing hashes. `start_time` is also the true fault onset.                                                                                                                                                                                                                                           |
| B4  | Privileged state      | `GET /api/privileged/hidden_state/{sid}` has no authentication. It is protected only by a URL-prefix convention.                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| B5  | Contract              | Three package formats coexist: Main's exporter "1.1.0" (`operator/` and `reveal/`, pretty JSON, no envelopes); the 3D contract v1.0 (canonical JSON, envelopes, reveal commitment), produced by a 3D-side interim extractor; and the 3D library format `aquascope.scenario`, which holds operator data and truth in one file. `decisions.choices` is computed on the 3D side by calling Main's private functions (`_naive`, `_rec_iv`).                                                                                                                                 |
| B6  | Live path             | The 3D app's "live" mode is a Node proxy (`scripts/live-server.mjs`). It runs Main's internal functions in an isolated copy of an old Main commit (`c569ccc`). Main has no live API: `docs/LIVE_API_SPEC.md` is a plan.                                                                                                                                                                                                                                                                                                                                                  |
| B7  | Examples              | `docs/integration/examples/` holds pre-P1 packages. Their scenario IDs and specs contain the truth.                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| B8  | Recorded 3D data      | The 3D Scenario Library (98 scenarios) and its `library/sim` sidecars were generated at `c569ccc` with the doubled-length leak pipe (B1), so their pre-onset leak-pipe state is wrong.                                                                                                                                                                                                                                                                                                                                                                                 |
