# Performance report (NFR: diagnosis < 10 s)

Measured with `scripts/measure_latency.py` against the running stack (Core on `127.0.0.1:8077`, Windows 11, CPU only, authentication ON, engineer account). Raw rows: `perf.json`.
Method: 12 scenarios (8 fault classes, fresh seeds 880000-880011, severity 0.6) each created through the API (full EPANET simulation of 72 h) then diagnosed 3 times at hour 54
(36 diagnoses). "End to end" = simulation request + one diagnosis request for the same scenario.

| Stage | n | median | p95 | max |
|---|---|---|---|---|
| Simulation (`POST /api/city/scenarios`, EPANET + observation model) | 12 | 137.7 ms | 193.3 ms | 193.3 ms |
| ML inference reported by Core (`latency_ms`: features + physics + RF + GNN+GRU + fusion + explanation) | 36 | 192.9 ms | 234.2 ms | 239.6 ms |
| Diagnose API round trip (includes inference, JSON, auth, alert persistence) | 36 | 218.9 ms | 251.0 ms | 275.8 ms |
| API overhead (round trip − inference) | 36 | 18.0 ms (median) | | |
| Alert persistence (diagnosis finished → alert committed) | 12 new alerts | 0.5 ms | 7.3 ms | 7.3 ms |
| **End to end: inject fault → diagnosis returned** | 36 | **358.9 ms** | **419.8 ms** | **421.5 ms** |

Budget 10 s: **met with a ≥ 23× margin** on this machine. The benchmark file reports p50 272 ms / p95 327 ms for the diagnosis alone (taken from `evaluation_test.json`, consistent).

Not included / caveats
* One user, loopback, a warmed-up process. A cold process start took ~2.4 s for the first diagnosis (in-process measurement during the audit).
* The live dashboard stream replays a precomputed 72-hour record; the simulation cost is paid when the scenario is created (above), not per refresh.
* Concurrency was not load-tested beyond 3-4 parallel requests (earlier audit). The in-process simulation is serialised by a lock.
* The 10-second dashboard refresh is the wall-clock polling interval; browser-measured intervals were 9.9 / 10.0 / 10.0 s (earlier audit).
