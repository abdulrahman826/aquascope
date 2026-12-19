"""Spatio-temporal neural diagnosis for AquaScope City: GCN (spatial) + GRU (temporal), with ablations.

Production inference lives here; training lives in nn_train.py. PyTorch is imported lazily and only CPU is required.

Input (model input schema `city-nn-input-1`):
  a graph with one vertex per EPANET node (74 junctions, 2 reservoirs, 3 tanks) and one edge per link (106 pipes, 2 pumps),
  typed by the topology (never inferred), and 48 hourly steps covering the 48 h that end at the diagnosis time (54-72 h):
    dynamic channels per vertex and step:
      0  asinh(day-matched pressure residual / 1 m)          at pressure-sensor vertices, else 0
      1  fraction of the pooled readings that were observed   at pressure-sensor vertices, else 0
      2  asinh(day-matched relative flow residual / 0.05)     summed over the flow-sensor links incident to the vertex
      3  fraction of the pooled flow readings observed        (same incidence)
    static channels per vertex: elevation (z), log base demand (z), kind one-hot (3), zone one-hot (3), pressure-sensor flag,
    flow-sensor-endpoint flag.
  A missing reading is encoded as value 0 with observed fraction 0 (a mask), never as a filled-in measurement. Only
  telemetry up to the end of the window is used; no label or future information enters.

Outputs: 12-class logits (fault subtype, from which the four families follow), an anomaly logit (fault vs normal) and a
per-pipe leak-location score over the 103 leak pipes (a softmax over pipes, shared weights, so it can rank pipes never
seen in training).
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from . import config as K, network as N
from .features import residuals

STEPS, POOL = 48, 4
N_DYN, N_STATIC = 4, 10
INPUT_SCHEMA = "city-nn-input-1"
NN_DIR = K.CITY_ARTIFACTS / "nn"
VARIANTS = ("gnn_gru", "gnn_only", "gru_only")


# ---------------------------------------------------------------- graph and input encoding
@lru_cache(maxsize=1)
def graph_tensors() -> dict:
    topo = N.topology()
    nodes = topo["nodes"]
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    V = len(nodes)
    A = np.eye(V, dtype=np.float32)
    for l in topo["links"]:
        a, b = idx[l["from"]], idx[l["to"]]
        A[a, b] = A[b, a] = 1.0
    d = A.sum(1)
    A_hat = A / np.sqrt(d[:, None] * d[None, :])
    elev = np.array([n["elevation_m"] for n in nodes], np.float32)
    dem = np.log1p(np.array([n.get("base_demand_cmh", 0.0) for n in nodes], np.float32))
    zs = N.zones()
    ps_nodes = {s["node"] for s in N.pressure_sensors()}
    fs_ends = {e for s in N.flow_sensors() for e in N.link_ends()[s["link"]]}
    static = np.stack(
        [(elev - elev.mean()) / (elev.std() + 1e-6), (dem - dem.mean()) / (dem.std() + 1e-6)]
        + [np.array([n["kind"] == k for n in nodes], np.float32) for k in ("junction", "reservoir", "tank")]
        + [np.array([n["zone"] == z for n in nodes], np.float32) for z in zs]
        + [np.array([n["id"] in ps_nodes for n in nodes], np.float32), np.array([n["id"] in fs_ends for n in nodes], np.float32)],
        axis=1)
    assert static.shape[1] == N_STATIC
    links = {l["id"]: l for l in topo["links"]}
    pipes = N.leak_pipes()
    eu = np.array([idx[links[p]["from"]] for p in pipes]); ev = np.array([idx[links[p]["to"]] for p in pipes])
    ef = np.array([[np.log(links[p]["diameter_mm"]), np.log(links[p]["length_m"])] for p in pipes], np.float32)
    ef = (ef - ef.mean(0)) / (ef.std(0) + 1e-6)
    return {"A_hat": A_hat, "static": static.astype(np.float32), "eu": eu, "ev": ev, "ef": ef, "pipes": pipes,
            "node_ids": [n["id"] for n in nodes], "ps_idx": [idx[s["node"]] for s in N.pressure_sensors()],
            "fs_ends": [[idx[e] for e in N.link_ends()[s["link"]]] for s in N.flow_sensors()]}


def _pool(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(sensors, 192) -> value mean over the readings that exist, observed fraction; both (sensors, 48)."""
    b = x.reshape(x.shape[0], STEPS, POOL)
    ok = np.isfinite(b)
    v = np.where(ok, b, 0.0).sum(2) / np.maximum(ok.sum(2), 1)
    return v, ok.mean(2)


def encode(telemetry: dict, end: int = K.N_SAMPLES) -> np.ndarray:
    """Telemetry dict -> (STEPS, V, N_DYN) float32 (see module docstring): the 48 h that end at sample `end`; later
    samples are never read."""
    R = residuals(telemetry, end)
    lo = end - STEPS * POOL
    g = graph_tensors()
    V = len(g["node_ids"])
    X = np.zeros((STEPS, V, N_DYN), np.float32)
    pv, po = _pool(R["d"][:, lo:end])
    for i, vi in enumerate(g["ps_idx"]):
        X[:, vi, 0] = np.arcsinh(pv[i] / 1.0)
        X[:, vi, 1] = po[i]
    fv, fo = _pool(R["df"][:, lo:end])
    for i, ends in enumerate(g["fs_ends"]):
        for vi in ends:
            X[:, vi, 2] += np.arcsinh(fv[i] / 0.05)
            X[:, vi, 3] += fo[i]
    X[:, :, 3] = np.minimum(X[:, :, 3], 1.0)
    return X


def encode_arrays(P: np.ndarray, F: np.ndarray, end: int = K.N_SAMPLES) -> np.ndarray:
    tel = {"time": np.arange(K.N_SAMPLES) * K.REPORT_STEP,
           "pressure": {s["id"]: P[i] for i, s in enumerate(N.pressure_sensors())},
           "flow": {s["id"]: F[i] for i, s in enumerate(N.flow_sensors())}}
    return encode(tel, end)


# ---------------------------------------------------------------- model
def build_model(variant: str = "gnn_gru", hid: int = 48):
    import torch
    import torch.nn as nn

    use_gnn, use_gru = variant in ("gnn_gru", "gnn_only"), variant in ("gnn_gru", "gru_only")
    g = graph_tensors()

    class SpatioTemporalNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.variant, self.hid = variant, hid
            self.register_buffer("A", torch.tensor(g["A_hat"] if use_gnn else np.eye(len(g["node_ids"]), dtype=np.float32)))
            self.register_buffer("S", torch.tensor(g["static"]))
            self.register_buffer("eu", torch.tensor(g["eu"])); self.register_buffer("ev", torch.tensor(g["ev"]))
            self.register_buffer("ef", torch.tensor(g["ef"]))
            self.inp = nn.Linear(N_DYN + N_STATIC, hid)
            self.gcn1, self.gcn2 = nn.Linear(hid, hid), nn.Linear(hid, hid)
            self.act = nn.ReLU()
            if use_gru:
                self.gru = nn.GRU(hid, hid, batch_first=True)
            else:
                self.tproj = nn.Linear(2 * hid, hid)
            self.cls = nn.Sequential(nn.Linear(2 * hid, hid), nn.ReLU(), nn.Dropout(0.1), nn.Linear(hid, len(K.CLASSES)))
            self.anom = nn.Linear(2 * hid, 1)
            self.loc = nn.Sequential(nn.Linear(2 * hid + 2, hid), nn.ReLU(), nn.Linear(hid, 1))

        def encode_nodes(self, x):                       # x (B,T,V,Cdyn) -> (B,V,H)
            B, T, V, _ = x.shape
            h = torch.cat([x, self.S.expand(B, T, V, -1)], -1)
            h = self.act(self.inp(h))
            h = h + self.act(self.gcn1(self.A @ h))      # message passing along the pipes at every time step
            h = h + self.act(self.gcn2(self.A @ h))
            if use_gru:
                _, last = self.gru(h.permute(0, 2, 1, 3).reshape(B * V, T, self.hid))
                return last[0].reshape(B, V, self.hid)
            late = h[:, T // 2:].mean(1)
            return self.act(self.tproj(torch.cat([h.mean(1), late], -1)))

        def forward(self, x):
            z = self.encode_nodes(x)                     # (B,V,H)
            gvec = torch.cat([z.mean(1), z.max(1).values], -1)
            zu, zv = z[:, self.eu], z[:, self.ev]        # (B,E,H) typed: vertex tensors indexed by link endpoints
            ef = self.ef.expand(z.shape[0], -1, -1)
            loc = self.loc(torch.cat([zu + zv, (zu - zv).abs(), ef], -1)).squeeze(-1)
            return {"logits": self.cls(gvec), "anomaly": self.anom(gvec).squeeze(-1), "loc": loc}

    return SpatioTemporalNet()


def n_params(model) -> int:
    return sum(p.numel() for p in model.parameters())


# ---------------------------------------------------------------- inference
class NeuralDiagnoser:
    """Loaded, calibrated, CPU inference for one trained variant. Never executes an intervention: its output is evidence."""

    def __init__(self, variant: str = "gnn_gru"):
        import torch
        self.torch = torch
        meta = json.loads((NN_DIR / "nn_meta.json").read_text())
        if meta["input_schema"] != INPUT_SCHEMA or meta["model_id"] != K.MODEL_ID:
            raise RuntimeError("neural model schema/network mismatch; retrain")
        self.meta, self.variant = meta, variant
        self.model = build_model(variant, meta["hidden"])
        self.model.load_state_dict(torch.load(NN_DIR / f"{variant}.pt", map_location="cpu", weights_only=True))
        self.model.eval()
        self.T = meta["variants"][variant]["temperature"]
        self.threshold = meta["variants"][variant]["abstention_threshold"]
        self.pipes = graph_tensors()["pipes"]

    def _run(self, X: np.ndarray) -> dict:
        torch = self.torch
        with torch.no_grad():
            out = self.model(torch.tensor(X[None] if X.ndim == 3 else X))
        z = out["logits"].numpy() / self.T
        p = np.exp(z - z.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
        loc = out["loc"].numpy(); loc = np.exp(loc - loc.max(1, keepdims=True)); loc /= loc.sum(1, keepdims=True)
        return {"proba": p, "anomaly": 1 / (1 + np.exp(-out["anomaly"].numpy())), "loc": loc}

    def predict_encoded(self, X: np.ndarray) -> dict:
        return self._run(X)

    def diagnose(self, telemetry: dict, explain: bool = True, end: int = K.N_SAMPLES) -> dict:
        X = encode(telemetry, end)
        o = self._run(X)
        p = o["proba"][0]
        loc = o["loc"][0]
        order = np.argsort(-loc)
        res = {"model": {"id": f"city-{self.variant}", "version": self.meta["version"], "input_schema": INPUT_SCHEMA,
                         "supported_network": K.MODEL_ID, "status": "executed"},
               "scores": dict(zip(K.CLASSES, p.round(6).tolist())), "anomaly_probability": float(o["anomaly"][0]),
               "leak_candidates": [{"pipe": self.pipes[i], "score": float(loc[i])} for i in order[:5]],
               "ranked_pipes": [self.pipes[i] for i in order]}
        if explain:
            res["evidence"] = self.occlusion_evidence(telemetry, int(p.argmax()), end=end)
        return res

    def occlusion_evidence(self, telemetry: dict, cls_idx: int, top: int = 4, end: int = K.N_SAMPLES) -> list[dict]:
        """Which sensors the predicted class depends on: blank one sensor at a time (its readings become missing, exactly
        as a real outage would) and report the drop in the class probability. Every item names a real sensor."""
        base = self._run(encode(telemetry, end))["proba"][0][cls_idx]
        items = []
        for kind, sensors in (("pressure", N.pressure_sensors()), ("flow", N.flow_sensors())):
            for s in sensors:
                tel = {"time": telemetry["time"], "pressure": dict(telemetry["pressure"]), "flow": dict(telemetry["flow"])}
                tel[kind][s["id"]] = np.full(len(telemetry[kind][s["id"]]), np.nan)
                items.append({"sensor": s["id"], "kind": kind,
                              "probability_drop": float(base - self._run(encode(tel, end))["proba"][0][cls_idx])})
        items.sort(key=lambda d: -d["probability_drop"])
        return items[:top]
