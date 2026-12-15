> **SUPERSEDED (2026-12-15)** by [`docs/integration/AQUASCOPE_CONTRACT_2.0.md`](integration/AQUASCOPE_CONTRACT_2.0.md), the single authoritative integration specification, implemented in Main (`backend/aquascope/contract/`, `backend/aquascope/live/`) and AquaScope 3D. Kept unchanged below for the record; do not implement against it.

# Live Simulation API — Implementation Plan

**Status:** PENDING — awaiting P3 contract approval
**Date:** 2026-12-14

## Purpose

AquaScope 3D requests a supported fault simulation from Main.
Main validates, runs, and returns an operator-safe package.

## Proposed Endpoint

```
POST /api/live/simulate
```

**Request body:**
```json
{
  "event_class": "abrupt_leak | incipient_leak | sensor_bias | ...",
  "location": "pipe_id | node_id",
  "severity": 0.0–1.0,
  "seed": 2251–4000
}
```

Seed range 2251–4000: outside benchmark set (1–2250), reserved for live demo runs.

**Validation:**
- `event_class` must be in `C.CLASSES` (excluding "normal")
- `location` must be valid for `event_class` (C.LEAK_PIPES, C.VALVE_PIPES, etc.)
- `seed` must be > 2250 (prevents benchmark contamination)
- `mismatch` fixed to 0.0 for live runs (no uncertainty injection)

**Response:**
- Operator-safe package (same schema as export_package schema 1.1.0)
- Does NOT include reveal/ section in response body
- Returns `package_id` and `scenario_id` for retrieval

**Privileged truth:** stored server-side only, accessible via authenticated reveal endpoint after decision gate.

## Security Constraints

- Disabled by default (`AQUASCOPE_LIVE_API_ENABLED=false`)
- Only accepts requests from localhost (127.0.0.1)
- Rate-limited: max 1 concurrent live run
- Live runs written to `data/live/` NOT `data/scenarios/` — benchmark directory isolation
- Each live run appended to `data/live/audit.jsonl` for contamination tracking

## Implementation Steps (after P3 approval)

1. Add `AQUASCOPE_LIVE_API_ENABLED` env gate to `api.py`
2. Add `POST /api/live/simulate` route with validation
3. Add `POST /api/live/reveal/{scenario_id}` route (decision-gate check)
4. Write to `data/live/` with audit log
5. Write tests: disabled by default, seed range enforcement, benchmark isolation
