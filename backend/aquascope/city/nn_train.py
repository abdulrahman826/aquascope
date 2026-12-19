"""Training of the spatio-temporal diagnosers (GNN+GRU and its two ablations). Training code only: production inference is
aquascope.city.nn. Scenario-level split exactly as the classical models (train / val / test from dataset.csv); the test
split is not read here. Model selection (epoch, temperature, abstention threshold) uses the validation split only.

Run: python -m aquascope.city.nn_train [variant ...]   (default: all three variants)
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

from . import config as K, network as N
from .dataset import load, load_telemetry
from .models import apply_T, choose_threshold, fit_T
from .nn import INPUT_SCHEMA, NN_DIR, VARIANTS, build_model, encode_arrays, graph_tensors, n_params

HIDDEN, EPOCHS, BATCH, LR, WD, SEED = 48, 60, 64, 3e-3, 1e-4, 7
W_ANOM, W_LOC = 0.5, 1.0
VERSION = "1.0.0"


def inputs_and_targets():
    df = load()
    P, F = load_telemetry()
    assert len(df) == len(P) and (np.load(K.CITY_ARTIFACTS / "telemetry.npz")["seed"] == df.seed.to_numpy()).all()
    X = np.stack([encode_arrays(P[i], F[i], int(df.end.iloc[i])) for i in range(len(df))]).astype(np.float32)
    y = df.label.map(K.CLASSES.index).to_numpy()
    pipes = graph_tensors()["pipes"]
    loc = np.array([pipes.index(l) if (c in K.LEAK_CLASSES) else -1 for c, l in zip(df.label, df.location)])
    return df, X, y, loc


def _losses(torch, out, y, loc):
    F = torch.nn.functional
    ce = F.cross_entropy(out["logits"], y)
    anom = F.binary_cross_entropy_with_logits(out["anomaly"], (y != 0).float())
    m = loc >= 0
    lo = F.cross_entropy(out["loc"][m], loc[m]) if m.any() else out["loc"].sum() * 0
    return ce + W_ANOM * anom + W_LOC * lo, ce, lo


def evaluate(torch, model, X, y, loc, bs=256):
    model.eval()
    logits, locs, tot, n = [], [], 0.0, 0
    with torch.no_grad():
        for i in range(0, len(X), bs):
            out = model(torch.tensor(X[i:i + bs]))
            l, _, _ = _losses(torch, out, torch.tensor(y[i:i + bs]), torch.tensor(loc[i:i + bs]))
            tot += float(l) * len(X[i:i + bs]); n += len(X[i:i + bs])
            logits.append(out["logits"].numpy()); locs.append(out["loc"].numpy())
    return tot / n, np.concatenate(logits), np.concatenate(locs)


def macro_f1(y, pred):
    from sklearn.metrics import f1_score
    return float(f1_score(y, pred, average="macro"))


def train_variant(variant: str, df, X, y, loc) -> dict:
    import torch
    torch.manual_seed(SEED); np.random.seed(SEED)
    torch.set_num_threads(10)
    tr, va = (df.split == "train").to_numpy(), (df.split == "val").to_numpy()
    model = build_model(variant, HIDDEN)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=LR, total_steps=EPOCHS * int(np.ceil(tr.sum() / BATCH)))
    Xtr, ytr, ltr = X[tr], y[tr], loc[tr]
    Xva, yva, lva = X[va], y[va], loc[va]
    rng = np.random.default_rng(SEED)
    best, best_state, hist, t0 = (-1.0, 1e9), None, [], time.time()      # best = (val macro-F1, -val loss)
    for ep in range(EPOCHS):
        model.train()
        order = rng.permutation(len(Xtr))
        run = 0.0
        for i in range(0, len(order), BATCH):
            b = order[i:i + BATCH]
            out = model(torch.tensor(Xtr[b]))
            loss, _, _ = _losses(torch, out, torch.tensor(ytr[b]), torch.tensor(ltr[b]))
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step(); sched.step()
            run += float(loss) * len(b)
        vl, vlog, _ = evaluate(torch, model, Xva, yva, lva)
        f1 = macro_f1(yva, vlog.argmax(1))
        hist.append({"epoch": ep + 1, "train_loss": run / len(order), "val_loss": vl, "val_macro_f1": f1})
        print(f"[{variant}] ep {ep + 1:02d} train {run / len(order):.3f} val {vl:.3f} valF1 {f1:.3f} ({time.time() - t0:.0f}s)", flush=True)
        if (f1, -vl) > (best[0], -best[1]):        # checkpoint = highest validation macro-F1 (the loc head over-fits earlier than the classifier)
            best, best_state = (f1, vl), {k: v.clone() for k, v in model.state_dict().items()}
            best_ep = ep + 1
    model.load_state_dict(best_state)
    _, vlog, vloc = evaluate(torch, model, Xva, yva, lva)
    p = np.exp(vlog - vlog.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
    T = fit_T(p, yva)
    thr = choose_threshold(apply_T(p, T), yva)
    torch.save(model.state_dict(), NN_DIR / f"{variant}.pt")
    return {"params": n_params(model), "epochs": EPOCHS, "best_val_loss": best[1], "best_epoch": best_ep, "temperature": T,
            "abstention_threshold": thr, "val_macro_f1": macro_f1(yva, vlog.argmax(1)),
            "train_seconds": round(time.time() - t0, 1), "history": hist}


def main(variants=VARIANTS):
    NN_DIR.mkdir(parents=True, exist_ok=True)
    df, X, y, loc = inputs_and_targets()
    meta_path = NN_DIR / "nn_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {"variants": {}}
    meta.update({"model_id": K.MODEL_ID, "version": VERSION, "input_schema": INPUT_SCHEMA, "hidden": HIDDEN,
                 "steps": 48, "pool": 4, "seed": SEED, "epochs": EPOCHS, "batch": BATCH, "lr": LR,
                 "loss": f"CE(12 classes) + {W_ANOM}*BCE(fault vs normal) + {W_LOC}*CE(leak pipe, leak scenarios only)",
                 "n_train": int((df.split == "train").sum()), "n_val": int((df.split == "val").sum()),
                 "checkpoint_selection": "highest validation macro-F1 (validation split only)", "device": "cpu"})
    for v in variants:
        meta["variants"][v] = train_variant(v, df, X, y, loc)
        meta_path.write_text(json.dumps(meta, indent=1))
    return meta


if __name__ == "__main__":
    main(tuple(sys.argv[1:]) or VARIANTS)
