"""Reproducible AquaScope City dataset with scenario-level, location-grouped train / validation / test splits.

Every row is one complete simulated scenario (one seed, one three-day telemetry record). No two windows of the same
simulation can fall in different splits. Leak pipes, faulty sensors and local-demand junctions used for testing are never
seen in training (location-grouped); pumps (2) and demand zones (3) are too few to hold out, so they are split by seed.
Run `python -m aquascope.city.dataset [workers]`.
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import config as K, network as N
from .features import extract, feature_names
from .sim import ScenarioSpec, run_scenario, valid_locations

PER_SPLIT = {"train": 60, "val": 15, "test": 20}       # per class per mismatch level
SPLIT_SEED = 20261218
DATASET_CSV = K.CITY_ARTIFACTS / "dataset.csv"
TELEMETRY_NPZ = K.CITY_ARTIFACTS / "telemetry.npz"      # not committed: regenerate with this module
GROUPED = {"leak": (0.25, 0.15), "sensor": (0.25, 0.125), "demand_local": (0.25, 0.125)}   # (test, val) fractions


def location_groups() -> dict[str, dict[str, list[str]]]:
    rng = np.random.default_rng(SPLIT_SEED)
    pools = {"leak": N.leak_pipes(), "sensor": N.sensor_ids(), "demand_local": N.junctions()}
    out = {}
    for name, locs in pools.items():
        p = [str(x) for x in rng.permutation(locs)]
        n_test, n_val = round(GROUPED[name][0] * len(p)), round(GROUPED[name][1] * len(p))
        out[name] = {"test": sorted(p[:n_test]), "val": sorted(p[n_test:n_test + n_val]), "train": sorted(p[n_test + n_val:])}
    return out


def _group_key(cls: str):
    if cls in K.LEAK_CLASSES:
        return "leak"
    if cls in K.SENSOR_CLASSES:
        return "sensor"
    return "demand_local" if cls == "demand_local" else None


def build_specs() -> list[tuple[str, ScenarioSpec]]:
    groups = location_groups()
    specs, seed = [], 1
    for split, n in PER_SPLIT.items():
        for cls in K.CLASSES:
            g = _group_key(cls)
            for mm in K.MISMATCH_LEVELS:
                for i in range(n):
                    rng = np.random.default_rng([seed, 99])
                    locs = groups[g][split] if g else valid_locations(cls)
                    loc = str(locs[i % len(locs)]) if locs else None
                    specs.append((split, ScenarioSpec(event_class=cls, seed=seed, severity=float(rng.uniform()),
                                                      mismatch=mm, location=loc)))
                    seed += 1
    return specs


def diagnosis_end(seed: int) -> int:
    """The sample at which the scenario is diagnosed: a whole hour drawn from 54-72 h (>= 10 h after the latest onset),
    so the models see windows that are only partly post-event, as in a live diagnosis."""
    return 4 * int(np.random.default_rng([seed, 55]).integers(54, 73))


def telemetry_dict(P: np.ndarray, F: np.ndarray) -> dict:
    return {"time": np.arange(K.N_SAMPLES) * K.REPORT_STEP,
            "pressure": {s["id"]: P[i] for i, s in enumerate(N.pressure_sensors())},
            "flow": {s["id"]: F[i] for i, s in enumerate(N.flow_sensors())}}


def features_row(P: np.ndarray, F: np.ndarray, end: int) -> dict:
    x, _ = extract(telemetry_dict(P, F), end)
    return dict(zip(feature_names(), x))


def _one(item):
    split, spec = item
    sc = run_scenario(spec)
    gt = sc["ground_truth"]
    tel = sc["telemetry"]
    P = np.array([tel["pressure"][s["id"]] for s in N.pressure_sensors()], dtype=np.float32)
    F = np.array([tel["flow"][s["id"]] for s in N.flow_sensors()], dtype=np.float32)
    end = diagnosis_end(spec.seed)
    row = {"split": split, "scenario_id": sc["scenario_id"], "seed": spec.seed, "label": gt["event_class"],
           "family": gt["family"], "location": gt["location"], "start_time": gt["start_time"],
           "severity": spec.severity, "mismatch": spec.mismatch, "end": end, **features_row(P, F, end)}
    return row, P, F


def _refeature(args):
    i, P, F, end = args
    return features_row(P, F, end)


def rebuild_features(workers: int = 8) -> pd.DataFrame:
    """Recompute the feature columns from the stored telemetry (no re-simulation), e.g. after a feature change."""
    df = load()
    P, F = load_telemetry()
    ends = [diagnosis_end(int(s)) for s in df.seed]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(_refeature, [(i, P[i], F[i], ends[i]) for i in range(len(df))], chunksize=40))
    meta = df[[c for c in df.columns if c not in feature_names() and c != "end"]].copy()
    out = pd.concat([meta, pd.Series(ends, name="end"), pd.DataFrame(rows)], axis=1)
    out.to_csv(DATASET_CSV, index=False)
    return out


def build(workers: int = 8) -> pd.DataFrame:
    specs = build_specs()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(_one, specs, chunksize=20))
    df = pd.DataFrame([o[0] for o in out])
    df.to_csv(DATASET_CSV, index=False)
    np.savez_compressed(TELEMETRY_NPZ, P=np.stack([o[1] for o in out]), F=np.stack([o[2] for o in out]),
                        seed=df.seed.to_numpy())
    return df


def load() -> pd.DataFrame:
    if not DATASET_CSV.exists():
        raise FileNotFoundError(f"{DATASET_CSV} missing; run `python -m aquascope.city.dataset`")
    return pd.read_csv(DATASET_CSV, dtype={"location": str})


def load_telemetry() -> tuple[np.ndarray, np.ndarray]:
    z = np.load(TELEMETRY_NPZ)
    return z["P"], z["F"]


if __name__ == "__main__":
    t = time.time()
    df = rebuild_features() if "--features-only" in sys.argv else build(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
    print(df.groupby(["split", "family"]).size().unstack(0))
    print(f"{len(df)} scenarios in {time.time() - t:.1f}s -> {DATASET_CSV}")
