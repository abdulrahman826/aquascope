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
  - The gated pipeline is **0% ineffective or harmful** (0/240 hydraulic faults) with the corrected model and the
    neighbour separation gate. The previously-reported 2.9% (7/240) harmful rate is eliminated — see below.
  - Quote corrected-model figures for the running system.
- **Pipe 112 / pipe 21 ambiguity — fixed.** The 7 formerly-harmful cases were leaks on pipe 112 that the investigation
  wrongly confirmed as pipe 21 (adjacent pipes sharing junction 22). A single measurement at node 23 cannot separate
  them (≈ 1.3σ apart, below the 2.0σ threshold). **Fixed** by a topological neighbour-separation gate
  (`aquascope/remediation/confirmation.py:_neighbor_separation_check`): before any hydraulic fault is confirmed the
  gate computes the predicted residual separation between the confirmed pipe and every topologically adjacent pipe at
  the measurement node; if any adjacent pipe falls below `MIN_SEPARATION` (2.0σ) the result is downgraded to
  `INSUFFICIENT_EVIDENCE`. All 7 harmful cases now return `INSUFFICIENT_EVIDENCE` instead of a wrong confirmation.
  One true pipe 112 confirmation (seed 1000070) is also blocked (safe: it falls back to `investigate_first`); the other
  3 correct pipe 112 confirmations use a different verification path and are unaffected. Regression tests:
  `backend/tests/test_pipe112_regression.py` (10 tests).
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

- **Uncommitted state.** Both repositories carry uncommitted changes. All packages, examples and the library record
  `commit_dirty: true` against the base commits (`4f87b6e` / `7e712ee`). Re-export after committing (integration
  guide).
- **Untested hardware.** The target i5 / RTX 3050 / Intel hardware was not available. Performance was measured on an AMD
  Radeon 780M. GPU memory in bytes was not measured.
- **Visuals.** Layout is schematic; surroundings are illustrative. Tank level and pump head are not in Main's export. The
  leak is drawn at the pipe midpoint (EPyT-Flow's split point).
- **Untested by automation:**
  - the native Chrome file dialog of the Operator Exercise reveal;
  - the measurement-warning branch with real Main data (a synthetic fixture covers it);
  - multi-tab use of one session.
- **One known skipped test:** a positive control that needs the retired Incident A's reveal files (not on this machine).
