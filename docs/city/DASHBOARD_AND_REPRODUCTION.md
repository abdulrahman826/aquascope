# AquaScope City — dashboard guide and reproduction commands

## Dashboard (now the main app: `/`, `/network`, `/telemetry`, `/scenario`, `/diagnosis`, `/benchmark`; `/city*` redirects) — Implemented, browser-tested
* **Top bar:** model id, connection state (`Live | Stale data | Disconnected | Connecting | Record complete`), *last successful update* time,
  simulated time, refresh interval, role badge, Scenario and Benchmark buttons.
* **Map (centre):** SVG network drawn from `/api/city/network`; sensor markers from `/api/city/sensors` (visible even before a scenario starts,
  grey). Pressure sensor = circle, flow sensor = diamond, tank = square, reservoir = triangle, pump = thick link. Colour: cyan OK, amber deviating from the
  model expectation, red no data. Zoom/pan/reset, hover tooltips, click to select; no permanent labels; legend bottom-left.
* **Right column:** four compact tiles (min pressure, supply, sensors reporting, alerts), the sensor inspector (current value + unit + status +
  last-updated + 24 h trend with the model expectation dashed; gaps where data is missing), the diagnosis panel (family, confidence %, action,
  uncertainty state, alternatives, expandable evidence with sources, per-model answers).
* **Scenario controls** (facilitator drawer, separate from the operator view): family → subtype → location → severity → mismatch → seed.
  Replacing a running scenario asks for confirmation (`confirm_replace`). The hidden fault is never shown to the operator view.
* **Refresh behaviour:** one `setInterval` of 10 s per session, no overlapping requests, only samples newer than the cursor are downloaded
  (the network is downloaded once), the interval is cleared on unmount/session change (browser-tested: frame requests at 1.1 s, 11.1 s, 21.1 s; none
  while on the Benchmark page). On failure the last real frame stays on screen with a red banner; after 25 s without a success the state is `Stale`.
  Nothing is interpolated or invented.
* **Clocks:** hydraulic step 900 s · telemetry sample 900 s simulated · dashboard refresh 10 s wall clock (= 1 simulated hour per refresh by default).
* **Benchmark page** (`/benchmark`): headline criteria, scenario counts, model comparison, localisation table (numerator/denominator),
  confusion matrix, per-class P/R/F1, latency, missing-sensor robustness; labelled *synthetic benchmark* — never field validation.
* Responsive: verified at 1440×900, 1280×720, 820×1100 (tablet) and 390×800 (small) with no horizontal overflow.

## Reproduction (Windows, from `C:\Users\rehan\aquascope\backend`, `PYTHONPATH=.`)
```
.venv\Scripts\python -m aquascope.city.build_network          # regenerate AquaCity.inp (already committed to the working tree)
.venv\Scripts\python -m aquascope.city.network                # AquaCity.summary.json
.venv\Scripts\python -m aquascope.city.placement              # AquaCity.sensors.json
.venv\Scripts\python -m aquascope.city.dataset                # 3,420 scenarios -> data/city/dataset.csv + telemetry.npz (~1 h)
.venv\Scripts\python -m aquascope.city.models --tune          # physics tuning + RF + stacker (val only)
.venv\Scripts\python -u -m aquascope.city.nn_train gnn_gru gnn_only gru_only    # ~17 min per variant on CPU
.venv\Scripts\python -m aquascope.city.detect                 # online detector threshold (val only)
.venv\Scripts\python -m aquascope.city.evaluate --split val   # development numbers + fits fusion
.venv\Scripts\python -m aquascope.city.evaluate --split test  # the single held-out evaluation
.venv\Scripts\python -m pytest tests -q                       # all backend tests
.venv\Scripts\python -m uvicorn aquascope.api:app --host 127.0.0.1 --port 8077
```
Frontend (`C:\Users\rehan\aquascope\frontend`): `npm run build && npx next start -H 127.0.0.1 -p 3000`, open `http://127.0.0.1:3000` (sign in first; see docs/final_evaluation/DEPLOYMENT_AND_SETUP.md).
Both servers must stay on loopback; nothing here is deployed or exposed.
