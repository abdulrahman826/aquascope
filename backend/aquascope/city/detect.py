"""Online anomaly detector for AquaScope City: the 'is something wrong right now?' alert shown on the live dashboard.

Causal by construction: the day-matched residual at sample t uses only samples <= t. At every sample the statistic is the
largest standardised deviation, over all sensors, of the median of the last 8 residuals (median of 8 noisy readings has
standard deviation 1.2533*sigma/sqrt(8), with sigma the configured sensor noise). An alert is raised when the statistic
exceeds THETA, which is selected on the validation normal scenarios so that the false-alarm rate is at most
TARGET_FALSE_ALARMS_PER_DAY. Nothing here reads labels at run time.
"""
from __future__ import annotations

import json

import numpy as np

from . import config as K, network as N
from .features import residuals

WINDOW = 8
SIGMA_P, SIGMA_F = K.DEFAULT_PRESSURE_NOISE_M, K.DEFAULT_FLOW_NOISE_REL
S_P = 1.2533 * SIGMA_P / np.sqrt(WINDOW)
S_F = 1.2533 * SIGMA_F / np.sqrt(WINDOW)
TARGET_FALSE_ALARMS_PER_DAY = 0.25
PATH = K.CITY_ARTIFACTS / "detector.json"


def statistic_series(telemetry: dict, end: int = K.N_SAMPLES) -> np.ndarray:
    """A(t) for t = 2 days.. end: max over sensors of |median of the last 8 day-matched residuals| in noise units."""
    R = residuals(telemetry, end)
    d, df = R["d"], R["df"]
    out = np.full(end, np.nan)
    for t in range(K.STEPS_PER_DAY + WINDOW, end + 1):
        sl = slice(t - WINDOW, t)
        mp = np.nanmedian(d[:, sl], axis=1) if np.isfinite(d[:, sl]).any() else np.zeros(1)
        mf = np.nanmedian(df[:, sl], axis=1) if np.isfinite(df[:, sl]).any() else np.zeros(1)
        a = max(np.nanmax(np.abs(mp) / S_P) if np.isfinite(mp).any() else 0.0, np.nanmax(np.abs(mf) / S_F) if np.isfinite(mf).any() else 0.0)
        out[t - 1] = a
    return out


def theta() -> float:
    return float(json.loads(PATH.read_text())["theta"]) if PATH.exists() else 25.0


def alert(telemetry: dict, end: int) -> dict:
    """Current alert state at sample `end` (exclusive)."""
    a = statistic_series(telemetry, end)
    cur = float(a[end - 1]) if np.isfinite(a[end - 1]) else 0.0
    th = theta()
    first = next((i for i in range(len(a)) if np.isfinite(a[i]) and a[i] > th), None)
    return {"active": cur > th, "statistic": round(cur, 1), "threshold": th, "first_alert_sample": first,
            "first_alert_time_s": None if first is None else first * K.REPORT_STEP}


def fit(df_val=None) -> dict:
    """Select THETA on validation normal scenarios; report false alarms per day and detection on validation faults."""
    from .dataset import load, load_telemetry, telemetry_dict
    df = load()
    P, F = load_telemetry()
    va = np.flatnonzero((df.split == "val").to_numpy())
    series = {int(i): statistic_series(telemetry_dict(P[i], F[i])) for i in va}
    normal = [i for i in va if df.label.iloc[i] == "normal"]
    days = (K.N_SAMPLES - K.STEPS_PER_DAY) / K.STEPS_PER_DAY
    chosen = None
    for th in np.round(np.arange(5, 80, 0.5), 1):
        fa = sum(_edges(series[i], th) for i in normal) / (len(normal) * days)
        if fa <= TARGET_FALSE_ALARMS_PER_DAY:
            chosen = float(th); rate = float(fa); break
    delays, hits = [], 0
    faults = [i for i in va if df.label.iloc[i] != "normal"]
    for i in faults:
        a = series[i]; onset = int(df.start_time.iloc[i] / K.REPORT_STEP)
        k = next((j for j in range(onset, K.N_SAMPLES) if np.isfinite(a[j]) and a[j] > chosen), None)
        if k is not None:
            hits += 1; delays.append((k - onset) * K.REPORT_STEP / 3600)
    out = {"theta": chosen, "window_samples": WINDOW, "target_false_alarms_per_day": TARGET_FALSE_ALARMS_PER_DAY,
           "validation_false_alarms_per_day": rate, "validation_normal_scenarios": len(normal),
           "validation_fault_scenarios": len(faults), "validation_detected": hits,
           "validation_detection_rate": hits / len(faults), "validation_median_delay_h": float(np.median(delays)),
           "validation_p90_delay_h": float(np.percentile(delays, 90))}
    PATH.write_text(json.dumps(out, indent=1))
    return out


def _edges(a: np.ndarray, th: float) -> int:
    on = np.nan_to_num(a, nan=0.0) > th
    return int((on[1:] & ~on[:-1]).sum() + (1 if on[0] else 0))


if __name__ == "__main__":
    print(json.dumps(fit(), indent=1))
