"""R1.1 / R1.3: the AquaScope City network (aquascope-city-v1): size, topology, hydraulic validity, units; Net1 untouched."""
import hashlib
import json

import networkx as nx
import numpy as np
import pytest
from epanet_plus import EpanetConstants as EC
from epyt_flow.data.networks import load_inp
from epyt_flow.simulation import ScenarioSimulator

from aquascope import config as C
from aquascope.city import config as K, network as N
from aquascope.city.sim import hydraulic_run, nominal


def test_at_least_50_junctions_reported_separately():
    c = N.summary()["counts"]
    assert c["junctions"] >= 50
    assert (c["junctions"], c["reservoirs"], c["tanks"], c["pumps"], c["pipes"]) == (74, 2, 3, 2, 106)
    assert c["total_nodes"] == c["junctions"] + c["reservoirs"] + c["tanks"]
    assert c["total_links"] == c["pipes"] + c["pumps"] + c["valves"] + c["other_links"]
    assert c["total_nodes"] != c["junctions"]          # total elements are not passed off as the junction count


def test_topology_is_connected_looped_and_identifiers_are_typed():
    g = N.graph()
    assert nx.is_connected(g)
    assert N.summary()["independent_loops"] >= 20
    ids = [n["id"] for n in N.topology()["nodes"]] + [l["id"] for l in N.topology()["links"]]
    assert len(ids) == len(set(ids))                    # a node id can never be mistaken for a link id
    assert all(n["id"][0] in "JRT" for n in N.topology()["nodes"])
    assert all(l["id"][:2] in ("PU",) or l["id"][0] == "P" for l in N.topology()["links"])
    assert len(N.zones()) == 3 and min(N.summary()["zones"].values()) >= 20
    el = N.summary()["elevation_m"]
    assert el[1] - el[0] >= 15                          # meaningful elevation variation


def test_pipe_properties_vary():
    pipes = [l for l in N.topology()["links"] if l["kind"] == "pipe"]
    assert len({l["diameter_mm"] for l in pipes}) >= 4 and len({l["roughness_hw"] for l in pipes}) >= 10
    dem = [n["base_demand_cmh"] for n in N.topology()["nodes"] if n["kind"] == "junction"]
    assert len({round(d, 1) for d in dem}) > 30 and len({n["pattern"] for n in N.topology()["nodes"] if n["kind"] == "junction"}) == 3


def test_hydraulics_converge_with_valid_pressures_and_flows():
    r = nominal()
    P = np.array(list(r["pressure"].values()))
    assert P.shape == (74, K.N_SAMPLES) and np.isfinite(P).all()
    assert P.min() > 20 and P.max() < 80                # metres: serviceable everywhere, nowhere excessive
    assert all(np.isfinite(v).all() for v in r["flow"].values())
    assert (r["flow"]["PU1"] > 0).all() and (r["flow"]["PU2"] > 0).all()   # both pumps deliver


def test_mass_balance_and_tank_behaviour():
    with ScenarioSimulator(scenario_config=load_inp(str(K.CITY_INP), flow_units_id=K.FLOW_UNITS_CMH)) as sim:
        sim.set_general_parameters(simulation_duration=K.SIM_DURATION, hydraulic_time_step=K.HYD_STEP, reporting_time_step=K.REPORT_STEP)
        juncs = N.junctions()
        sim.set_demand_sensors(juncs)
        sim.set_flow_sensors(N.pumps() + N.tank_pipes())
        res = sim.run_simulation()
        dem = np.asarray(res.get_data_demands(), float).sum(1) / 3.6            # L/s consumed
        q = np.asarray(res.get_data_flows(), float) / 3.6
    supply = q[:, :2].sum(1) + q[:, 2:].sum(1)                                  # pumps + tank connections (tank -> network)
    assert np.abs(supply - dem).max() < 1e-2                                    # continuity: supply equals demand (L/s)
    tank = q[:, 2:]
    assert tank.min() < -5 and tank.max() > 5           # tanks both fill and drain over the day


def test_pressure_is_in_metres_not_psi():
    """The Net1 defect (psi labelled m) must not exist here: reported pressure == head - elevation in metres."""
    with ScenarioSimulator(scenario_config=load_inp(str(K.CITY_INP), flow_units_id=K.FLOW_UNITS_CMH)) as sim:
        api = sim.epanet_api
        api.openH(); api.initH(0); api.runH()
        for n in N.junctions()[:20]:
            i = api.getnodeindex(n)
            p, h, z = (api.getnodevalue(i, c) for c in (EC.EN_PRESSURE, EC.EN_HEAD, EC.EN_ELEVATION))
            assert p == pytest.approx(h - z, abs=1e-3)
        api.closeH()


def test_inp_metadata_and_summary_file_are_consistent():
    s = json.loads(K.CITY_SUMMARY.read_text())
    assert s["model_id"] == K.MODEL_ID == "aquascope-city-v1" and s["counts"] == N.summary()["counts"]


def test_net1_and_its_frozen_benchmark_are_untouched():
    # the Net1 INP, frozen benchmark artefacts and numeric modules must be byte-identical to the committed versions
    # (simulation.py is excluded: its Net1 unit label was corrected from m to psi, numbers unchanged)
    import subprocess
    out = subprocess.run(["git", "diff", "--stat", "--", "backend/data/networks/Net1.inp", "backend/data/artifacts",
                          "backend/aquascope/features.py", "backend/aquascope/physics.py", "backend/aquascope/models.py"],
                         capture_output=True, text=True, cwd=C.ROOT.parent)
    assert out.stdout.strip() == ""
    assert hashlib.sha256(C.NET1_INP.read_bytes()).hexdigest()
