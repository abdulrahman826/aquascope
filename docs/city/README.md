# AquaScope City (R1 + R2) — index and status

Branch `feature/r1-r2-city-network` (local, **nothing committed, nothing pushed**). Code: `backend/aquascope/city/`, tests `backend/tests/test_city_*.py`,
UI `frontend/src/app/city/` + `frontend/src/components/city/`, artefacts `backend/data/city/` (large telemetry file git-ignored).

| Document | Content |
|---|---|
| `NETWORK_AND_FAULTS.md` | network spec, fault families, sensors, telemetry contract `city-1.0.0`, clocks, roles |
| `DIAGNOSIS_METHODOLOGY.md` | physics + RF + hybrid + GNN/GRU, fusion, confidence method, evidence, localisation metric |
| `BENCHMARK_RESULTS.md` | measured held-out results with counts, weaknesses, negative results |
| `DASHBOARD_AND_REPRODUCTION.md` | dashboard behaviour, exact commands to reproduce everything |
| `LIMITATIONS.md` | what is not done / not evaluated / known defects |

Status vocabulary — **Implemented** (code + automated test) · **Experimental** (works, thin evidence) · **Proposed** (not built) · **Not evaluated**.
