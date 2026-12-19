"""AquaScope City classical models: physics (A), Random Forest (B), hybrid stacker (C), temperature calibration, abstention.

Data use (identical to Net1):
  train -> RF fit; out-of-fold RF probabilities (GroupKFold by location/seed) -> hybrid stacker fit
  val   -> physics parameter search, temperature calibration per approach, abstention-threshold selection
  test  -> evaluation only (evaluate.py)
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, fields

import joblib
import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

from . import config as K, physics
from .dataset import load
from .features import feature_names

MODEL_PATH = K.CITY_ARTIFACTS / "models.joblib"
PHYS_PATH = K.CITY_ARTIFACTS / "physics_params.json"
APPROACHES = ["physics", "random_forest", "hybrid"]
TARGET_SELECTIVE_RISK = 0.05
RF_SEED = 42


def tune_physics(n_iter: int = 40, seed: int = 0) -> physics.PhysicsParams:
    """Random search on the VALIDATION split (macro-F1). Never touches test."""
    va = load().query("split == 'val'")
    rng = np.random.default_rng(seed)
    best, best_f1 = physics.PhysicsParams(), -1.0
    for i in range(n_iter):
        cand = best if i == 0 else physics.PhysicsParams(**{
            f.name: float(getattr(best, f.name) * np.exp(rng.normal(0, 0.3))) for f in fields(physics.PhysicsParams)})
        pred = np.array(K.CLASSES)[physics.predict_matrix(va, cand).argmax(1)]
        f1 = f1_score(va.label, pred, average="macro")
        if f1 > best_f1:
            best, best_f1 = cand, f1
            print(f"iter {i}: val macro-F1 {f1:.3f}", flush=True)
    PHYS_PATH.write_text(json.dumps({"params": asdict(best), "val_macro_f1": best_f1, "n_val": len(va)}, indent=2))
    return best


def load_params() -> physics.PhysicsParams:
    return physics.PhysicsParams(**json.loads(PHYS_PATH.read_text())["params"]) if PHYS_PATH.exists() else physics.PhysicsParams()


def _groups(df) -> np.ndarray:
    return np.where(df.label.isin(list(K.LEAK_CLASSES | K.SENSOR_CLASSES | {"demand_local"})),
                    df.label.str.split("_").str[0] + ":" + df.location.astype(str), "seed:" + df.seed.astype(str))


def _rf() -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced", random_state=RF_SEED, n_jobs=-1)


def _rf_proba(rf, X) -> np.ndarray:
    p = rf.predict_proba(X)
    out = np.zeros((len(X), len(K.CLASSES)))
    for j, c in enumerate(rf.classes_):
        out[:, K.CLASSES.index(c)] = p[:, j]
    return out


def _stack_X(p_rf, p_phys) -> np.ndarray:
    return np.hstack([np.log(p_rf + 1e-3), np.log(p_phys + 1e-6)])


def apply_T(p, T) -> np.ndarray:
    z = np.log(p + 1e-9) / T
    z = np.exp(z - z.max(1, keepdims=True))
    return z / z.sum(1, keepdims=True)


def fit_T(p, y_idx) -> float:
    nll = lambda T: -np.mean(np.log(apply_T(p, T)[np.arange(len(y_idx)), y_idx] + 1e-12))
    return float(minimize_scalar(nll, bounds=(0.05, 20), method="bounded").x)


def choose_threshold(p, y_idx, target=TARGET_SELECTIVE_RISK) -> float:
    """Smallest confidence threshold whose selective risk on these data is <= target."""
    conf, correct = p.max(1), p.argmax(1) == y_idx
    for t in np.round(np.arange(0.30, 0.995, 0.01), 2):
        m = conf >= t
        if m.sum() >= 10 and 1 - correct[m].mean() <= target:
            return float(t)
    return 0.99


def _stack_proba(stacker, Xs) -> np.ndarray:
    p = stacker.predict_proba(Xs)
    out = np.zeros_like(p)
    for j, c in enumerate(stacker.classes_):
        out[:, K.CLASSES.index(c)] = p[:, j]
    return out


def raw_probas(rf, stacker, df, pp) -> dict:
    p_rf = _rf_proba(rf, df[feature_names()])
    p_ph = physics.predict_matrix(df, pp)
    return {"physics": p_ph, "random_forest": p_rf, "hybrid": _stack_proba(stacker, _stack_X(p_rf, p_ph))}


def train() -> dict:
    df = load()
    F = feature_names()
    tr, va = df[df.split == "train"], df[df.split == "val"]
    pp = load_params()
    t0 = time.time()
    rf = _rf().fit(tr[F], tr.label)
    oof = np.zeros((len(tr), len(K.CLASSES)))
    for a, b in GroupKFold(n_splits=5).split(tr, tr.label, _groups(tr)):
        m = _rf().fit(tr.iloc[a][F], tr.iloc[a].label)
        oof[b] = _rf_proba(m, tr.iloc[b][F])
    stacker = LogisticRegression(C=0.5, max_iter=3000).fit(_stack_X(oof, physics.predict_matrix(tr, pp)), tr.label)
    y_va = va.label.map(K.CLASSES.index).to_numpy()
    raw_va = raw_probas(rf, stacker, va, pp)
    temps = {a: fit_T(raw_va[a], y_va) for a in APPROACHES}
    thresholds = {a: choose_threshold(apply_T(raw_va[a], temps[a]), y_va) for a in APPROACHES}
    b = {"rf": rf, "stacker": stacker, "temperatures": temps, "thresholds": thresholds, "feature_names": F,
         "classes": K.CLASSES, "physics_params": pp, "n_train": len(tr), "n_val": len(va),
         "train_seconds": round(time.time() - t0, 1), "model_id": K.MODEL_ID}
    joblib.dump(b, MODEL_PATH, compress=3)
    meta = {k: v for k, v in b.items() if k not in ("rf", "stacker", "physics_params")}
    (K.CITY_ARTIFACTS / "model_meta.json").write_text(json.dumps(meta, indent=2))
    return b


_BUNDLE = None


def bundle() -> dict:
    global _BUNDLE
    if _BUNDLE is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError("city models missing; run `python -m aquascope.city.models`")
        b = joblib.load(MODEL_PATH)
        if b["feature_names"] != feature_names() or b["classes"] != K.CLASSES:
            raise RuntimeError("feature schema of the saved city model does not match the code; retrain")
        b["rf"].set_params(n_jobs=1)   # inference only: threads add nothing for one row and sklearn's per-task warnings.catch_warnings() races between them (see docs/final_evaluation/WARNINGS_ANALYSIS.md)
        _BUNDLE = b
    return _BUNDLE


def calibrated_probas(df) -> dict:
    b = bundle()
    raw = raw_probas(b["rf"], b["stacker"], df, b["physics_params"])
    return {a: apply_T(raw[a], b["temperatures"][a]) for a in APPROACHES}


if __name__ == "__main__":
    import sys
    if "--tune" in sys.argv:
        tune_physics()
    b = train()
    print({k: b[k] for k in ("temperatures", "thresholds", "n_train", "n_val", "train_seconds")})
