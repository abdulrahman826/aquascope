"""AquaScope City topology, graph and sensor configuration, read from the committed INP (the single source of truth)."""
from __future__ import annotations

import json
from functools import lru_cache

import networkx as nx

from . import config as K


def _sections(path) -> dict[str, list[list[str]]]:
    out, cur = {}, None
    for line in open(path, encoding="utf-8"):
        line = line.split(";")[0].strip()
        if not line:
            continue
        if line.startswith("["):
            cur = line.strip("[]").upper()
            out.setdefault(cur, [])
        elif cur:
            out[cur].append(line.split())
    return out


@lru_cache(maxsize=1)
def topology() -> dict:
    s = _sections(K.CITY_INP)
    coords = {r[0]: (float(r[1]), float(r[2])) for r in s["COORDINATES"]}
    nodes = []
    for r in s["JUNCTIONS"]:
        nodes.append({"id": r[0], "kind": "junction", "elevation_m": float(r[1]), "base_demand_cmh": float(r[2]),
                      "pattern": r[3] if len(r) > 3 else None})
    for r in s["RESERVOIRS"]:
        nodes.append({"id": r[0], "kind": "reservoir", "elevation_m": float(r[1])})
    for r in s["TANKS"]:
        nodes.append({"id": r[0], "kind": "tank", "elevation_m": float(r[1]), "min_level_m": float(r[3]),
                      "max_level_m": float(r[4]), "diameter_m": float(r[5])})
    for n in nodes:
        n["x"], n["y"] = coords[n["id"]]
    links = [{"id": r[0], "kind": "pipe", "from": r[1], "to": r[2], "length_m": float(r[3]), "diameter_mm": float(r[4]),
              "roughness_hw": float(r[5])} for r in s["PIPES"]]
    links += [{"id": r[0], "kind": "pump", "from": r[1], "to": r[2], "length_m": None, "diameter_mm": None,
               "roughness_hw": None} for r in s["PUMPS"]]
    tags = {(r[0].upper(), r[1]): r[2] for r in s.get("TAGS", [])}
    byid = {n["id"]: n for n in nodes}
    for n in nodes:
        n["zone"] = tags[("NODE", n["id"])]
    for l in links:
        l["role"] = tags[("LINK", l["id"])]
        l["zone"] = byid[l["to"] if l["from"].startswith("R") else l["from"]]["zone"]
    return {"model_id": K.MODEL_ID, "nodes": nodes, "links": links,
            "units": {"pressure": K.PRESSURE_UNIT, "flow": K.FLOW_UNIT, "length": "m", "elevation": "m",
                      "diameter": "mm", "demand": "m3/h"}}


@lru_cache(maxsize=1)
def graph() -> nx.Graph:
    """Undirected topology graph; edge attribute `id` is the link id, nodes carry `kind`."""
    g = nx.Graph()
    for n in topology()["nodes"]:
        g.add_node(n["id"], kind=n["kind"])
    for l in topology()["links"]:
        g.add_edge(l["from"], l["to"], id=l["id"], kind=l["kind"], weight=l["length_m"] or 1.0)
    return g


def junctions() -> list[str]:
    return [n["id"] for n in topology()["nodes"] if n["kind"] == "junction"]


def pipes() -> list[str]:
    return [l["id"] for l in topology()["links"] if l["kind"] == "pipe"]


def leak_pipes() -> list[str]:
    """Pipes a leak can be placed on: every distribution pipe (the three tank connection pipes are excluded because
    EPyT-Flow splits a pipe at its midpoint, which on a tank riser would not be a distribution leak)."""
    return [l["id"] for l in topology()["links"] if l["kind"] == "pipe" and l["role"] != "tank_connection"]


def pumps() -> list[str]:
    return [l["id"] for l in topology()["links"] if l["kind"] == "pump"]


def tank_pipes() -> list[str]:
    return [l["id"] for l in topology()["links"] if l["role"] == "tank_connection"]


def link_ends() -> dict[str, tuple[str, str]]:
    return {l["id"]: (l["from"], l["to"]) for l in topology()["links"]}


def zones() -> list[str]:
    return sorted({n["zone"] for n in topology()["nodes"] if n["kind"] == "junction"})


def zone_junctions(zone: str) -> list[str]:
    return [n["id"] for n in topology()["nodes"] if n["kind"] == "junction" and n["zone"] == zone]


@lru_cache(maxsize=1)
def sensors() -> dict:
    """Sensor configuration (Core owns it; the dashboard reads it from the API). Created by tools/place_sensors."""
    if not K.CITY_SENSORS.exists():
        raise FileNotFoundError(f"{K.CITY_SENSORS} missing; run `python -m aquascope.city.placement`")
    return json.loads(K.CITY_SENSORS.read_text(encoding="utf-8"))


def pressure_sensors() -> list[dict]:
    return sensors()["pressure"]


def flow_sensors() -> list[dict]:
    return sensors()["flow"]


def sensors_by_id() -> dict:
    cfg = sensors()
    return {s["id"]: s for s in cfg["pressure"] + cfg["flow"]}


def sensor_ids() -> list[str]:
    return [s["id"] for s in pressure_sensors()] + [s["id"] for s in flow_sensors()]


def hop_distance_pipes(a: str, b: str) -> int:
    """Network distance between two pipes in hops: the smallest hop count between any endpoint of `a` and any endpoint
    of `b` (0 if they share a junction or are the same pipe). A pipe is mapped to the two junctions it connects."""
    ends = link_ends()
    g = graph()
    return min(nx.shortest_path_length(g, u, v) for u in ends[a] for v in ends[b])


def hop_distance_nodes(a: str, b: str) -> int:
    return nx.shortest_path_length(graph(), a, b)


def summary() -> dict:
    t = topology()
    kinds = lambda seq, k: sum(1 for x in seq if x["kind"] == k)
    g = graph()
    return {
        "model_id": K.MODEL_ID, "inp": K.CITY_INP.name,
        "counts": {"junctions": kinds(t["nodes"], "junction"), "reservoirs": kinds(t["nodes"], "reservoir"),
                   "tanks": kinds(t["nodes"], "tank"), "pumps": kinds(t["links"], "pump"),
                   "pipes": kinds(t["links"], "pipe"), "valves": 0, "other_links": 0,
                   "total_nodes": len(t["nodes"]), "total_links": len(t["links"])},
        "zones": {z: len(zone_junctions(z)) for z in zones()},
        "connected": nx.is_connected(g), "independent_loops": g.number_of_edges() - g.number_of_nodes() + 1,
        "elevation_m": [min(n["elevation_m"] for n in t["nodes"] if n["kind"] == "junction"),
                        max(n["elevation_m"] for n in t["nodes"] if n["kind"] == "junction")],
        "units": t["units"],
    }


def write_summary() -> dict:
    """Machine-readable network + hydraulic validation summary (AquaCity.summary.json)."""
    import json
    import numpy as np
    from .sim import nominal
    s = summary()
    r = nominal()
    P = np.array(list(r["pressure"].values()))
    s["hydraulics_fault_free_72h"] = {
        "pressure_m": {"min": round(float(P.min()), 2), "mean": round(float(P.mean()), 2), "max": round(float(P.max()), 2)},
        "pump_flow_ls_mean": {p: round(float(r["flow"][p].mean()), 1) for p in pumps()},
        "converged": bool(np.isfinite(P).all()), "pressure_definition": "gauge pressure = hydraulic head - elevation, metres of water",
    }
    K.CITY_SUMMARY.write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s


if __name__ == "__main__":
    print(write_summary())
