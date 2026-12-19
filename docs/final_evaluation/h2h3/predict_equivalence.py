"""n_jobs=-1 vs n_jobs=1 give identical RF probabilities; time both. Run from backend/ with PYTHONPATH=."""
import time, numpy as np
from aquascope.city import models as M, sim, api as A, features as F
b = M.bundle(); sc = sim.run_scenario(sim.ScenarioSpec(event_class="abrupt_leak", seed=31337, severity=0.6, mismatch=0.05))
x, f = F.extract(A._telemetry(sc, 216), 216)
import pandas as pd
df = pd.DataFrame([f])[b["feature_names"]]
res = {}
for nj in (-1, 1):
    b["rf"].set_params(n_jobs=nj); t = []
    for _ in range(30):
        s = time.perf_counter(); p = b["rf"].predict_proba(df); t.append(1000 * (time.perf_counter() - s))
    res[nj] = (p, float(np.median(t)))
print("identical:", np.array_equal(res[-1][0], res[1][0]), "| median ms n_jobs=-1:", round(res[-1][1], 1), " n_jobs=1:", round(res[1][1], 1))
