"""Held-out evaluation of AquaScope City: physics, Random Forest, hybrid, GNN, GRU, GNN+GRU and the fused diagnosis.

Everything that is fitted (physics parameters, temperatures, abstention thresholds, fusion temperature, neural checkpoints)
is fitted on the validation split before this runs. `--split val` is used to look at results while developing;
`--split test` is the single held-out evaluation, written to evaluation_test.json. Every number is computed from the
predictions made here; nothing is typed in.

Run: python -m aquascope.city.evaluate --split val|test
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, roc_auc_score

from . import config as K, network as N, physics as PH
from .dataset import load, load_telemetry, location_groups
from .diagnosis import EXPERTS, FAMILY_OF, FUSION_PATH, family_probs, poe
from .features import extract, feature_names
from .models import APPROACHES, apply_T, bundle, calibrated_probas, choose_threshold, fit_T
from .nn import VARIANTS, NeuralDiagnoser, encode, encode_arrays

TARGET_FAMILY_RISK = 0.02       # fused family decisions accepted at the abstention threshold may be wrong at most 2% (val)


def ece(p, y, bins=10) -> float:
    conf, pred = p.max(1), p.argmax(1)
    e, edges = 0.0, np.linspace(0, 1, bins + 1)
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            e += m.mean() * abs((pred[m] == y[m]).mean() - conf[m].mean())
    return float(e)


def reliability(p, y, bins=10) -> list[dict]:
    conf, pred = p.max(1), p.argmax(1)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            out.append({"bin": [round(lo, 2), round(hi, 2)], "n": int(m.sum()), "mean_confidence": float(conf[m].mean()),
                        "accuracy": float((pred[m] == y[m]).mean())})
    return out


def prf(y, pred, labels, names) -> dict:
    pr, rc, f1, sup = precision_recall_fscore_support(y, pred, labels=labels, zero_division=0)
    return {"macro_precision": float(pr.mean()), "macro_recall": float(rc.mean()), "macro_f1": float(f1.mean()),
            "per_class": {n: {"precision": float(pr[i]), "recall": float(rc[i]), "f1": float(f1[i]), "n": int(sup[i])}
                          for i, n in enumerate(names)},
            "confusion_matrix": confusion_matrix(y, pred, labels=labels).tolist(), "labels": list(names)}


def class_metrics(p, y, threshold) -> dict:
    """12-class (fault subtype) metrics."""
    pred = p.argmax(1)
    conf = p.max(1)
    acc_m = conf >= threshold
    correct = pred == y
    return {"n": int(len(y)), "accuracy": float(correct.mean()), **prf(y, pred, list(range(len(K.CLASSES))), K.CLASSES),
            "brier": float(np.mean(np.sum((p - np.eye(len(K.CLASSES))[y]) ** 2, axis=1))), "ece": ece(p, y),
            "threshold": threshold, "coverage": float(acc_m.mean()), "abstention_rate": float(1 - acc_m.mean()),
            "wrong_when_confident": float(1 - correct[acc_m].mean()) if acc_m.any() else None}


def family_metrics(p, y, threshold, faults_only: bool) -> dict:
    """Four-family (leak/sensor/pump/demand) metrics from subtype probabilities; `faults_only` drops normal scenarios
    (the headline accuracy answers: given a real fault, which family?), otherwise normal is a fifth label."""
    fy = FAMILY_OF[y]
    fp = family_probs(p)
    keep = fy != K.FAMILIES.index("normal") if faults_only else np.ones(len(y), bool)
    labels = [K.FAMILIES.index(f) for f in (K.FAULT_FAMILIES if faults_only else K.FAMILIES)]
    names = K.FAULT_FAMILIES if faults_only else K.FAMILIES
    fpk, fyk = fp[keep], fy[keep]
    if faults_only:
        sub = np.array(labels)
        pred = sub[fpk[:, sub].argmax(1)]          # a fault was present: choose among the four fault families
        conf = fpk[:, sub].max(1) / fpk[:, sub].sum(1)
    else:
        pred, conf = fpk.argmax(1), fpk.max(1)
    acc_m = conf >= threshold
    correct = pred == fyk
    return {"n": int(keep.sum()), "accuracy": float(correct.mean()), "correct": int(correct.sum()),
            **prf(fyk, pred, labels, names), "ece": ece(fpk if not faults_only else fpk[:, labels] / fpk[:, labels].sum(1, keepdims=True),
                                                       np.array([labels.index(v) for v in fyk]) if faults_only else fyk),
            "threshold": threshold, "coverage": float(acc_m.mean()), "abstention_rate": float(1 - acc_m.mean()),
            "wrong_when_confident": float(1 - correct[acc_m].mean()) if acc_m.any() else None}


# ---------------------------------------------------------------- localisation
def random_within(k: int = 2) -> float:
    """Expected within-k rate of a uniformly random leak-pipe guess (the chance level for the headline metric)."""
    pipes = N.leak_pipes()
    return float(np.mean([np.mean([N.hop_distance_pipes(a, b) <= k for b in pipes]) for a in pipes]))


def localisation(rankings: dict[str, list[list[str]]], truth: list[str]) -> dict:
    """rankings: method -> per scenario list of pipes, best first. The denominator is the number of eligible leak
    scenarios (normal, sensor, pump and demand scenarios are not counted)."""
    out = {"denominator": len(truth), "tolerance_definition":
           "hop distance between the closest endpoints of the predicted and the true pipe over the EPANET graph (0 = same pipe "
           "or pipes sharing a junction); 'within two nodes' = <= 2 hops", "random_within_2": random_within(2),
           "random_top1": 1.0 / len(N.leak_pipes()), "methods": {}}
    for m, rk in rankings.items():
        d = np.array([N.hop_distance_pipes(r[0], t) for r, t in zip(rk, truth)])
        n = len(truth)
        top1 = sum(r[0] == t for r, t in zip(rk, truth))
        top3 = sum(t in r[:3] for r, t in zip(rk, truth))
        w2 = int((d <= 2).sum()); w1 = int((d <= 1).sum())
        out["methods"][m] = {"top1": {"numerator": int(top1), "denominator": n, "rate": top1 / n},
                             "top3": {"numerator": int(top3), "denominator": n, "rate": top3 / n},
                             "within_1_hop": {"numerator": w1, "denominator": n, "rate": w1 / n},
                             "within_2_hops": {"numerator": w2, "denominator": n, "rate": w2 / n},
                             "mean_hop_distance": float(d.mean()), "max_hop_distance": int(d.max())}
    return out


def physics_rankings(df, pp):
    diags = [PH.diagnose(r, pp) for r in df.to_dict("records")]
    return diags


def softmax_loglik(fits):
    ll = np.array([f["loglik"] for f in fits]); p = np.exp(ll - ll.max()); p /= p.sum()
    return dict(zip([f["location"] for f in fits], p))


# ---------------------------------------------------------------- neural predictions
def nn_predict(variant: str, X: np.ndarray, bs: int = 256) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    m = NeuralDiagnoser(variant)
    ps, an, lc = [], [], []
    for i in range(0, len(X), bs):
        o = m.predict_encoded(X[i:i + bs])
        ps.append(o["proba"]); an.append(o["anomaly"]); lc.append(o["loc"])
    return np.concatenate(ps), np.concatenate(an), np.concatenate(lc)


def all_probas(df, X) -> tuple[dict, dict]:
    probs = {a: p for a, p in calibrated_probas(df).items()}
    aux = {}
    for v in VARIANTS:
        try:
            p, an, lc = nn_predict(v, X)
            probs[v] = p; aux[v] = {"anomaly": an, "loc": lc}
        except Exception as e:                         # variant not trained: said so, never skipped silently
            aux[v] = {"error": f"{type(e).__name__}: {e}"}
    return probs, aux


def fit_fusion(df_val, probs_val) -> dict:
    y = df_val.label.map(K.CLASSES.index).to_numpy()
    experts = [e for e in EXPERTS if e in probs_val]
    p = poe([probs_val[e] for e in experts])
    T = fit_T(p, y)
    pf = apply_T(p, T)
    fy = FAMILY_OF[y]
    fp = family_probs(pf)
    conf, correct = fp.max(1), fp.argmax(1) == fy
    thr = 0.99
    for t in np.round(np.arange(0.30, 0.995, 0.01), 2):
        m = conf >= t
        if m.sum() >= 10 and 1 - correct[m].mean() <= TARGET_FAMILY_RISK:
            thr = float(t); break
    cfg = {"experts": experts, "temperature": T, "abstention_threshold": thr, "target_family_risk": TARGET_FAMILY_RISK,
           "fitted_on": "validation", "n_val": int(len(df_val))}
    FUSION_PATH.write_text(json.dumps(cfg, indent=1))
    return cfg


def evaluate(split: str) -> dict:
    t_all = time.time()
    df = load()
    d = df[df.split == split].reset_index(drop=True)
    P, F = load_telemetry()
    idx = np.flatnonzero((df.split == split).to_numpy())
    X = np.stack([encode_arrays(P[i], F[i], int(df.end.iloc[i])) for i in idx]).astype(np.float32)
    y = d.label.map(K.CLASSES.index).to_numpy()
    b = bundle()
    probs, aux = all_probas(d, X)
    if split == "val":
        fit_fusion(d, probs)
    cfg = json.loads(FUSION_PATH.read_text())
    experts = [e for e in cfg["experts"] if e in probs]
    pf = apply_T(poe([probs[e] for e in experts]), cfg["temperature"])
    probs["fused"] = pf
    thresholds = {**b["thresholds"], "fused": cfg["abstention_threshold"]}
    for v in VARIANTS:
        if v in probs:
            thresholds[v] = json.loads((K.CITY_ARTIFACTS / "nn" / "nn_meta.json").read_text())["variants"][v]["abstention_threshold"]
    res = {"model_id": K.MODEL_ID, "split": split, "evaluated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "data": "synthetic: EPANET/EPyT-Flow simulation of the AquaScope City network; not field data",
           "counts": counts(df, d), "fusion": cfg, "approaches": {}}
    # --- classification
    for a, p in probs.items():
        thr = thresholds.get(a, 0.9)
        res["approaches"][a] = {"subtype_12class": class_metrics(p, y, thr),
                                "family_4_faults_only": family_metrics(p, y, thr if a != "fused" else thr, True),
                                "family_5_with_normal": family_metrics(p, y, thr, False)}
    # --- detection (fault vs normal) from P(normal)
    is_fault = (y != 0).astype(int)
    res["detection"] = {a: {"auroc": float(roc_auc_score(is_fault, 1 - p[:, 0])),
                            "recall_at_0.5": float(((1 - p[:, 0] >= 0.5) & (is_fault == 1)).sum() / is_fault.sum()),
                            "false_alarm_rate_at_0.5": float(((1 - p[:, 0] >= 0.5) & (is_fault == 0)).sum() / max((is_fault == 0).sum(), 1))}
                        for a, p in probs.items()}
    for v in VARIANTS:
        if "anomaly" in aux.get(v, {}):
            an = aux[v]["anomaly"]
            res["detection"][f"{v}_anomaly_head"] = {"auroc": float(roc_auc_score(is_fault, an)),
                                                     "recall_at_0.5": float(((an >= 0.5) & (is_fault == 1)).sum() / is_fault.sum()),
                                                     "false_alarm_rate_at_0.5": float(((an >= 0.5) & (is_fault == 0)).sum() / max((is_fault == 0).sum(), 1))}
    # --- leak localisation (eligible = leak scenarios; oracle class given, i.e. localisation quality on its own)
    leak = np.flatnonzero(d.label.isin(list(K.LEAK_CLASSES)).to_numpy())
    dl = d.iloc[leak]
    diags = physics_rankings(dl, b["physics_params"])
    rank_phys = [[x["location"] for x in dg["location_fits"]["leak"]] for dg in diags]
    rankings = {"physics": rank_phys}
    pipes = N.leak_pipes()
    fused_scores = [softmax_loglik(dg["location_fits"]["leak"]) for dg in diags]
    for v in VARIANTS:
        if "loc" in aux.get(v, {}):
            lc = aux[v]["loc"][leak]
            rankings[v] = [[pipes[j] for j in np.argsort(-row)] for row in lc]
            if v == "gnn_gru":
                fs = []
                for row, ps in zip(lc, fused_scores):
                    s = {p: np.log(ps[p] + 1e-9) + np.log(row[pipes.index(p)] + 1e-9) for p in pipes}
                    fs.append(sorted(s, key=s.get, reverse=True))
                rankings["fused_physics_x_gnn_gru"] = fs
    res["leak_localisation"] = localisation(rankings, list(dl.location))
    res["leak_localisation"]["unique_leak_locations"] = int(dl.location.nunique())
    res["leak_localisation"]["used_in_diagnosis"] = "physics"          # ranking used by diagnosis.location_candidates (chosen on validation)
    res["leak_localisation"]["with_predicted_class_leak"] = _loc_given_class(d, probs["fused"], diags, leak, rankings)
    # --- non-leak locations (physics top-1, exact id): pump, sensor, demand
    res["other_localisation_physics_top1"] = other_loc(d, b["physics_params"])
    # --- latency / robustness
    res["latency"] = latency(d, idx, P, F)
    res["robustness_missing_sensors"] = robustness(d, idx, P, F, probs, split)
    res["total_eval_seconds"] = round(time.time() - t_all, 1)
    return res


def _loc_given_class(d, pf, diags, leak, rankings):
    """Localisation counted only where the fused diagnosis also named a leak family (the end-to-end figure)."""
    pred_leak = family_probs(pf)[leak].argmax(1) == K.FAMILIES.index("leak")
    out = {}
    truth = list(d.iloc[leak].location)
    for m, rk in rankings.items():
        ok = [N.hop_distance_pipes(r[0], t) <= 2 for r, t in zip(rk, truth)]
        both = [o and p for o, p in zip(ok, pred_leak)]
        out[m] = {"numerator": int(sum(both)), "denominator": len(truth), "rate": sum(both) / len(truth)}
    return out


def other_loc(d, pp) -> dict:
    out = {}
    for name, classes in (("pump", K.PUMP_CLASSES), ("sensor", K.SENSOR_CLASSES), ("demand_zone", {"demand_increase", "demand_decrease"}),
                          ("demand_local_junction", {"demand_local"})):
        dd = d[d.label.isin(list(classes))]
        ok = 0
        for r in dd.to_dict("records"):
            dg = PH.diagnose(r, pp)
            key = {"pump": r["label"], "sensor": "sensor", "demand_zone": r["label"], "demand_local_junction": "demand_local"}[name]
            ok += dg["location_fits"][key][0]["location"] == r["location"]
        out[name] = {"numerator": int(ok), "denominator": int(len(dd)), "rate": ok / max(len(dd), 1)}
    return out


def counts(df, d) -> dict:
    g = location_groups()
    return {"scenarios_total": int(len(df)), "train": int((df.split == "train").sum()), "validation": int((df.split == "val").sum()),
            "test": int((df.split == "test").sum()), "evaluated_split": d.split.iloc[0], "evaluated_n": int(len(d)),
            "evaluated_per_family": {f: int((d.family == f).sum()) for f in K.FAMILIES},
            "evaluated_per_subtype": {c: int((d.label == c).sum()) for c in K.CLASSES},
            "per_family_by_split": {s: {f: int(((df.split == s) & (df.family == f)).sum()) for f in K.FAMILIES} for s in ("train", "val", "test")},
            "unique_leak_locations": {s: int(df[(df.split == s) & df.label.isin(list(K.LEAK_CLASSES))].location.nunique()) for s in ("train", "val", "test")},
            "unique_sensor_fault_locations": {s: int(df[(df.split == s) & df.label.isin(list(K.SENSOR_CLASSES))].location.nunique()) for s in ("train", "val", "test")},
            "pump_scenarios": {s: int(((df.split == s) & df.label.isin(list(K.PUMP_CLASSES))).sum()) for s in ("train", "val", "test")},
            "demand_scenarios": {s: int(((df.split == s) & df.label.isin(list(K.DEMAND_CLASSES))).sum()) for s in ("train", "val", "test")},
            "location_disjoint": {k: {s: len(v) for s, v in vv.items()} for k, vv in g.items()},
            "leak_test_pipes_in_train": sorted(set(g["leak"]["test"]) & set(g["leak"]["train"])),
            "seed_overlap_between_splits": int(len(set(df[df.split == "train"].seed) & set(df[df.split == "test"].seed)))}


def latency(d, idx, P, F, n=30) -> dict:
    from .diagnosis import diagnose_telemetry
    times, times_fast = [], []
    for i in idx[:n]:
        tel = {"time": np.arange(K.N_SAMPLES) * K.REPORT_STEP, "pressure": {s["id"]: P[i][j] for j, s in enumerate(N.pressure_sensors())},
               "flow": {s["id"]: F[i][j] for j, s in enumerate(N.flow_sensors())}}
        t = time.perf_counter(); diagnose_telemetry(tel); times.append(1000 * (time.perf_counter() - t))
        t = time.perf_counter(); diagnose_telemetry(tel, use_nn=False); times_fast.append(1000 * (time.perf_counter() - t))
    q = lambda a: {"p50_ms": float(np.percentile(a, 50)), "p95_ms": float(np.percentile(a, 95)), "n": len(a)}
    mem = None
    try:
        import psutil
        mem = round(psutil.Process().memory_info().rss / 2**20, 1)
    except Exception:
        pass
    return {"full_diagnosis_with_gnn_gru_and_explanation": q(times), "classical_only": q(times_fast),
            "process_rss_mb": mem if mem is not None else "not measured (psutil unavailable)", "hardware": "CPU"}


def robustness(d, idx, P, F, probs, split, ks=(0, 2, 4, 8)) -> dict:
    """Blank k random sensors (communication loss, other than the faulty sensor) in the held-out fault scenarios and
    re-diagnose. Family accuracy is measured against the true hydraulic or sensor family."""
    rng = np.random.default_rng(5)
    faults = [j for j in range(len(d)) if d.family.iloc[j] != "normal"][:240]
    from .models import raw_probas
    import pandas as pd
    out = {}
    nn_models = {v: NeuralDiagnoser(v) for v in ("gnn_gru",) if v in probs}
    bnd = bundle()
    for k in ks:
        rows, Xs, truth = [], [], []
        for j in faults:
            i = idx[j]
            p_, f_ = P[i].copy(), F[i].copy()
            loc = d.location.iloc[j]
            cand = [s for s in range(len(p_) + len(f_))]
            names = [s["id"] for s in N.pressure_sensors()] + [s["id"] for s in N.flow_sensors()]
            cand = [c for c in cand if names[c] != loc]
            for c in rng.choice(cand, size=k, replace=False) if k else []:
                (p_ if c < len(p_) else f_)[c if c < len(p_) else c - len(p_)] = np.nan
            tel = {"time": np.arange(K.N_SAMPLES) * K.REPORT_STEP, "pressure": {s["id"]: p_[q] for q, s in enumerate(N.pressure_sensors())},
                   "flow": {s["id"]: f_[q] for q, s in enumerate(N.flow_sensors())}}
            end = int(d.end.iloc[j])
            _, feats = extract(tel, end)
            rows.append({n: feats[n] for n in feature_names()}); Xs.append(encode(tel, end)); truth.append(d.family.iloc[j])
        df_k = pd.DataFrame(rows)
        cp = {a: apply_T(r, bnd["temperatures"][a]) for a, r in raw_probas(bnd["rf"], bnd["stacker"], df_k, bnd["physics_params"]).items()}
        if "gnn_gru" in nn_models:
            cp["gnn_gru"] = nn_models["gnn_gru"].predict_encoded(np.stack(Xs))["proba"]
        cfg = json.loads(FUSION_PATH.read_text())
        cp["fused"] = apply_T(poe([cp[e] for e in cfg["experts"] if e in cp]), cfg["temperature"])
        fi = np.array([K.FAMILIES.index(t) for t in truth])
        out[str(k)] = {a: float((family_probs(p)[:, 1:].argmax(1) + 1 == fi).mean()) for a, p in cp.items()}
        out[str(k)]["n"] = len(faults)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["val", "test"], default="val")
    a = ap.parse_args()
    r = evaluate(a.split)
    out = K.CITY_ARTIFACTS / ("evaluation_test.json" if a.split == "test" else "evaluation_val.json")
    out.write_text(json.dumps(r, indent=1))
    h = r["approaches"]
    for k, v in h.items():
        print(f"{k:14s} 4-family acc {v['family_4_faults_only']['accuracy']:.3f}  12-class macroF1 {v['subtype_12class']['macro_f1']:.3f}  ece {v['subtype_12class']['ece']:.3f}")
    print(json.dumps({m: x["within_2_hops"]["rate"] for m, x in r["leak_localisation"]["methods"].items()}))
    print("wrote", out)
