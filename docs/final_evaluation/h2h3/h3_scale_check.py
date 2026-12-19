"""H3: is the fitted leak scale saturating at the physics clip (4.0)? Read-only."""
from aquascope.city import sim, diagnosis as D, api as A, physics as P, features as F
for seed, loc, end in ((9005, "P043", 216), (9005, "P043", 240), (9005, "P043", 288), (9017, "P077", 240)):
    sc = sim.run_scenario(sim.ScenarioSpec(event_class="abrupt_leak", seed=seed, severity=1.0, mismatch=0.05, location=loc))
    x, f = F.extract(A._telemetry(sc, end), end); ph = P.diagnose(f, D.bundle()["physics_params"])
    tf = {l["location"]: l for l in ph["location_fits"]["leak"]}
    print(seed, "end", end, "best leak", ph["location_fits"]["leak"][0]["location"], "scale", round(ph["location_fits"]["leak"][0]["scale"], 2), "| TRUE pipe", loc, "scale", round(tf[loc]["scale"], 2), "rss", round(tf[loc]["rss"], 1), "vs best rss", round(ph["location_fits"]["leak"][0]["rss"], 1))
