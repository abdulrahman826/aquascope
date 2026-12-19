# AquaScope City — network, faults, sensors, telemetry (R1)

Status labels used in all City documents: **Implemented** (code + automated test), **Experimental** (code exists, evidence limited),
**Proposed** (not built), **Not evaluated**. Everything below is synthetic (EPANET / EPyT-Flow simulation); nothing here is field data.

## 1. Network `aquascope-city-v1`  — Implemented
* File `backend/data/networks/AquaCity.inp` (source of truth), generated deterministically by `aquascope/city/build_network.py`
  (seed 20261218), summary in `backend/data/networks/AquaCity.summary.json` (`python -m aquascope.city.network`).
* Native SI units (CMH demands, Hazen-Williams, metres). Reported pressure = hydraulic head − elevation, **in metres**. A test
  (`test_pressure_is_in_metres_not_psi`) checks this against the EPANET engine; the Net1 psi-labelled-m defect cannot occur here.
* Counts, reported separately: **74 junctions, 2 reservoirs, 3 tanks (79 nodes); 106 pipes, 2 pumps (108 links); 0 valves**;
  30 independent loops; 3 zones (A 23 / B 23 / C 28 junctions); elevation 35.0–60.4 m.
* Fault-free 72 h hydraulics: junction pressure min 38.9 / mean 50.3 / max 66.6 m; pumps ≈ 49–52 L/s each; tanks cycle (740–1210 m³);
  supply equals demand every step (test: mass balance < 0.01 L/s).
* Net1 and its frozen benchmark are not modified (test `test_net1_and_its_frozen_benchmark_are_untouched`; the City code is a parallel
  package `aquascope/city/`).

## 2. Fault families — Implemented
Four families, 11 subtypes (+ `normal`), every scenario record has: scenario id, model id, family, subtype, location, onset
(`start_time` s), severity, seed, ground truth (hidden from operators), telemetry reference.

| Family | Subtypes | Location type | Layer |
|---|---|---|---|
| leak | abrupt_leak, incipient_leak | pipe id (103 leakable pipes; split-pipe emitter, hyd-2 corrected) | hydraulic |
| sensor | sensor_bias, sensor_drift, sensor_stuck, sensor_dropout | sensor id (PS01–PS16, FS01–FS08) | **measurement only** (hidden hydraulic state unchanged; test) |
| pump | pump_outage (state 0), pump_degraded (speed 0.65–0.92) | PU1 / PU2 | hydraulic |
| demand | demand_increase, demand_decrease (zone-wide), demand_local (+3–12 L/s at a junction) | zone A/B/C or junction | hydraulic |

Net1's ten classes are not relabelled; Net1 `valve_disturbance` has no City equivalent and is not one of the four families.
Missing readings are `NaN` internally and `null` on the wire — never zero-filled.

## 3. Sensors — Implemented
Placed by greedy leak-sensitivity coverage/resolution (`placement.py`, min 3 hops apart, ≤4 dead-end nodes), stored in
`AquaCity.sensors.json` and served by `GET /api/city/sensors` — the frontend contains no coordinates or IDs.
16 pressure sensors (PS01–PS16, junctions) and 8 flow sensors (FS01–FS08: both pump discharges, three tank connections, three busiest
transfer mains). Each has id, type, node/link, zone, x/y, unit.

## 4. Telemetry and clocks — Implemented
Three clocks are kept separate:

| Clock | Value | Meaning |
|---|---|---|
| hydraulic step | 900 s | EPANET solver step |
| telemetry sample interval | 900 s simulated | one sample per sensor per step; 288 samples = 3 simulated days |
| dashboard refresh | **10 s wall clock** | each tick reveals `steps_per_tick` (default 4 = 1 simulated hour) new samples |

Telemetry payload: `time_s`, `pressure{sensor: [m]}`, `flow{sensor: [L/s]}`, `status{sensor: ok|no_data|stale}`, scenario id, model id,
units. Contract `city-1.0.0` (additive to contract 2.0; no 2.0 field was changed).
API (`/api/city`): `health, network, sensors, fault-catalog, model, evaluation, scenarios (POST/GET), scenarios/{id}/telemetry?since&end,
scenarios/{id}/diagnose, live/sessions (POST/DELETE), live/sessions/{id}/frame?since, live/sessions/{id}/diagnose`;
facilitator: `POST /api/privileged/city/scenarios/{id}/reveal` (needs `X-AquaScope-Reveal-Key`).
Roles: operator = every `/api/city` route (no truth ever returned); facilitator = reveal key; **administrator role does not exist in
Core** — config changes are file/CLI operations, not an API role (not implemented, stated honestly).
