"""H2 root-cause study (READ-ONLY on the app): why does a sensor diagnosis sometimes name the wrong sensor, and would a margin gate help?
Run from backend/:  .venv\\Scripts\\python ..\\docs\\final_evaluation\\h2h3\\h2_sensor_id.py"""
import json, sys
from pathlib import Path
import numpy as np
from aquascope.city import sim, diagnosis as D, api as A, features as F

OUT = Path(__file__).resolve().parent
ps, fs = F.sensor_lists()
rows = []
for ev in ("sensor_bias", "sensor_drift", "sensor_stuck", "sensor_dropout"):
    for sev in (0.4, 0.8):
        for k in range(12):
            seed = 710000 + 97 * k + int(sev * 10)
            sc = sim.run_scenario(sim.ScenarioSpec(event_class=ev, seed=seed, severity=sev, mismatch=0.05))
            truth = sc["ground_truth"]["location"]
            tel = A._telemetry(sc, 216)
            d = D.diagnose_telemetry(tel, end=216)
            x, feats = F.extract(tel, 216)
            loc = d["location"]; cands = loc["candidates"] if loc and loc["kind"] == "sensor" else []
            top = cands[0]["id"] if cands else None
            gap = round(cands[0]["score"] - cands[1]["score"], 2) if len(cands) > 1 else None
            # alternative evidence used by NO ranking today: per-sensor missing / frozen fraction
            miss = {s: feats.get(f"miss_{s}", feats.get(f"fmiss_{s}", 0.0)) for s in ps + fs}
            stuck = {s: feats.get(f"stuck_{s}", feats.get(f"fstuck_{s}", 0.0)) for s in ps + fs}
            alt = max(miss, key=miss.get) if ev == "sensor_dropout" else max(stuck, key=stuck.get) if ev == "sensor_stuck" else None
            rows.append({"event": ev, "sev": sev, "seed": seed, "truth": truth, "family": d["family"], "subtype": d["subtype"], "action": d["recommendation"]["action"],
                         "top": top, "top_ok": top == truth, "gap": gap, "alt_feature_top": alt, "alt_ok": (alt == truth) if alt else None,
                         "truth_in_top3": truth in [c["id"] for c in cands[:3]]})
(OUT / "h2_rows.json").write_text(json.dumps(rows, indent=1))
act = [r for r in rows if r["family"] == "sensor" and r["action"] == "ACT-NOW"]
print("scenarios", len(rows), "family sensor", sum(r["family"] == "sensor" for r in rows), "ACT-NOW", len(act), "ACT-NOW wrong id", sum(not r["top_ok"] for r in act))
for ev in ("sensor_bias", "sensor_drift", "sensor_stuck", "sensor_dropout"):
    g = [r for r in rows if r["event"] == ev]; a = [r for r in g if r["family"] == "sensor" and r["action"] == "ACT-NOW"]
    alt = [r for r in g if r["alt_ok"] is not None]
    print(f"{ev:15s} n={len(g)} exact={sum(r['top_ok'] for r in g)} top3={sum(r['truth_in_top3'] for r in g)} ACT-NOW={len(a)} ACT-NOW wrong={sum(not r['top_ok'] for r in a)}"
          + (f" | missing/frozen-feature argmax exact={sum(r['alt_ok'] for r in alt)}/{len(alt)}" if alt else ""))
w = [r["gap"] for r in act if not r["top_ok"] and r["gap"] is not None]; ok = [r["gap"] for r in act if r["top_ok"] and r["gap"] is not None]
print("loglik gap top1-top2 among ACT-NOW: wrong median", np.median(w) if w else None, "n", len(w), "| right median", np.median(ok) if ok else None, "n", len(ok))
for thr in (1, 2, 5, 10):
    kept = [r for r in act if r["gap"] is not None and r["gap"] >= thr]
    print(f"  gap>={thr}: keeps {len(kept)}/{len(act)} ACT-NOW, wrong among kept {sum(not r['top_ok'] for r in kept)}")
