# Contract 2.0: sign-off record

This replaces the unsigned approval table in `JOINT_CONTRACT_REVIEW.md` §6. That review covered contract 1.1.0, which
2.0 supersedes.

Contract 2.0 is already implemented, tested and merged to `main` in both repositories, at the owner's request. This
sign-off records that each developer has reviewed it and agrees to keep their repository conformant. **Only the
developer named in a row may fill it in.**

## What is being signed

| Item                                         | Pinned as (git object ids, identical on every platform)                         |
| -------------------------------------------- | ------------------------------------------------------------------------------- |
| `docs/integration/AQUASCOPE_CONTRACT_2.0.md` | blob `87fe27f0bc5e98a2bc9969f34116af4aab1d65d9` (`git hash-object <file>`)      |
| `Aquascope-3D/schemas/`                      | tree `4b334f7411f5bceedf176cf6c34ee7fd46b06f3d` (`git rev-parse HEAD:schemas`)  |
| Producer                                     | `backend/aquascope/contract/`, `backend/aquascope/live/`, `SCHEMA_VERSION = "2.0.0"` |

If either id differs when you check it, the contract changed after this record was written. Re-pin it before signing.

## Changes since the contract was written (2026-12-16)

None of these changes the contract's format. They are listed so that nobody signs without knowing about them.

1. **Confirmation rule tightened** (`docs/audit/PIPE_112_CONFIRMATION_FIX.md`). The K-way check now weighs every
   location of the fault family. Main may now say "investigate" where it used to "act now". The package fields and
   their meaning are unchanged (§2 R1).
2. **`/api/diagnosis` gained `physics.location_fits`.** This is the expert REST API, which is not part of the contract.
   Packages and `/api/live` do not carry it.
3. **Examples, library and Incident C re-exported** from a clean commit (`commit_dirty: false`). `registry/ROOTS.txt` and
   `library/ROOT.txt` were updated. Every package keeps its decision.
4. **Second separating reading** (same document as item 1). Main may take a second automatic reading before
   confirming. It is reported in `confirmation.reason` and `confirmation.evidence`, which are free text. The
   `measurement` section still holds the first reading. Main may now "act" where it used to "investigate", and the other
   way round. The format is unchanged. The packages were re-exported from `b7582df`. Five changed from "investigate"
   to "act now", each on the true location: `example-leak-investigate` (pipe 122; the id is kept, so the name no
   longer describes the outcome), and the library packages `abrupt-leak-111-high`, `abrupt-leak-121-low`,
   `valve-disturbance-11-high` and `valve-disturbance-121-high`.

## What each developer should check

**Main developer**

- [ ] §1 ownership: Main is the only source of the diagnosis, confirmation, plan, decision and `choices`.
- [ ] §2 R2/R3: identifiers are opaque. The reveal needs the facilitator key and is audited.
- [ ] §9 live API: endpoints, limits and error codes match `backend/aquascope/live/`.
- [ ] §10 the hydraulic model, and §11 versioning: no field meaning changes within 2.x.
- [ ] `cd backend && .venv\Scripts\python -m pytest -q` passes.

**3D developer**

- [ ] §1: 3D computes no engineering value. It shows Main's decision and choices.
- [ ] §3–§7: canonical JSON, layout, envelopes and sections match `Aquascope-3D/schemas/`.
- [ ] §2 R3: the operator build contains no reveal data (`npm run build` runs `check-dist`).
- [ ] §11: 1.0 packages are refused with "unsupported package version".
- [ ] `npx vitest run`, `npx playwright test` and `npm run test:joint` pass.

## Approval

| Role           | Name | Accept / Accept with changes / Reject | Date | Main commit reviewed | 3D commit reviewed |
| -------------- | ---- | ------------------------------------- | ---- | -------------------- | ------------------ |
| Main developer |      |                                       |      |                      |                    |
| 3D developer   |      |                                       |      |                      |                    |

For "Accept with changes", list the changes below. They become 2.x minor versions if additive, otherwise 3.0 (§11).

### Requested changes

_(none yet)_
