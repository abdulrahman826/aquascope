# AquaScope: known limitations (2026-12-15)

## Scientific and engineering

- **Simulation only.**
  - One network, EPANET Net1. Synthetic demands, noise and faults.
  - No SCADA data, no field validation, no multi-network generalisation.
  - "Measurements" are virtual readings of the simulated network plus noise.
- **Benchmark numbers depend on the hydraulic model** (`docs/audit/P1_HYDRAULIC_ROOT_CAUSE.md`):
  - The published figures (e.g. macro-F1 0.923, "0% ineffective or harmful") were produced with the legacy model, whose
    leak placement doubled the leaking pipe's length.
  - Under the corrected model, the same frozen models give macro-F1 0.928 and ECE 0.044. Leak localisation top-3 drops
    to 75.0% (from 81.7%).
  - With the 2026-12-15 code, the gated pipeline was **ineffective or harmful in 2.9% (7/240)** of hydraulic faults.
    With the complete-family K-way check and a second separating reading (2026-12-16,
    `docs/audit/PIPE_112_CONFIRMATION_FIX.md`) it is **0.0% (0/240)** on a new held-out split, with 0 wrong
    confirmations, and it acts on 37.9% of faults (single-reading check: 28.3%, 1 harmful).
  - Quote corrected-model figures for the running system.
- **Pipe 112 / pipe 21 needs two readings.** These adjacent pipes meet at junction 22, and one reading at junction 23
  barely separates them. The K-way check now weighs every location of the family, and Main takes a second reading at
  the junction that best separates the winner from its strongest rival. That blocks every known 112 → 21 case. The
  cost: most confirmations now need a second gauge visit, and the two readings are treated as independent although
  their model errors may be correlated.
  A stricter neighbour-separation gate (`f1695c9`) reached 0/240 but acted on only 24.6% of faults and also refused
  decisive readings, including the guided-demo leak. It was removed by decision on 2026-12-16 (same document).
- **Legacy-model remediation figures are historical.** Under `aquascope-hyd-1` the stricter check changes decisions. For
  example, the guided-demo leak preset becomes "investigate". The published legacy figures (35.0% acts, 0.0% harmful)
  come from code up to `295fb05`. The frozen core benchmark still reproduces exactly.
- **Models were not retrained** on corrected data. The classifier was trained on legacy-model scenarios. It performs
  as well or better on corrected data, but its training distribution differs.
- **Fault-free scenarios** sometimes give `AMBIGUOUS_DIAGNOSIS` (2 of 12 fault-free seeds tried during example selection), so Main says
  "investigate" for a healthy network. Detection reports 0.2 false alarms per day.
- **Remaining EPyT-Flow quirks:**
  - In the legacy model, a demand-anomaly event reads the unperturbed base demand. Preserved under `aquascope-hyd-2` too,
    so that non-leak scenarios stay byte-identical.
  - Valve disturbances are a minor-loss surrogate (Net1 has no valves). Isolation is idealised.
- **Interventions are not operational instructions.** No valve inventory exists; physical isolation feasibility is
  unknown.
- **Investigation** separates only the top two hypotheses; it is not an expected-value optimiser.

## Integration and security

- **Single machine.** Loopback only, no TLS, no user accounts.
  - The facilitator key is a shared secret in a local file.
  - Session tokens live in the tab's `sessionStorage`.
  - `AQUASCOPE_LIVE_ALLOW_REMOTE=1` is unsafe.
- **Integrity, not authenticity.** Commitments prove that the truth did not change after the decision. They do not prove
  who produced a package, or that the simulation is physically right.
- **The REST API (`/api/*`) is an expert/benchmark interface**, not operator-safe:
  - it exposes `/api/scenarios/{id}/ground_truth`;
  - its run spec carries the seed and start time;
  - its ids are deterministic.

  Operator-facing use goes through the live API and packages only.
- **The privileged audit log** (`backend/data/live/audit.jsonl`) contains true specs; retention is unmanaged.
- **The EPANET worker cannot be killed mid-run.** A job past its deadline is reported as `timeout` and its late result
  discarded, but the thread finishes the current step (at most about 2 s observed).
- **Sessions are in memory.** A Main restart loses them, and the client reports this.

## Product

- **Provenance is clean, signatures are not.** On 2026-12-16 the examples, the library and Incident C were re-exported
  from a clean commit (`commit_dirty: false`), last at `b7582df`. Contract 2.0 is still unsigned by both developers
  (`docs/integration/CONTRACT_2.0_SIGNOFF.md`).
- **Untested hardware.** The target i5 / RTX 3050 / Intel hardware was not available. Performance was measured on an AMD
  Radeon 780M. GPU memory in bytes was not measured.
- **Visuals.** Layout is schematic; surroundings are illustrative. Tank level and pump head are not in Main's export. The
  leak is drawn at the pipe midpoint (EPyT-Flow's split point).
- **Untested by automation:**
  - the native Chrome file dialog of the Operator Exercise reveal;
  - the measurement-warning branch with real Main data (a synthetic fixture covers it);
  - multi-tab use of one session.
- **One known skipped test:** a positive control that needs the retired Incident A's reveal files (not on this machine).
