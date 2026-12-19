"""Sensor placement for AquaScope City by greedy leak-sensitivity selection (writes AquaCity.sensors.json).

Method (documented, deterministic): simulate one mid-size leak (severity 0.5, 36 h onset) on every leak pipe, take the
mean pressure drop at every junction over day 3, then greedily add the pressure sensor that most increases
    J(S) = mean_l min(max_{s in S} |dp_{l,s}|, 2 m)                       (coverage: is every leak seen?)
         + mean_{l<l'} min(|| dp_l[S] - dp_l'[S] ||, 1 m)                  (resolution: can two leaks be told apart?)
until 16 sensors are placed, never closer than 3 hops to an existing one. Flow sensors are the two pump discharges, the three tank connections and the three
transfer mains that carry the most flow. The placement sees only fault-free-vs-leak hydraulics, never a test split.
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import networkx as nx
import numpy as np

from . import config as K, network as N

N_PRESSURE = 16
LEAK_SEVERITY = 0.5
LEAK_START = 36 * 3600
MAX_DEAD_END = 4   # at most 4 of the 16 sensors on dead-end spurs (they see leaks best but are not representative)
MIN_HOPS = 3   # sensors are spread out: no two pressure sensors closer than 3 hops


def _leak_drop(pipe: str) -> list[float]:
    from .sim import hydraulic_events, hydraulic_run, nominal, severity_params
    run = hydraulic_run(hydraulic_events("abrupt_leak", pipe, LEAK_START, severity_params("abrupt_leak", LEAK_SEVERITY)))
    nom = nominal()
    d3 = slice(2 * K.STEPS_PER_DAY, K.N_SAMPLES)
    return [float(np.mean(run["pressure"][j][d3] - nom["pressure"][j][d3])) for j in N.junctions()]


def sensitivity(workers: int = 8) -> tuple[list[str], np.ndarray]:
    pipes = N.leak_pipes()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(_leak_drop, pipes, chunksize=4))
    return pipes, np.array(rows)          # (leaks, junctions)


def greedy(S: np.ndarray, k: int = N_PRESSURE) -> list[int]:
    L, J = S.shape
    chosen: list[int] = []
    juncs = N.junctions()
    sp = dict(nx.all_pairs_shortest_path_length(N.graph()))
    hops = [[sp[a][b] for b in juncs] for a in juncs]
    dead = [N.graph().degree(a) == 1 for a in juncs]
    iu = np.triu_indices(L, 1)

    def objective(sel):
        sub = np.abs(S[:, sel])
        cover = np.minimum(sub.max(1), 2.0).mean()
        diff = S[:, sel][iu[0]] - S[:, sel][iu[1]]
        res = np.minimum(np.linalg.norm(diff, axis=1), 1.0).mean()
        return cover + res

    for _ in range(k):
        n_dead = sum(dead[c] for c in chosen)
        ok = [j for j in range(J) if j not in chosen and all(hops[j][c] >= MIN_HOPS for c in chosen)
              and not (dead[j] and n_dead >= MAX_DEAD_END)]
        chosen.append(max(ok, key=lambda j: objective(chosen + [j])))
    return chosen


def main() -> dict:
    from .sim import nominal
    pipes, S = sensitivity()
    juncs = N.junctions()
    chosen = sorted(greedy(S))
    topo = {n["id"]: n for n in N.topology()["nodes"]}
    pressure = [{"id": f"PS{i + 1:02d}", "node": juncs[j], "type": "pressure", "unit": K.PRESSURE_UNIT,
                 "zone": topo[juncs[j]]["zone"], "x": topo[juncs[j]]["x"], "y": topo[juncs[j]]["y"]}
                for i, j in enumerate(chosen)]
    links = {l["id"]: l for l in N.topology()["links"]}
    nom = nominal()
    transfer = sorted((l for l in links.values() if l["role"] == "transfer"),
                      key=lambda l: -float(np.mean(np.abs(nom["flow"][l["id"]]))))[:3]
    picks = ([(p, "pump_discharge") for p in N.pumps()] + [(p, "tank_connection") for p in N.tank_pipes()]
             + [(l["id"], "transfer_main") for l in sorted(transfer, key=lambda l: l["id"])])
    flow = []
    for i, (lid, role) in enumerate(picks):
        l = links[lid]
        a, b = topo[l["from"]], topo[l["to"]]
        flow.append({"id": f"FS{i + 1:02d}", "link": lid, "type": "flow", "role": role, "unit": K.FLOW_UNIT,
                     "zone": l["zone"], "x": round((a["x"] + b["x"]) / 2, 1), "y": round((a["y"] + b["y"]) / 2, 1)})
    cfg = {"model_id": K.MODEL_ID, "pressure": pressure, "flow": flow,
           "method": "greedy leak-sensitivity coverage + resolution (aquascope.city.placement)",
           "leak_candidates": len(pipes), "pressure_unit": K.PRESSURE_UNIT, "flow_unit": K.FLOW_UNIT,
           "flow_sign": "positive = from the link's 'from' node to its 'to' node"}
    K.CITY_SENSORS.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    N.sensors.cache_clear()
    return cfg


if __name__ == "__main__":
    c = main()
    print(len(c["pressure"]), "pressure sensors at", [s["node"] for s in c["pressure"]])
    print(len(c["flow"]), "flow sensors on", [s["link"] for s in c["flow"]])
