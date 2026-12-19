"""H3 root-cause study (READ-ONLY on the app): large leaks diagnosed as demand change. Fresh seeds, several severities and diagnosis times.
Run from backend/:  PYTHONPATH=. .venv\\Scripts\\python ..\\docs\\final_evaluation\\h2h3\\h3_leak_as_demand.py"""
import json
from collections import Counter
from pathlib import Path
import numpy as np
from aquascope.city import sim, diagnosis as D, api as A, features as F, config as K, network as N

OUT = Path(__file__).resolve().parent
rows = []
for ev in ("abrupt_leak", "incipient_leak"):
    for sev in (0.4, 0.7, 1.0):
        for k in range(10):
            seed = 720000 + 131 * k + int(sev * 10)
            sc = sim.run_scenario(sim.ScenarioSpec(event_class=ev, seed=seed, severity=sev, mismatch=0.05))
            truth = sc["ground_truth"]["location"]; lf = float(np.max(sc["hidden_state"]["leak_flow_L_s"]))
            for end in (216, 240, 264, 288):
                tel = A._telemetry(sc, end); d = D.diagnose_telemetry(tel, end=end)
                x, feats = F.extract(tel, end)
                loc = d["location"]; top = loc["candidates"][0]["id"] if loc and loc["kind"] == "pipe" else (loc["candidates"][0]["id"] if loc else None)
                hop = N.hop_distance_pipes(top, truth) if loc and loc["kind"] == "pipe" else None
                rows.append({"event": ev, "sev": sev, "seed": seed, "end": end, "truth": truth, "leak_L_s": round(lf, 1), "family": d["family"], "subtype": d["subtype"],
                             "action": d["recommendation"]["action"], "conf": d["confidence"]["percent"], "state": d["uncertainty"]["state"], "top": top, "hop": hop,
                             "experts": {m["id"]: m["family"] for m in d["models"]}, "cons_growth": round(feats["cons_growth"], 3), "cons_shift_rel": round(feats["cons_shift_rel"], 4),
                             "cons_pattern_corr": round(feats["cons_pattern_corr"], 3)})
(OUT / "h3_rows.json").write_text(json.dumps(rows, indent=1))
leaks = rows
wrong = [r for r in leaks if r["family"] != "leak"]; wr_act = [r for r in wrong if r["action"] == "ACT-NOW"]
print("diagnoses", len(leaks), "wrong family", len(wrong), Counter(r["family"] for r in wrong), "wrong-family ACT-NOW", len(wr_act))
for sev in (0.4, 0.7, 1.0):
    for end in (216, 240, 264, 288):
        g = [r for r in leaks if r["sev"] == sev and r["end"] == end]
        print(f"sev {sev} end {end}: n={len(g)} leak-family={sum(r['family']=='leak' for r in g)} demand={sum(r['family']=='demand' for r in g)} other={sum(r['family'] not in ('leak','demand') for r in g)} ACT-NOW wrong-family={sum(r['action']=='ACT-NOW' and r['family']!='leak' for r in g)}")
print("wrong-family ACT-NOW rows:")
for r in wr_act: print(" ", r["event"], r["sev"], r["seed"], "end", r["end"], r["truth"], "->", r["family"], r["top"], "conf", r["conf"], "experts", r["experts"], "leak_L/s", r["leak_L_s"])
print("expert disagreement at wrong-family rows:", Counter(tuple(sorted(r["experts"].items())) for r in wrong).most_common(4))
print("wrong-family median cons_growth", np.median([r["cons_growth"] for r in wrong]) if wrong else None, "| right", np.median([r["cons_growth"] for r in leaks if r["family"]=="leak"]))
