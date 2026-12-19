# Net1 pressure unit correction (psi, not metres)

**Defect.** Net1 node pressures were labelled `m` (contract 2.0 `units.pressure`, UI, narratives). They are **psi**. Cause: Core loads the
US-unit Net1 INP with the EPANET flow unit set to CMH. EPANET converts elevation (ft→m), diameter (in→mm), length and demand to metric, and head is
metres, but the reported pressure stays in psi. Verified with the EPANET API (junction 11: elevation 216.408 m, head 300.298 m,
`EN_PRESSURE` 119.257 = (300.298 − 216.408 m) × 1.4223 psi/m).

**Fix (decision: relabel, no number changed).** `config.PRESSURE_UNIT = "psi"` is the single source; contract units dicts
(`contract/package.py`, `engine.py`, `network.py`, `simulation.py`), narrative strings and frontend labels use it. No stored or computed value
was converted, so the Net1 dataset, models, physics parameters, frozen benchmarks and pre-registered experiments are valid unchanged.
Verification: the 4-preset route payloads were regenerated and, with `psi` mapped back to `m`, hash-identical to the previous snapshots for both
hydraulic models; the two snapshot files were then re-recorded.

**Not converted on purpose.**
* Identifiers ending `_m` that hold pressure (`reading_m`, `min_pressure_m`, `pressure_sigma_m`, `predicted_h1_m`, `difference_m`,
  `min_pressure_margin_m` …) keep their names for contract stability; for Net1 they are in psi. Tank levels, elevations, lengths and distances in
  metres are genuinely metres.
* `MIN_SERVICE_PRESSURE_M = 20` is passed to EPANET's pressure-driven demand model in EPANET's own unit, so it is **20 psi (≈ 14.1 m)**, not 20 m.
* Remediation `excess_headloss_removed_m` / pump-benefit texts were not re-derived; they may mix head (m) and pressure (psi) and still say "m".
* City (`aquascope-city-v1`) is native SI and reports real metres; Net1 and City therefore use different pressure units. Always read `units.pressure`.

**Contract migration.** `units.pressure` of Net1 packages changes from `"m"` to `"psi"` (contract version string unchanged; values unchanged). Consumers
that hard-require `"m"` must accept `"psi"` — the AquaScope 3D validator (`src/scenario/sim.ts`) did; see the 3D change.

**Conversion when needed:** metres of head = psi / 1.4223343 (`config.PSI_PER_METRE_HEAD`).
