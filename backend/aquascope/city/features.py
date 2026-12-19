"""Residual analysis and feature extraction for AquaScope City telemetry.

Residual r_s(t) = observed - nominal EPANET model at the sensor. Day 1 is the reference period (assumed event-free); its
residual profile b_s(time of day) absorbs stationary model mismatch. Day-matched residual d_s(t) = r_s(t) - b_s(t mod day).
Events start between 30 h and 44 h, so day 3 (48-72 h) is the post-event monitoring window. Features use only telemetry,
never labels. Missing readings (NaN) are never filled: statistics use the readings that exist, and the missing fraction
of every sensor is itself a feature.
"""
from __future__ import annotations


import numpy as np

from . import config as K, network as N
from .sim import nominal

N_ = K.N_SAMPLES
SPD = K.STEPS_PER_DAY
D1 = slice(0, SPD)             # reference day (assumed event-free)
END_MIN = 9 * SPD // 4         # 216 samples = 54 h: the earliest diagnosis time (>= 10 h after the latest onset, 44 h)


def windows(end: int):
    """Monitoring windows for a diagnosis made at sample `end` (exclusive): D3 = the last 24 h, D2 = the 24 h before it, MON =
    the 48 h. Nothing at or after `end` is read, so a live diagnosis can never use the future."""
    if not END_MIN <= end <= N_:
        raise TelemetryError(f"diagnosis time must be between sample {END_MIN} (54 h) and {N_} (72 h); got {end}")
    return slice(end - SPD, end), slice(end - 2 * SPD, end - SPD), slice(end - 2 * SPD, end)
MIN_VALID = 12            # a day-3 window needs at least 12 of 96 readings to produce a statistic
FROZEN_STEPS = 6


class TelemetryError(ValueError):
    """Telemetry that cannot be diagnosed (wrong time axis, unknown or absent sensor). Missing readings are allowed."""


def _nm(x, f=np.nanmedian, default=0.0):
    x = np.asarray(x, float)
    # The finite-count guard already prevents numpy's "All-NaN slice" warnings; warnings.catch_warnings() is not thread-safe
    # (it swaps the process-wide filter list), so it must not wrap code that runs per request. See docs/final_evaluation/WARNINGS_ANALYSIS.md.
    v = f(x) if np.isfinite(x).sum() >= 1 else default
    return float(v) if np.isfinite(v) else default


def _arr(d: dict, ids, n: int = N_) -> np.ndarray:
    return np.array([np.asarray([np.nan if v is None else v for v in d[i]], dtype=float)[:n] for i in ids])


def sensor_lists() -> tuple[list[str], list[str]]:
    return [s["id"] for s in N.pressure_sensors()], [s["id"] for s in N.flow_sensors()]


def validate(telemetry: dict, end: int = N_) -> None:
    ps, fs = sensor_lists()
    t = np.asarray(telemetry.get("time", []), dtype=float)
    if len(t) < end or not np.array_equal(t[:end], np.arange(end) * K.REPORT_STEP):
        raise TelemetryError(f"time axis must start at 0 s with a {K.REPORT_STEP} s step for at least {end} samples")
    for kind, ids in (("pressure", ps), ("flow", fs)):
        for i in ids:
            if i not in telemetry.get(kind, {}):
                raise TelemetryError(f"missing {kind} sensor '{i}'")
            if len(telemetry[kind][i]) < end:
                raise TelemetryError(f"{kind} sensor '{i}' has {len(telemetry[kind][i])} samples; need {end}")


@np.errstate(all="ignore")
def residuals(telemetry: dict, end: int = N_) -> dict:
    """Sensors x time arrays: observed, nominal, residual, day-matched residual, and the consumption balance."""
    if not SPD + 8 <= end <= N_:
        raise TelemetryError(f"need between {SPD + 8} and {N_} samples; got {end}")
    validate(telemetry, end)
    ps, fs = sensor_lists()
    nom = nominal()
    P = _arr(telemetry["pressure"], ps, end)
    F = _arr(telemetry["flow"], fs, end)
    Pn = np.array([nom["pressure"][s["node"]][:end] for s in N.pressure_sensors()])
    Fn = np.array([nom["flow"][s["link"]][:end] for s in N.flow_sensors()])
    r = P - Pn
    rf = (F - Fn) / np.maximum(np.abs(Fn).mean(1, keepdims=True), 1.0)       # relative flow residual
    reps = -(-end // SPD)
    d = r - np.tile(_fill_day(r[:, D1]), (1, reps))[:, :end]
    df = rf - np.tile(_fill_day(rf[:, D1]), (1, reps))[:, :end]
    # network consumption = pumps + tank connections (flows are + from->to; tank pipes run tank -> network)
    cons_ids = [i for i, s in enumerate(N.flow_sensors()) if s["role"] in ("pump_discharge", "tank_connection")]
    cons = F[cons_ids].sum(0)
    cons_n = Fn[cons_ids].sum(0)
    cons_ok = ~np.isnan(F[cons_ids]).any(0)
    dc_raw = np.where(cons_ok, cons - cons_n, np.nan)
    dc = dc_raw - np.tile(_fill_day(dc_raw[D1][None, :])[0], reps)[:end]
    return {"P": P, "F": F, "Pn": Pn, "Fn": Fn, "r": r, "d": d, "rf": rf, "df": df, "cons": cons, "cons_n": cons_n, "dc": dc}


def _fill_day(x: np.ndarray) -> np.ndarray:
    """Reference-day profile; a missing reference reading is taken as zero residual (no information, not an invented
    measurement: the day-matched residual then equals the raw residual at that time)."""
    return np.nan_to_num(x, nan=0.0)


def _slope_per_day(y: np.ndarray) -> float:
    ok = np.isfinite(y)
    if ok.sum() < MIN_VALID:
        return 0.0
    x = np.arange(len(y))[ok] / SPD
    return float(np.polyfit(x, y[ok], 1)[0])


def feature_names() -> list[str]:
    ps, fs = sensor_lists()
    out = ["ref_residual_level"]
    for s in ps:
        out += [f"shift_{s}", f"iso_{s}", f"noise_ratio_{s}", f"stuck_{s}", f"slope_{s}", f"growth_{s}", f"miss_{s}"]
    for s in fs:
        out += [f"fshift_{s}", f"fnoise_{s}", f"fstuck_{s}", f"fslope_{s}", f"fgrowth_{s}", f"fmiss_{s}"]
    out += ["iso_max_abs", "iso_ratio", "shift_mean", "shift_abs_mean", "shift_sign_consistency", "shift_spread",
            "slope_at_iso_sensor", "noise_ratio_max", "stuck_max", "growth_abs_max", "persistence",
            "cons_shift", "cons_shift_rel", "cons_growth", "cons_pattern_corr", "cons_missing",
            "fshift_abs_max", "fstuck_max", "fnoise_max", "fslope_abs_max", "fgrowth_abs_max", "miss_max", "miss_total",
            "pump_share_shift_PU1", "pump_share_shift_PU2", "pump_on_frac_PU1", "pump_on_frac_PU2",
            "tank_shift_abs_sum", "pressure_level_shift"]
    out += [f"zone_shift_{z}" for z in N.zones()]
    return out


@np.errstate(all="ignore")
def extract(telemetry: dict, end: int = N_) -> tuple[np.ndarray, dict]:
    R = residuals(telemetry, end)
    D3, D2, MON = windows(end)
    ps, fs = sensor_lists()
    P, d, r = R["P"], R["d"], R["r"]
    f: dict[str, float] = {}
    f["ref_residual_level"] = _nm(np.abs(r[:, D1]))
    n_ps, n_fs = len(ps), len(fs)
    m3 = np.array([_nm(d[i, D3]) if np.isfinite(d[i, D3]).sum() >= MIN_VALID else 0.0 for i in range(n_ps)])
    m2 = np.array([_nm(d[i, D3.start - 8:D3.start]) for i in range(n_ps)])
    for i, s in enumerate(ps):
        others = np.delete(m3, i)
        f[f"shift_{s}"] = float(m3[i])
        f[f"iso_{s}"] = float(m3[i] - np.median(others))
        dP1, dP3 = np.diff(P[i, D1]), np.diff(P[i, D3])
        f[f"noise_ratio_{s}"] = float(np.log((_nm(np.abs(np.diff(dP3)), np.nanstd) + 1e-3) / (_nm(np.abs(np.diff(dP1)), np.nanstd) + 1e-3)))
        v = np.diff(P[i, MON])
        f[f"stuck_{s}"] = float(np.mean(np.abs(v[np.isfinite(v)]) < 1e-9)) if np.isfinite(v).any() else 0.0
        f[f"slope_{s}"] = _slope_per_day(d[i, D3])
        f[f"growth_{s}"] = float(m3[i] - m2[i])
        f[f"miss_{s}"] = float(np.isnan(P[i, MON]).mean())
    df = R["df"]
    F = R["F"]
    fm3 = np.array([_nm(df[i, D3]) if np.isfinite(df[i, D3]).sum() >= MIN_VALID else 0.0 for i in range(n_fs)])
    fm2 = np.array([_nm(df[i, D3.start - 8:D3.start]) for i in range(n_fs)])
    for i, s in enumerate(fs):
        f1, f3 = np.diff(F[i, D1]), np.diff(F[i, D3])
        f[f"fshift_{s}"] = float(fm3[i])
        f[f"fnoise_{s}"] = float(np.log((_nm(np.abs(np.diff(f3)), np.nanstd) + 1e-3) / (_nm(np.abs(np.diff(f1)), np.nanstd) + 1e-3)))
        v = np.diff(F[i, MON])
        same = (np.abs(v) < 1e-9) & (F[i, MON][1:] != 0)
        f[f"fstuck_{s}"] = float(np.mean(same[np.isfinite(v)])) if np.isfinite(v).any() else 0.0
        f[f"fslope_{s}"] = _slope_per_day(df[i, D3])
        f[f"fgrowth_{s}"] = float(fm3[i] - fm2[i])
        f[f"fmiss_{s}"] = float(np.isnan(F[i, MON]).mean())
    iso = np.array([f[f"iso_{s}"] for s in ps])
    order = np.argsort(-np.abs(iso))
    f["iso_max_abs"] = float(np.abs(iso[order[0]]))
    f["iso_ratio"] = float(np.abs(iso[order[0]]) / (np.abs(iso[order[1]]) + 0.1))
    f["shift_mean"] = float(m3.mean())
    f["shift_abs_mean"] = float(np.abs(m3).mean())
    f["shift_sign_consistency"] = float(np.abs(np.sign(m3).sum()) / len(m3))
    f["shift_spread"] = float(m3.max() - m3.min())
    k = order[0]
    f["slope_at_iso_sensor"] = float(np.abs(f[f"slope_{ps[k]}"]))
    f["noise_ratio_max"] = max(f[f"noise_ratio_{s}"] for s in ps)
    f["stuck_max"] = max(f[f"stuck_{s}"] for s in ps)
    f["growth_abs_max"] = max(abs(f[f"growth_{s}"]) for s in ps)
    lead = d[k, D3]
    lead_ok = lead[np.isfinite(lead)]
    f["persistence"] = float(np.mean(np.sign(lead_ok) == np.sign(np.median(lead_ok)))) if len(lead_ok) else 0.0
    dc = R["dc"]
    f["cons_missing"] = float(np.isnan(dc[D3]).mean())
    f["cons_shift"] = _nm(dc[D3])
    f["cons_shift_rel"] = float(f["cons_shift"] / np.mean(R["cons_n"]))
    f["cons_growth"] = float(f["cons_shift"] - _nm(dc[D3.start - 8:D3.start]))
    extra, cn = dc[D3], R["cons_n"][D3]
    ok = np.isfinite(extra)
    f["cons_pattern_corr"] = float(np.corrcoef(extra[ok], cn[ok])[0, 1]) if ok.sum() > MIN_VALID and np.std(extra[ok]) > 1e-6 else 0.0
    f["fshift_abs_max"] = float(np.abs(fm3).max())
    f["fstuck_max"] = max(f[f"fstuck_{s}"] for s in fs)
    f["fnoise_max"] = max(f[f"fnoise_{s}"] for s in fs)
    f["fslope_abs_max"] = max(abs(f[f"fslope_{s}"]) for s in fs)
    f["fgrowth_abs_max"] = max(abs(f[f"fgrowth_{s}"]) for s in fs)
    f["miss_max"] = max([f[f"miss_{s}"] for s in ps] + [f[f"fmiss_{s}"] for s in fs])
    f["miss_total"] = float(np.mean([f[f"miss_{s}"] for s in ps] + [f[f"fmiss_{s}"] for s in fs]))
    # pump duty: share of the total pump flow carried by each pump, and the fraction of time each is delivering
    pump_idx = {s["link"]: i for i, s in enumerate(N.flow_sensors()) if s["role"] == "pump_discharge"}
    q = np.nan_to_num(F, nan=0.0)
    for pid in N.pumps():
        i = pump_idx[pid]
        tot = sum(q[j] for j in pump_idx.values()) + 1e-6
        share = q[i] / tot
        f[f"pump_share_shift_{pid}"] = float(np.median(share[D3]) - np.median(share[D1]))
        f[f"pump_on_frac_{pid}"] = float(np.mean(q[i, D3] > 1.0))
    tank_idx = [i for i, s in enumerate(N.flow_sensors()) if s["role"] == "tank_connection"]
    f["tank_shift_abs_sum"] = float(np.abs(fm3[tank_idx]).sum())
    f["pressure_level_shift"] = float(m3.mean())
    for z in N.zones():
        sel = [i for i, s in enumerate(N.pressure_sensors()) if s["zone"] == z]
        f[f"zone_shift_{z}"] = float(m3[sel].mean()) if sel else 0.0
    names = feature_names()
    return np.array([f[n] for n in names], dtype=float), f
