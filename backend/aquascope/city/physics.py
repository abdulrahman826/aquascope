"""Approach A on AquaScope City: physics / residual-signature diagnosis (mirrors aquascope.physics for Net1).

Each hydraulic hypothesis (leak on pipe p, pump outage / degradation, demand shift in a zone, local abnormal demand at a
junction) is simulated on the nominal EPANET model. Its signature is the same day-3 shift vector the observed data
produces (16 pressure shifts, 8 relative flow shifts). The observed signature is fitted against every hypothesis with a
non-negative scale; sensor faults are fitted as a single-sensor deviation. Fit residuals become Gaussian log-likelihood
scores with a complexity penalty; sensor-health indicators (roughness, frozen, missing) split the families into subtypes.
Thresholds live in PhysicsParams and are selected on the validation split only.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np

from . import config as K, network as N
from .features import extract, sensor_lists
from .sim import hypothesis_run, severity_params

REF_START = 36 * 3600
REF_SEVERITY = 0.5
LIB_JSON = K.CITY_ARTIFACTS / "physics_library.json"


@dataclass
class PhysicsParams:
    sigma_p0: float = 0.25     # m, pressure-shift uncertainty floor
    sigma_p_ref: float = 0.5   # multiplier on the reference residual level (model-mismatch proxy)
    sigma_f: float = 0.025     # relative flow-shift uncertainty
    penalty: float = 3.0       # log-score cost of a non-null hypothesis
    growth_ratio0: float = 0.12
    noise_ratio0: float = 0.6
    stuck0: float = 0.3
    drift_slope0: float = 1.2
    missing0: float = 0.08
    pattern_corr0: float = 0.3
    on_frac0: float = 0.1
    evidence_gain: float = 6.0


def sig_keys() -> list[str]:
    ps, fs = sensor_lists()
    return [f"shift_{s}" for s in ps] + [f"fshift_{s}" for s in fs]


def hypotheses() -> list[tuple[str, str]]:
    return ([("leak", p) for p in N.leak_pipes()] + [("pump_outage", p) for p in N.pumps()]
            + [("pump_degraded", p) for p in N.pumps()] + [("demand_increase", z) for z in N.zones()]
            + [("demand_decrease", z) for z in N.zones()] + [("demand_local", j) for j in N.junctions()])


def _sim_class(kind: str) -> str:
    return "abrupt_leak" if kind == "leak" else kind


def _telemetry_from_run(run: dict) -> dict:
    return {"time": run["time"],
            "pressure": {s["id"]: run["pressure"][s["node"]] for s in N.pressure_sensors()},
            "flow": {s["id"]: run["flow"][s["link"]] for s in N.flow_sensors()}}


@lru_cache(maxsize=1)
def signature_library() -> dict[tuple[str, str], np.ndarray]:
    """Noise-free signatures of every hypothesis at the reference severity (cached on disk per hydraulic model)."""
    if LIB_JSON.exists():
        raw = json.loads(LIB_JSON.read_text())
        if raw["keys"] == sig_keys():
            return {(k, l): np.array(v) for k, l, v in raw["items"]}
    lib, keys = {}, sig_keys()
    for kind, loc in hypotheses():
        cls = _sim_class(kind)
        run = hypothesis_run(cls, loc, REF_START, severity_params(cls, REF_SEVERITY))
        _, f = extract(_telemetry_from_run(run))
        lib[(kind, loc)] = np.array([f[k] for k in keys])
    LIB_JSON.write_text(json.dumps({"keys": keys, "items": [[k, l, v.tolist()] for (k, l), v in lib.items()]}))
    return lib


@lru_cache(maxsize=1)
def signature_matrix():
    lib = signature_library()
    keys = list(lib)
    return [k for k, _ in keys], [l for _, l in keys], np.array([lib[k] for k in keys])


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def diagnose(feats: dict, params: PhysicsParams = PhysicsParams()) -> dict:
    p = params
    ps, fs = sensor_lists()
    keys = sig_keys()
    y = np.array([feats[k] for k in keys])
    sp = p.sigma_p0 + p.sigma_p_ref * feats["ref_residual_level"]
    w = np.array([1 / sp] * len(ps) + [1 / p.sigma_f] * len(fs))
    yw = y * w
    null_rss = float(yw @ yw)
    kinds, locs, G = signature_matrix()
    Gw = G * w
    a = np.clip((Gw @ yw) / ((Gw * Gw).sum(1) + 1e-12), 0.0, 4.0)
    rss = ((yw[None, :] - a[:, None] * Gw) ** 2).sum(1)
    ll = -0.5 * rss - p.penalty
    fits: dict[str, list] = {k: [] for k in ("leak", "pump_outage", "pump_degraded", "demand_increase", "demand_decrease",
                                            "demand_local")}
    for i in np.argsort(-ll):
        fits[kinds[i]].append({"location": locs[i], "scale": float(a[i]), "rss": float(rss[i]), "loglik": float(ll[i])})
    sens = []
    for i, s in enumerate(ps + fs):
        rss = null_rss - yw[i] ** 2
        sens.append({"location": s, "scale": float(y[i]), "rss": rss, "loglik": -0.5 * rss - p.penalty})
    sens.sort(key=lambda d: -d["loglik"])

    g = p.evidence_gain
    growth = abs(feats["cons_growth"]) / (abs(feats["cons_shift"]) + 0.5)
    ratio = growth
    corr = feats["cons_pattern_corr"]
    lead = sens[0]["location"]
    kind_p = lead.startswith("PS")
    slope = abs(feats[f"slope_{lead}"] if kind_p else feats[f"fslope_{lead}"] * 10.0)
    noise = max(feats["noise_ratio_max"], feats["fnoise_max"])
    stuck = max(feats["stuck_max"], feats["fstuck_max"])
    miss = feats["miss_max"]
    lg = lambda x: float(np.log(_sigmoid(x) + 1e-9))
    L0 = -0.5 * null_rss
    leak_L, sens_L = fits["leak"][0]["loglik"], sens[0]["loglik"]
    healthy = lg(g * (p.stuck0 - stuck)) + lg(g * (p.missing0 - miss)) + lg(g * (p.noise_ratio0 - noise))
    best_pump = max(fits["pump_outage"][0]["loglik"], fits["pump_degraded"][0]["loglik"])
    on = min(feats["pump_on_frac_PU1"], feats["pump_on_frac_PU2"])
    scores = {
        "normal": L0 + healthy,
        "abrupt_leak": leak_L + lg(g * (p.growth_ratio0 - ratio)) + lg(g * (p.pattern_corr0 - corr)),
        "incipient_leak": leak_L + lg(g * (ratio - p.growth_ratio0)) + lg(g * (p.pattern_corr0 - corr)),
        "demand_increase": fits["demand_increase"][0]["loglik"],
        "demand_decrease": fits["demand_decrease"][0]["loglik"],
        "demand_local": fits["demand_local"][0]["loglik"],
        "pump_outage": fits["pump_outage"][0]["loglik"] + lg(g * (p.on_frac0 - on)),
        "pump_degraded": fits["pump_degraded"][0]["loglik"] + lg(g * (on - p.on_frac0)),
        "sensor_bias": sens_L + lg(g * (p.drift_slope0 - slope) / p.drift_slope0) + healthy,
        "sensor_drift": sens_L + lg(g * (slope - p.drift_slope0) / p.drift_slope0) + healthy,
        "sensor_stuck": max(L0, sens_L) + lg(g * (stuck - p.stuck0)),
        "sensor_dropout": max(L0, sens_L) + lg(g * (miss - p.missing0)),
    }
    s = np.array([scores[c] for c in K.CLASSES])
    prob = np.exp(s - s.max()); prob /= prob.sum()
    return {
        "scores": dict(zip(K.CLASSES, prob.round(6).tolist())),
        "log_scores": {k: round(float(v), 3) for k, v in scores.items()},
        "localization": {k: v[:5] for k, v in fits.items()} | {"sensor": sens[:5]},
        "location_fits": fits | {"sensor": sens},
        "indicators": {"growth_ratio": float(ratio), "pattern_corr": float(corr), "lead_sensor": lead,
                       "lead_sensor_slope": float(slope), "noise_ratio_max": float(noise), "stuck_max": float(stuck),
                       "missing_max": float(miss), "pressure_sigma_m": float(sp), "null_misfit": float(null_rss)},
        "params": asdict(p),
    }


def predict_matrix(df, params: PhysicsParams = PhysicsParams()) -> np.ndarray:
    rows = df.to_dict("records")
    return np.array([[diagnose(r, params)["scores"][c] for c in K.CLASSES] for r in rows])


def ranked_locations(diag: dict, cls: str) -> list[str]:
    """All candidate locations of the predicted class, best first (untruncated for leaks)."""
    if cls in K.LEAK_CLASSES:
        return [d["location"] for d in diag["location_fits"]["leak"]]
    if cls in K.SENSOR_CLASSES:
        return [d["location"] for d in diag["localization"]["sensor"]]
    return [d["location"] for d in diag["location_fits"].get(cls, [])]
