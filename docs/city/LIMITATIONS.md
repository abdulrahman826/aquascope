# AquaScope City — limitations and open items

**Not implemented**
* AquaScope 3D adapter for `city-1.0.0`. The City dashboard lives in Core's frontend only. Local 3D (`7e712ee`) is unchanged and was **not** fast-forwarded:
  origin/main is 3 commits ahead with a 1,761-file diff (a redesign), so it needs a deliberate merge, not a blind fast-forward.
* Administrator API role (Core has none; configuration is by files/CLI). Facilitator reveal works through the existing key.
* Net1 defect B1 (Experiments tab crash) and the Net1 pressure-unit defect (psi labelled m) were **fixed on 2026-12-19** in Net1 (psi label, Experiments null-severity crash; see commit 5e28500) — historical note: they were unfixed when this document was first written; the City network avoids the unit problem by design and — the City network avoids the unit problem by design
  (native SI, tested) and Net1 files were left byte-identical to protect the frozen benchmark. Fixing Net1 needs an explicit decision.

**Not evaluated**
* Any real or field data; other networks; noise/mismatch beyond the simulated ranges; disagreement frequency and accuracy conditional on uncertainty state on test;
  the online detector on test; long-running (soak) behaviour of the 10 s stream; multi-user concurrency.

**Known weaknesses (measured)**
* Pump outage vs degraded confusion (F1 ≈ 0.73); exact leak pipe Top-1 29 %; exact local-demand junction 33 %.
* The GNN location head memorises training pipes (see `BENCHMARK_RESULTS.md`); the diagnosis ranks leaks with physics and uses the GNN as a second opinion.
* Physics posterior used for ranking is not calibrated; ambiguity flags are therefore conservative (many leak diagnoses end in INVESTIGATE rather than ACT-NOW).
* Fused abstention never triggered on test; a high percentage can coexist with disagreeing experts — the UI shows the uncertainty state next to the percentage.
* Hydraulic warning "pumps cannot deliver enough flow or head" appears for severe `pump_degraded` scenarios (physically meaningful, not an error).
* Single-process in-memory live sessions (lost on restart; the UI drops an unknown session and asks for a new scenario). Services must stay on loopback.
