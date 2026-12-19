"""H3: physics log-scores and indicators for the failing cases (read-only)."""
from aquascope.city import sim, diagnosis as D, api as A, physics as P, features as F
for seed, loc, end in ((720010, None, 216), (9005, "P043", 240)):
    sc = sim.run_scenario(sim.ScenarioSpec(event_class="abrupt_leak", seed=seed, severity=1.0, mismatch=0.05, location=loc))
    tel = A._telemetry(sc, end); x, f = F.extract(tel, end); d = D.diagnose_telemetry(tel, end=end)
    ph = P.diagnose(f, D.bundle()["physics_params"])
    print(seed, sc["ground_truth"]["location"], "end", end, "->", d["family"], d["recommendation"]["action"], d["confidence"]["percent"])
    print("  log_scores", {k: v for k, v in ph["log_scores"].items() if k in ("abrupt_leak", "incipient_leak", "demand_increase", "demand_local", "normal")})
    print("  best fits  leak", ph["location_fits"]["leak"][0]["location"], round(ph["location_fits"]["leak"][0]["rss"], 1), "| demand_increase", ph["location_fits"]["demand_increase"][0]["location"], round(ph["location_fits"]["demand_increase"][0]["rss"], 1), "| null", round(ph["indicators"]["null_misfit"], 1))
    print("  growth_ratio", round(ph["indicators"]["growth_ratio"], 2), "pattern_corr", round(ph["indicators"]["pattern_corr"], 2), "cons_shift_rel", round(f["cons_shift_rel"], 4), "| experts", {m["id"]: (m["family"], m["family_confidence"]) for m in d["models"]})
