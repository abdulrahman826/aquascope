"""Deterministic generator of the AquaScope City INP (model id aquascope-city-v1).

Native SI units (flow CMH -> pressure and head in metres, length m, diameter mm), so there is no psi/m ambiguity.
Run `python -m aquascope.city.build_network` to (re)write data/networks/AquaCity.inp; the file is committed and is the
single source of truth afterwards (the generator is documentation of how it was made, not loaded at run time).
Tank elevations are tuned once from a fault-free run so that the tanks cycle inside their level limits.
"""
from __future__ import annotations

import math
from pathlib import Path

import networkx as nx
import numpy as np

SEED = 20261218
SPACING = 350.0
# zone: (origin x, origin y, cols, rows, demand pattern, HW roughness centre, spur count)
ZONES = {
    "A": (0.0, 1500.0, 5, 4, "RES", 110, 3),
    "B": (2300.0, 1500.0, 5, 4, "MIX", 125, 3),
    "C": (1150.0, 0.0, 6, 4, "COM", 95, 4),
}
OUT = Path(__file__).resolve().parents[2] / "data" / "networks" / "AquaCity.inp"

# hourly demand multipliers (24 values, mean ~1.0)
PATTERNS = {
    "RES": [0.55, 0.45, 0.40, 0.40, 0.55, 0.90, 1.45, 1.70, 1.35, 1.05, 0.95, 0.95,
            1.00, 0.95, 0.90, 0.95, 1.10, 1.35, 1.55, 1.45, 1.20, 0.95, 0.75, 0.62],
    "COM": [0.50, 0.45, 0.45, 0.45, 0.50, 0.65, 0.95, 1.25, 1.45, 1.55, 1.55, 1.50,
            1.45, 1.45, 1.40, 1.35, 1.25, 1.05, 0.85, 0.75, 0.70, 0.62, 0.55, 0.52],
    "MIX": [0.52, 0.45, 0.42, 0.42, 0.52, 0.78, 1.20, 1.48, 1.40, 1.30, 1.25, 1.22,
            1.22, 1.20, 1.15, 1.15, 1.18, 1.20, 1.20, 1.10, 0.95, 0.80, 0.65, 0.57],
}
for _k, _v in PATTERNS.items():
    _m = sum(_v) / 24.0
    PATTERNS[_k] = [round(x / _m, 4) for x in _v]


def _terrain(x: float, y: float, rng) -> float:
    return 38.0 + 0.0055 * x + 7.0 * math.sin(y / 650.0) + 3.0 * math.sin(x / 900.0 + 1.0) + rng.uniform(-1.5, 1.5)


def build(tank_elev=(86.0, 84.0, 82.0)) -> tuple[str, dict]:
    rng = np.random.default_rng(SEED)
    nodes: dict[str, dict] = {}
    pipes: list[dict] = []
    order = 0

    def add_junction(zone, x, y, spur=False):
        nonlocal order
        order += 1
        nid = f"J{order:02d}"
        base = float(np.clip(rng.lognormal(math.log(4.5), 0.45), 1.2, 14.0))
        if spur:
            base *= 0.55
        if zone == "C":
            base *= 1.25
        nodes[nid] = {"id": nid, "zone": zone, "x": round(x, 1), "y": round(y, 1), "elev": round(_terrain(x, y, rng), 1),
                      "demand": round(base, 2), "pattern": ZONES[zone][4], "spur": spur}
        return nid

    grids: dict[str, dict[tuple[int, int], str]] = {}
    for z, (ox, oy, cols, rows, *_r) in ZONES.items():
        grids[z] = {}
        for r in range(rows):
            for c in range(cols):
                grids[z][(r, c)] = add_junction(z, ox + c * SPACING + rng.uniform(-40, 40), oy + r * SPACING + rng.uniform(-40, 40))

    def add_pipe(a, b, d, c_hw, role):
        na, nb = nodes[a], nodes[b]
        length = round(math.hypot(na["x"] - nb["x"], na["y"] - nb["y"]) * 1.12 + 5.0, 1)
        pipes.append({"a": a, "b": b, "len": length, "d": d, "c": c_hw, "role": role})

    g = nx.Graph()
    for z, (ox, oy, cols, rows, pat, c0, nsp) in ZONES.items():
        grid = grids[z]
        edges = [((r, c), (r, c + 1)) for r in range(rows) for c in range(cols - 1)] + \
                [((r, c), (r + 1, c)) for r in range(rows - 1) for c in range(cols)]
        order_e = rng.permutation(len(edges))
        keep = set(range(len(edges)))
        zg = nx.Graph(); zg.add_nodes_from(grid)
        zg.add_edges_from(edges)
        n_drop = int(0.14 * len(edges))
        dropped = 0
        for i in order_e:
            if dropped >= n_drop:
                break
            u, v = edges[i]
            if zg.degree(u) <= 2 or zg.degree(v) <= 2:
                continue
            zg.remove_edge(u, v)
            if nx.is_connected(zg):
                keep.discard(i); dropped += 1
            else:
                zg.add_edge(u, v)
        for i in sorted(keep):
            (r1, c1), (r2, c2) = edges[i]
            spine = (r1 == r2 == rows // 2) or (c1 == c2 == cols // 2)
            add_pipe(grid[(r1, c1)], grid[(r2, c2)], 400 if spine else 200, int(np.clip(rng.normal(c0, 6), 80, 140)),
                     "main" if spine else "distribution")
        # dead-end spurs hanging off boundary junctions
        boundary = [(r, c) for (r, c) in grid if r in (0, rows - 1) or c in (0, cols - 1)]
        for s in rng.choice(len(boundary), size=nsp, replace=False):
            r, c = boundary[int(s)]
            host = nodes[grid[(r, c)]]
            ang = rng.uniform(0, 2 * math.pi)
            sx, sy = host["x"] + 260 * math.cos(ang), host["y"] + 260 * math.sin(ang)
            sid = add_junction(z, sx, sy, spur=True)
            add_pipe(grid[(r, c)], sid, 100, int(np.clip(rng.normal(c0, 6), 80, 140)), "spur")

    # inter-zone transfer mains (closed ring A-B-C)
    A, B, C = grids["A"], grids["B"], grids["C"]
    for (u, v) in [(A[(1, 4)], B[(1, 0)]), (A[(2, 4)], B[(2, 0)]), (A[(0, 1)], C[(3, 1)]), (A[(0, 3)], C[(3, 3)]),
                   (B[(0, 1)], C[(3, 4)]), (B[(0, 3)], C[(3, 5)])]:
        add_pipe(u, v, 500, 130, "transfer")

    # sources: reservoirs R1 (west of A), R2 (south-west of C), pumps PU1/PU2 into the zone corners
    ra = grids["A"][(2, 0)]; rc = grids["C"][(2, 0)]   # pumps feed the west end of each zone spine
    res = {"R1": {"x": -700.0, "y": nodes[ra]["y"], "head": 26.0, "to": ra, "pump": "PU1"},
           "R2": {"x": 450.0, "y": -500.0, "head": 25.0, "to": rc, "pump": "PU2"}}
    # storage tanks on the high ground of each zone
    tank_at = {"T1": grids["B"][(3, 4)], "T2": grids["C"][(1, 5)], "T3": grids["A"][(3, 3)]}
    tanks = {}
    for (tid, host), el in zip(tank_at.items(), tank_elev):
        hx, hy = nodes[host]["x"], nodes[host]["y"]
        tanks[tid] = {"x": hx + 230.0, "y": hy + 120.0, "elev": el, "host": host}
    pipes_tank = [(t, v["host"]) for t, v in tanks.items()]

    L = ["[TITLE]", " AquaScope City - aquascope-city-v1 (synthetic 3-zone water distribution network)",
         " Units: CMH (flow), m (length, head, pressure), mm (diameter). Generated by aquascope.city.build_network", ""]
    L += ["[JUNCTIONS]", ";ID\tElev\tDemand\tPattern"]
    L += [f" {n['id']}\t{n['elev']}\t{n['demand']}\t{n['pattern']}" for n in nodes.values()]
    L += ["", "[RESERVOIRS]", ";ID\tHead\tPattern"] + [f" {k}\t{v['head']}\t" for k, v in res.items()]
    L += ["", "[TANKS]", ";ID\tElevation\tInitLevel\tMinLevel\tMaxLevel\tDiameter\tMinVol\tVolCurve"]
    L += [f" {k}\t{v['elev']}\t3.5\t0.5\t7.0\t18\t0\t" for k, v in tanks.items()]
    L += ["", "[PIPES]", ";ID\tNode1\tNode2\tLength\tDiameter\tRoughness\tMinorLoss\tStatus"]
    for i, p in enumerate(pipes, 1):
        p["id"] = f"P{i:03d}"
        L.append(f" {p['id']}\t{p['a']}\t{p['b']}\t{p['len']}\t{p['d']}\t{p['c']}\t0\tOpen")
    base = len(pipes)
    tank_pipes = {}
    for j, (t, host) in enumerate(pipes_tank, 1):
        pid = f"P{base + j:03d}"
        tank_pipes[t] = pid
        L.append(f" {pid}\t{t}\t{host}\t{round(math.hypot(tanks[t]['x'] - nodes[host]['x'], tanks[t]['y'] - nodes[host]['y']) * 1.1 + 5, 1)}\t300\t125\t0\tOpen")
    L += ["", "[PUMPS]", ";ID\tNode1\tNode2\tParameters"]
    for k, v in res.items():
        L.append(f" {v['pump']}\t{k}\t{v['to']}\tHEAD CURVE_{v['pump']}")
    L += ["", "[CURVES]", ";ID\tX-Value\tY-Value"]
    for k in res.values():
        L += [f" CURVE_{k['pump']}\t0\t85", f" CURVE_{k['pump']}\t220\t72", f" CURVE_{k['pump']}\t440\t50"]
    L += ["", "[PATTERNS]", ";ID\tMultipliers"]
    for name, vals in PATTERNS.items():
        for i in range(0, 24, 6):
            L.append(f" {name}\t" + "\t".join(str(x) for x in vals[i:i + 6]))
    L += ["", "[OPTIONS]", " Units\tCMH", " Headloss\tH-W", " Specific Gravity\t1.0", " Viscosity\t1.0", " Trials\t100",
          " Accuracy\t0.0001", " Unbalanced\tContinue 10", " Pattern\tNone", " Demand Multiplier\t1.0", " Emitter Exponent\t0.5",
          " Quality\tNone mg/L", " Tolerance\t0.01", "", "[TIMES]", " Duration\t72:00", " Hydraulic Timestep\t0:15",
          " Quality Timestep\t0:05", " Pattern Timestep\t1:00", " Pattern Start\t0:00", " Report Timestep\t0:15",
          " Report Start\t0:00", " Start ClockTime\t12 am", " Statistic\tNone", "",
          "[REPORT]", " Status\tNo", " Summary\tNo", "", "[COORDINATES]", ";Node\tX\tY"]
    L += [f" {n['id']}\t{n['x']}\t{n['y']}" for n in nodes.values()]
    L += [f" {k}\t{v['x']}\t{v['y']}" for k, v in {**res, **tanks}.items()]
    L += ["", "[TAGS]", ";Object	ID	Tag"]
    L += [f" NODE	{n['id']}	{n['zone']}" for n in nodes.values()]
    zone_of = {n["id"]: n["zone"] for n in nodes.values()}
    L += [f" NODE	{k}	{zone_of[v['to']]}" for k, v in res.items()]
    L += [f" NODE	{k}	{zone_of[v['host']]}" for k, v in tanks.items()]
    L += [f" LINK	{p['id']}	{p['role']}" for p in pipes]
    L += [f" LINK	{pid}	tank_connection" for pid in tank_pipes.values()]
    L += [f" LINK	{v['pump']}	pump" for v in res.values()]
    L += ["", "[END]", ""]
    meta = {"nodes": nodes, "pipes": pipes, "reservoirs": res, "tanks": tanks, "tank_pipes": tank_pipes}
    return "\n".join(L), meta


def tune_tanks() -> tuple[float, ...]:
    """Place each tank so that its level floats about the middle of its range under the fault-free run."""
    from epyt_flow.data.networks import load_inp
    from epyt_flow.simulation import ScenarioSimulator
    el = [88.0, 86.0, 84.0]
    for _ in range(3):
        OUT.write_text(build(tuple(el))[0], encoding="utf-8")
        with ScenarioSimulator(scenario_config=load_inp(str(OUT), flow_units_id=8)) as sim:
            sim.set_general_parameters(simulation_duration=72 * 3600, hydraulic_time_step=900, reporting_time_step=900)
            _, meta = build(tuple(el))
            sim.set_pressure_sensors([meta["tanks"][t]["host"] for t in ("T1", "T2", "T3")])
            res = sim.run_simulation()
            p = np.asarray(res.get_data_pressures(), dtype=float)
        hgl = [float(np.median(p[96:, i]) + _elev(meta, meta["tanks"][t]["host"])) for i, t in enumerate(("T1", "T2", "T3"))]
        el = [round(h - 3.5, 1) for h in hgl]
    return tuple(el)


def _elev(meta, nid):
    return meta["nodes"][nid]["elev"]


if __name__ == "__main__":
    el = tune_tanks()
    text, meta = build(el)
    OUT.write_text(text, encoding="utf-8")
    print("tank elevations", el, "junctions", len(meta["nodes"]), "pipes", len(meta["pipes"]) + 3, "->", OUT)
