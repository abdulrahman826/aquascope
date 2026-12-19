# Real-world water-utility readiness

Each line is classified: **Implemented** (code exists), **Tested** (an automated or executed check exists), **Proposed** (design only), **Unverified** (an assumption about the real world).

| Area | Classification | Detail |
|---|---|---|
| Simulated vs real data | Implemented + Tested (partially) | Live frames and `/health` carry `data_source: SIMULATED`; the header shows a "SIMULATED data" chip; alerts store `data_source`. Core cannot produce LIVE_DEVICE data. Tested: `test_health_labels_data_source…`; UI sweep |
| Ingestion boundary (SCADA/IoT/CSV) | Implemented + Tested; **no connector** | `POST /api/ops/ingest/readings`, status endpoint, payload contract in `aquascope/ops/ingest.py` (sensor id, quantity, value, unit, UTC timestamp, source id/type), unit conversion (psi, kPa, bar, m3/h…), range, clock-drift (future > 60 s) and duplicate checks, per-reading rejection reasons. 16 tests. States: LIVE_DEVICE / IMPORTED (fresh), STALE (> `AQUASCOPE_STALE_AFTER_S`), UNAVAILABLE (never seen), SIMULATED (simulator). **Not wired to the diagnosis engine** (`consumed_by_diagnosis: false` in the status response; `test_ingested_readings_do_not_influence_diagnosis` proves identical diagnoses before and after ingestion; this is NOT live-device diagnosis); no OPC-UA/Modbus/MQTT driver |
| Stale / missing telemetry | Implemented + Tested | Dashboard shows STALE / DISCONNECTED banners and keeps the last real frame (earlier audit T13); ingested sensors become STALE/UNAVAILABLE; diagnosis abstains (`insufficient_data`) when < 60 % sensors report (earlier audit) |
| Sensor fault vs physical fault | Implemented + Tested | Sensor faults are a separate family changing only the observation layer; diagnosis distinguishes them (219/220 family-correct in the independent sample); a sensor fault is never auto-labelled a leak |
| Uncertain diagnoses not presented as facts | Implemented | Decision policy `ACT-NOW / INVESTIGATE / ABSTAIN`, `operator_confirmation_required: true`, "suspected … not confirmed" wording, uncertainty state and reasons. **Weakness:** H2/H3 in `KNOWN_LIMITATIONS.md` |
| Human in the loop | Implemented + Tested | No automatic physical action exists. Work orders require a person; assignment, start, completion, verification, closure are separate permissions and audited; repair complete ≠ verified; verifier ≠ repairer |
| Operator decisions recorded | Implemented + Tested | work-order events, assignment history, alert acknowledgement/resolution, audit log with request ids |
| Fault history without double counting | Implemented + Tested | one alert per ongoing fault (dedup by scenario+family), diagnosis events kept for traceability; history counts incidents, not observations |
| Delayed telemetry / clock drift | Partly | ingestion rejects future timestamps; no automatic clock correction, no late-data back-fill logic |
| Conflicting observations | **Proposed** | no cross-source reconciliation exists |
| Restart & recovery | Implemented + Tested (SQLite) | ops state persists (`test_state_survives_restart`); live simulator sessions do not |
| Duplicate events | Implemented | duplicate readings rejected (unique key); duplicate alerts deduplicated |
| Data retention & backup | **Proposed** | no automated retention or backup; documented in `DEPLOYMENT_AND_SETUP.md` §F |
| Configuration & secrets | Implemented | env-based, no default credentials, secret never logged |
| Health checks / monitoring | Partly | health endpoint and container health check; no metrics/alerting stack |
| Network security | Partly | loopback binding, CORS allow-list, RBAC, rate limits; **no TLS**, no WAF; the live API is documented as single-trusted-machine |
| Real network model | **Unverified** | a real utility would need its own EPANET model, calibrated demands, real sensor positions and a fresh benchmark; hydraulic accuracy of the real system is unknown |
| Field accuracy | **Unverified** | none measured; every metric is synthetic simulation |
| Regulatory / safety case, SCADA cyber-security (IEC 62443), operator training | **Unverified / out of scope** | not assessed |

Conclusion: AquaScope is a credible **decision-support prototype on simulated data** with a working operations and security layer.
It is not ready to be connected to a live municipal network: that needs a real model and sensor mapping, field validation, TLS and a hardened deployment, calibrated pipe-level confidence, and the open items in `KNOWN_LIMITATIONS.md`.
