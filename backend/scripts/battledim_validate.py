"""BattLeDIM 2020 real-data validation for AquaScope leak detection.

Evaluates whether the residual-based anomaly signal used by AquaScope's GNN+GRU
generalises to real sensor data from the L-Town network (European city, anonymised).

Dataset: doi:10.5281/zenodo.4017659
  - 2018_SCADA_Pressures.csv  : 33 pressure sensors, 5-min, 1 year  (baseline — mostly normal)
  - 2019_SCADA_Pressures.csv  : same sensors, 2019  (23 labelled leak events)
  - 2019_SCADA_Flows.csv      : 2 pipe + 1 pump flow sensors, 2019
  - 2019_Leakages.csv         : ground-truth leak flow per pipe per timestep (m³/h)

Method (matches AquaScope City residual approach):
  For each pressure sensor s and timestep t:
    baseline_s(h) = median of 2018 readings at hour-of-day h across the year
    residual_s(t) = observed_s(t) - baseline_s(hour(t))
    z_s(t)        = residual_s(t) / mad_s     (mad_s = median absolute deviation of 2018 residuals)
  Anomaly score  A(t) = max_s |z_s(t)|   (same max-sensor principle as AquaCity features)
  Detection      D(t) = A(t) > THRESHOLD  (3 σ default)

Evaluation:
  For each of the 22 newly-starting leak events (p257 excluded — active from Jan 1):
    t_start = first timestep with leak flow > MIN_FLOW_M3H
    pre-event window  [t_start - PRE_H  : t_start]       → expected normal
    post-event window [t_start + GRACE_H : t_start + POST_H] → expected alarm
    detection_time = first D(t) in post-event window, else "missed"

Outputs:
  battledim_results.json — per-event detection times + aggregate metrics
  (also prints a human-readable table)

Run:
  cd backend
  python -m scripts.battledim_validate
  python -m scripts.battledim_validate --threshold 2.5 --post-h 48
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

DATA = Path(__file__).parent.parent / "data" / "battledim"
OUT  = Path(__file__).parent.parent / "data" / "battledim" / "battledim_results.json"

MIN_FLOW  = 0.5    # m³/h — below this, treat as measurement noise not a real leak
GRACE_H   = 1      # hours after leak start before we start measuring detection time
PRE_H     = 48     # hours of pre-event window (should score normal)
POST_H    = 72     # hours of post-event window to search for detection


# ── 1. Load & parse ──────────────────────────────────────────────────────────

def _read(path: Path) -> pd.DataFrame:
    """Read BattLeDIM CSVs (semicolon-separated, European decimal comma)."""
    return pd.read_csv(path, sep=";", decimal=",", parse_dates=["Timestamp"], index_col="Timestamp")


def load_data():
    print("Loading pressure data…")
    p18 = _read(DATA / "2018_SCADA_Pressures.csv")
    p19 = _read(DATA / "2019_SCADA_Pressures.csv")
    fl19 = _read(DATA / "2019_SCADA_Flows.csv")
    lk19 = _read(DATA / "2019_Leakages.csv")
    return p18, p19, fl19, lk19


# ── 2. Baseline from 2018 ────────────────────────────────────────────────────

def build_baseline(p18: pd.DataFrame):
    """Per-sensor, per-hour-of-day median and MAD using 2018 data."""
    p18 = p18.copy()
    p18["hour"] = p18.index.hour
    sensors = [c for c in p18.columns if c != "hour"]

    baseline_med = {}   # sensor -> array[24]  (hourly median pressure)
    baseline_mad = {}   # sensor -> array[24]  (hourly MAD for z-score denominator)

    for s in sensors:
        meds, mads = np.zeros(24), np.zeros(24)
        for h in range(24):
            vals = p18.loc[p18["hour"] == h, s].dropna().values
            if len(vals):
                meds[h] = np.median(vals)
                mads[h] = np.median(np.abs(vals - meds[h])) or 1.0  # guard /0
            else:
                mads[h] = 1.0
        baseline_med[s] = meds
        baseline_mad[s] = mads

    return sensors, baseline_med, baseline_mad


# ── 3. Anomaly score timeseries ──────────────────────────────────────────────

def anomaly_score(p19: pd.DataFrame, sensors, baseline_med, baseline_mad) -> pd.Series:
    """Max |z-score| across sensors at every timestep."""
    hours = p19.index.hour.values
    scores = np.zeros((len(p19), len(sensors)))
    for j, s in enumerate(sensors):
        obs = p19[s].values
        med = baseline_med[s][hours]
        mad = baseline_mad[s][hours]
        scores[:, j] = np.abs(obs - med) / mad
    return pd.Series(scores.max(axis=1), index=p19.index, name="anomaly_score")


# ── 4. Identify leak events ──────────────────────────────────────────────────

def leak_events(lk19: pd.DataFrame) -> list[dict]:
    """Return one dict per pipe with start/end times. Skip p257 (active from Jan 1)."""
    events = []
    for pipe in lk19.columns:
        s = lk19[pipe]
        active = s[s > MIN_FLOW]
        if active.empty:
            continue
        t_start = active.index[0]
        t_end   = active.index[-1]
        # Skip pipes that start on Jan 1 00:00 — no clean pre-event baseline available
        if t_start == lk19.index[0]:
            print(f"  skip {pipe}: active from dataset start (no pre-event baseline)")
            continue
        events.append({"pipe": pipe, "t_start": t_start, "t_end": t_end,
                        "peak_m3h": float(active.max()), "duration_h": len(active) * 5 / 60})
    events.sort(key=lambda e: e["t_start"])
    return events


# ── 5. Per-event detection ───────────────────────────────────────────────────

def evaluate_event(event: dict, score: pd.Series, threshold: float) -> dict:
    t0 = event["t_start"]
    t_grace = t0 + pd.Timedelta(hours=GRACE_H)
    t_post  = t0 + pd.Timedelta(hours=POST_H)
    t_pre   = t0 - pd.Timedelta(hours=PRE_H)

    pre_scores  = score[t_pre:t0]
    post_scores = score[t_grace:t_post]

    detections = post_scores[post_scores > threshold]
    detected = len(detections) > 0
    detect_min = float((detections.index[0] - t0).total_seconds() / 60) if detected else None

    # False alarm rate in pre-event window
    fa_rate = float((pre_scores > threshold).mean()) if len(pre_scores) else 0.0

    return {
        "pipe": event["pipe"],
        "t_start": str(t0),
        "peak_m3h": event["peak_m3h"],
        "duration_h": round(event["duration_h"], 1),
        "detected": detected,
        "detect_min": round(detect_min, 1) if detect_min is not None else None,
        "pre_fa_rate": round(fa_rate, 4),
        "pre_max_score": round(float(pre_scores.max()), 2) if len(pre_scores) else None,
        "post_max_score": round(float(post_scores.max()), 2) if len(post_scores) else None,
    }


# ── 6. ROC AUC on pre/post event windows ─────────────────────────────────────

def compute_auc(score: pd.Series, events: list[dict]) -> float:
    """AUC on pre-event (label=0) vs post-event (label=1) hourly windows across all events.
    This is robust to the Jan-1 starters contaminating the full-year label."""
    scores, labels = [], []
    for ev in events:
        t0    = pd.Timestamp(ev["t_start"])
        t_pre = t0 - pd.Timedelta(hours=PRE_H)
        t_post_end = t0 + pd.Timedelta(hours=POST_H)
        pre  = score[t_pre:t0].resample("h").max().dropna()
        post = score[(t0 + pd.Timedelta(hours=GRACE_H)):t_post_end].resample("h").max().dropna()
        scores.extend(pre.values.tolist());  labels.extend([0] * len(pre))
        scores.extend(post.values.tolist()); labels.extend([1] * len(post))
    y = np.array(labels); s = np.array(scores)
    if y.sum() == 0 or y.sum() == len(y):
        return float("nan")
    return float(roc_auc_score(y, s))


# ── 7. Main ──────────────────────────────────────────────────────────────────

def main(threshold: float = 3.0, post_h: int = POST_H):
    global POST_H
    POST_H = post_h

    p18, p19, fl19, lk19 = load_data()

    print("Building 2018 baseline…")
    sensors, b_med, b_mad = build_baseline(p18)
    print(f"  {len(sensors)} pressure sensors, hourly median+MAD profiles")

    print("Computing anomaly scores on 2019…")
    score = anomaly_score(p19, sensors, b_med, b_mad)
    print(f"  score range: {score.min():.2f} – {score.max():.2f}  (threshold={threshold})")

    print("Identifying leak events…")
    events = leak_events(lk19)
    print(f"  {len(events)} evaluable events (excluding Jan-1 start)")

    print(f"\nPer-event detection (threshold={threshold}, grace={GRACE_H}h, window={POST_H}h):\n")
    hdr = f"{'Pipe':<8} {'Start':<20} {'Peak':>8} {'Detected':>10} {'Min to detect':>14} {'Pre-FA%':>8}"
    print(hdr)
    print("-" * len(hdr))

    results = []
    for ev in events:
        r = evaluate_event(ev, score, threshold)
        results.append(r)
        det_str = f"{r['detect_min']:.0f} min" if r["detected"] else "MISSED"
        print(f"{r['pipe']:<8} {r['t_start'][:16]:<20} {r['peak_m3h']:>7.2f}  "
              f"{'YES' if r['detected'] else 'NO':>10}  {det_str:>13}  {100*r['pre_fa_rate']:>7.1f}%")

    n_det = sum(r["detected"] for r in results)
    det_times = [r["detect_min"] for r in results if r["detected"] and r["detect_min"] is not None]
    auc = compute_auc(score, results)

    print(f"\n── Aggregate metrics (threshold={threshold}) ──")
    print(f"  Events evaluated  : {len(results)}")
    print(f"  Detection rate    : {n_det}/{len(results)}  ({100*n_det/max(len(results),1):.0f}%)")
    if det_times:
        print(f"  Median detect time: {np.median(det_times):.0f} min  "
              f"(mean {np.mean(det_times):.0f} min, p25={np.percentile(det_times,25):.0f}, p75={np.percentile(det_times,75):.0f})")
    print(f"  AUC-ROC (hourly)  : {auc:.3f}")
    print(f"  Sensors used      : {len(sensors)} pressure (L-Town / BattLeDIM 2020)")
    print(f"  Baseline year     : 2018  |  Eval year : 2019")

    output = {
        "dataset": "BattLeDIM 2020 (doi:10.5281/zenodo.4017659)",
        "network": "L-Town (anonymised European city)",
        "method": "day-matched residual z-score, same approach as AquaScope City",
        "threshold": threshold,
        "n_sensors": len(sensors),
        "n_events": len(results),
        "detection_rate": round(n_det / max(len(results), 1), 3),
        "median_detect_min": round(float(np.median(det_times)), 1) if det_times else None,
        "mean_detect_min": round(float(np.mean(det_times)), 1) if det_times else None,
        "auc_roc": round(auc, 3),
        "events": results,
    }
    OUT.write_text(json.dumps(output, indent=2))
    print(f"\nResults written to {OUT}")
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=3.0)
    ap.add_argument("--post-h", type=int, default=POST_H)
    args = ap.parse_args()
    main(args.threshold, args.post_h)
