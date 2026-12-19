"""End-to-end latency of 'inject a fault -> diagnosis', split into simulation, API round trip and ML inference.
Usage: python scripts/measure_latency.py CREDENTIALS_JSON [N_SCENARIOS]   (CREDENTIALS_JSON: {"engineer1": "<password>"}; never printed)
Each scenario is created with a fresh seed (full EPANET simulation), then diagnosed 3 times (alert persistence included)."""
import json
import statistics as st
import sys
import time
import urllib.request

API = "http://127.0.0.1:8077"
pw = json.load(open(sys.argv[1])); N = int(sys.argv[2]) if len(sys.argv) > 2 else 12


def call(path, body=None, tok=None):
    r = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET",
                               headers={"content-type": "application/json", **({"authorization": "Bearer " + tok} if tok else {})})
    t = time.perf_counter()
    with urllib.request.urlopen(r, timeout=120) as f:
        out = json.load(f)
    return out, (time.perf_counter() - t) * 1000


tok = call("/api/auth/login", {"username": "engineer1", "password": pw["engineer1"]})[0]["access_token"]
classes = ["abrupt_leak", "incipient_leak", "sensor_bias", "sensor_dropout", "pump_outage", "pump_degraded", "demand_increase", "demand_decrease"]
sim, wall, infer, alert, rows = [], [], [], [], []
for i in range(N):
    ec = classes[i % len(classes)]
    sc, t_sim = call("/api/city/scenarios", {"event_class": ec, "seed": 880000 + i, "severity": 0.6}, tok)
    sim.append(t_sim)
    for k in range(3):
        d, t_api = call(f"/api/city/scenarios/{sc['scenario_id']}/diagnose?end=216", {}, tok)
        wall.append(t_api); infer.append(d["latency_ms"]); rows.append({"class": ec, "run": k, "api_ms": round(t_api, 1), "inference_ms": d["latency_ms"]})
        if d.get("alert") and d["alert"].get("persist_latency_ms") is not None:
            alert.append(d["alert"]["persist_latency_ms"])


def s(v):
    v = sorted(v); return {"n": len(v), "median_ms": round(st.median(v), 1), "p95_ms": round(v[min(len(v) - 1, int(0.95 * len(v)))], 1), "max_ms": round(v[-1], 1)}


e2e = [a + b for a, b in zip([x for x in sim for _ in range(3)], wall)]
res = {"scenarios": N, "diagnoses": len(wall), "simulation_create_scenario": s(sim), "diagnose_api_round_trip": s(wall), "ml_inference_reported_by_core": s(infer),
       "api_overhead_ms_median": round(st.median([w - i for w, i in zip(wall, infer)]), 1), "alert_persistence": s(alert) if alert else None,
       "end_to_end_inject_to_diagnosis": s(e2e), "budget_s": 10, "within_budget": max(e2e) < 10_000,
       "note": "Loopback, single user, CPU only, Core already warmed up (the first diagnosis after a cold process start was ~2.4 s when measured in-process; not part of these figures)."}
json.dump({**res, "rows": rows}, open("docs/final_evaluation/perf.json", "w"), indent=1)
print(json.dumps(res, indent=1))
