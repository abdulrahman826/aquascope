# 2D-to-3D pipe inspection and crack visualisation: audit, design, status

Scope: Core (`aquascope`, branch `fix/net1-b1-units`) and AquaScope 3D (`aquascope-3d`, local `main` at 7e712ee, 3 commits behind origin; **not** fast-forwarded). Nothing here is committed or pushed.

## 1. Audit result (source code, not READMEs)

| Question | Finding |
|---|---|
| Which "2D network" exists? | Core's Next.js `NetworkMap.tsx` (SVG). It had node click only; pipes were not selectable. 3D has no 2D map of its own. |
| Where is Three.js / the Blender assets? | Only in 3D (`@react-three/fiber`, drei, `public/assets/*.glb`: junction, elbow, pump, tank, ...). **There is no pipe GLB**: pipes are parametric (`scene/pipes.tsx`). Core's frontend has no Three.js. |
| Canonical pipe id | Core link id string (`"11"`, `"111"`). 3D wraps it as `link:<id>` (`ComponentRef`); node ids are `node:<id>`. |
| Existing damage representation | Only a leak (`ground_truth.physical_parameters.diameter_m`, one equivalent circular orifice diameter) and the `Leak` particle effect. No crack geometry, length, width, depth or orientation existed anywhere. |
| Truth separation | Operator half of the package never carries truth; the `truth` section is in the reveal half (`contract/package.py`), released by the facilitator reveal. REST operator routes redact the scenario spec. |
| Tests | Core: pytest (418). 3D: vitest (133), Playwright e2e (57), plus a new visual harness (6). |

### Conflicts with the prompt and the smallest safe adaptation
1. **"Click a pipe in the existing 2D network, open the 3D view."** The 2D map is in Core's UI, the 3D renderer is a separate repo and process. Adaptation: Core's 2D map selects a pipe by canonical id and offers an *Open 3D inspection* link `…/#pipe/<id>` to the 3D app (loopback by default, `NEXT_PUBLIC_AQUASCOPE_3D_URL`). The 3D app opens the inspector from that deep link and from its own network view. No Three.js was added to Core's UI.
2. **"Reuse the Blender GLB pipe assets."** No pipe GLB exists. Adaptation: the isolated pipe reuses the same parametric pipe approach plus a reusable parametric damage component. No per-pipe asset.
3. **"Core must know crack length/width/depth."** It did not. The simulator knows only the equivalent orifice diameter. Adaptation (see 2): Core now *defines* crack shape as a rectangular equivalent of the simulated opening area when a scenario is generated with `damage_type`; otherwise the shape is UNKNOWN. Depth is never invented.
4. **"Live generation in 3D."** 3D's live server (`scripts/live-server.mjs`) runs a pinned copy of Core, so it does not see the new `damage_type` field until that copy is updated. Not wired (see section 5).

## 2. What Core now does

* `aquascope/damage.py`: `DamageRecord` (schema `damage-1.0`), `Dimension{value, unit, provenance, uncertainty, source}`. Provenance: `SIMULATION_GROUND_TRUTH | MEASURED | ESTIMATED | UNKNOWN`. UNKNOWN carries no value (never 0); negatives rejected; MEASURED/ESTIMATED need a source; intervals only for ESTIMATED and must contain the value; crack must fit the pipe.
* `ScenarioSpec.damage_type` (optional, leak classes only: `longitudinal_crack | transverse_crack | burst`). `spec_dict()` omits it when unset, so **every existing scenario id, export and snapshot is unchanged**.
* Ground truth (reveal half only): opening area `A = pi d^2 / 4` from the simulated orifice diameter (exact); position 0.5 (the EPANET leak node splits the pipe in half); for a typed damage L x W = A with L/W = 30 (cracks) or 2 (burst) (**a generator convention, not a measurement**); circumferential angle deterministic from the seed; depth UNKNOWN; discharge = Core's own EPANET leak flow.
* `truth.data.damage` is added to the truth section only for leak scenarios (non-leak truth files are byte-identical to before).
* Operator route `GET /api/scenarios/{id}/damage`: a model hypothesis only. Status `SUSPECTED_NOT_CONFIRMED`, type `unclassified`, every dimension UNKNOWN, label "SUSPECTED - NOT CONFIRMED". It never reads ground truth.
* Live sessions accept `damage_type` (hidden until reveal).
* Hydraulic consistency (`orifice_check`): reports the Cd implied by `Q = Cd*A*sqrt(2gH)` against Core's leak flow and whether it is in 0.5-1.0. It never replaces Core's flow. For the fixture scenario the implied Cd is 0.747. `A ~ L x W` is a simplification; the drawing is a *visual representation*.
* Pressure is psi on Net1 (see `NET1_PRESSURE_UNIT.md`); the head for the orifice equation is `psi / 1.4223343` metres.

## 3. What 3D now does

* `src/damage/record.ts`: strict runtime validator for the damage record (no `any`); `parseDamageTruth` throws on any violation. `normaliseReveal` carries it as `Revealed.damage`.
* `src/damage/geometry.ts`: pure parametric shape (`band` for longitudinal/transverse, `opening` for burst/unknown shape with known area, `none` for a hypothesis or missing data); hairline cracks drawn at a minimum visible width **and flagged**; deep-link parser `#pipe/<id>` (opaque id, charset-restricted).
* `src/damage/PipeDamage.tsx`, `src/inspect/PipeInspect.tsx`: isolated pipe (default) with orbit/zoom/pan, Fit, Reset, Close, and a Network-context mode that returns to the existing 3D twin with the pipe selected. The twin is untouched otherwise and gained an *Inspect pipe in 3D* button.
* Confirmed damage only through the existing reveal switch (`showTruth`) and only when the record's pipe equals the selected pipe. A hypothesis draws an amber ring and **no** crack geometry. Unknown dimensions read "Not established".
* Pressure-unit migration: the validator and every pressure label accept `psi` (and legacy `m`) and read the unit from the package.

## 4. Verification (actual commands and results)

| Command | Result |
|---|---|
| Core `pytest tests -q` | 418 passed |
| Core `tsc --noEmit`, `eslint src`, `next build` (frontend) | clean |
| 3D `npx tsc --noEmit`, `npx eslint .`, `prettier --check src tests` | clean |
| 3D `npx vitest run` | 14 files, 133 tests passed |
| 3D `npm run build` + `npx playwright test` | 57 passed (includes 6 new pipe-inspect specs; Intel UHD, median frame 2.6 ms, p95 4.2 ms, 210 draw calls) |
| 3D `npx playwright test -c playwright.harness.config.ts` | 6 passed (real Core damage records rendered in Chrome; longitudinal/transverse bands, burst/unknown opening, hypothesis ring only, normal pipe has no damage objects) |
| Core UI in Chrome (scratch script) | pipe click selects by id, halo moves on repeat selection, `Open 3D` href is `http://127.0.0.1:5173/#pipe/11`, DOM has no crack/burst text for a hidden-damage scenario, no page errors |

## 5. Honest status

**Implemented and tested:** Core damage model, provenance, validation, additive contract, hypothesis route, truth-side payload, id stability; 2D pipe selection and operator panel; 3D isolated inspector, parametric geometry for all four types, suspected-vs-confirmed separation, unknown handling, deep link, safe errors, no stale state; psi migration in 3D.

**Partial:**
* The 3D app shows confirmed damage only when a revealed package contains `truth.data.damage`. The committed 3D library/packages were exported before this change, so none contains damage; the end-to-end "reveal shows the crack" path is covered by unit tests plus the visual harness on real Core output, **not** by a library scenario in the app.
* The 3D `truth` JSON schema does not yet name `damage`; the loader validates it itself (the schema allows extra properties).
* Leak particles are not drawn in the isolated view (the existing `Leak` effect is scaled for the network scene). The Core-reported discharge is shown as a number only.
* Pressure labels in already-exported 3D packages still say "m" for what are psi values (those packages are hash-bound); re-export from the corrected Core fixes it.

**Not implemented:** live generation of typed damage from 3D (its live server uses a pinned Core copy); calibrated-image measurement (Feature F is an extension point only: `MEASURED`/`ESTIMATED` provenance and `source` exist in the record; no CV, no claim that telemetry determines crack size); material (Core has none; shown "not in Core's data"); an end-to-end test of the reveal key path for damage in the live 3D flow.

**Mandatory-test coverage:** most of the 35 listed cases map to the tests above; the visual/regression ones (zoom/pan interaction, GPU on RTX 3050, memory growth over repeated selections) were not measured separately. The only GPU measured here is Intel UHD.

## 6. Risks
* `crack_length/width` for typed scenarios are generator conventions: they must not be presented as a physical model of crack mechanics.
* Releasing `truth.data.damage` changes the reveal file bytes for leak packages, so those packages have new hashes (non-leak packages are unchanged).
