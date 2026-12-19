"""Scenario generation on AquaScope City (EPANET through EPyT-Flow): four fault families.

Hydraulic faults (leak, pump, demand) are injected into the EPANET model, so the simulator computes their effect.
Sensor faults are *measurement-layer* faults: they corrupt the observation of a sensor and never touch the hydraulic
state, which is kept separately as `hidden_state` (the truth the investigation module samples). Missing readings stay
missing (NaN in memory, null in JSON); nothing is ever imputed.
"""
from __future__ import annotations

import hashlib
import json
import time
from functools import lru_cache
from typing import Literal, Optional

import numpy as np
from epyt_flow.data.networks import load_inp
from epyt_flow.simulation import ScenarioSimulator
from epyt_flow.simulation.events import AbruptLeakage, IncipientLeakage, PumpSpeedEvent, PumpStateEvent
from pydantic import BaseModel, Field, field_validator, model_validator

from aquascope.simulation import (HYD_CORRECTED, DemandSurgeEvent, SimulationError, _mismatch_uncertainty,
                                  hydraulic_model, leak_event, using_hydraulic_model)

from . import config as K, network as N

N_SAMPLES = K.N_SAMPLES
EventClass = Literal[tuple(K.CLASSES)]
PUMP_ON_FLOW_LS = 1.0


# ---------------------------------------------------------------- specification
class ScenarioSpec(BaseModel):
    event_class: EventClass = "normal"
    seed: int = Field(0, ge=0, le=2**31 - 1)
    severity: float = Field(0.5, ge=0.0, le=1.0)
    mismatch: float = Field(0.05, ge=0.0, le=0.3)
    pressure_noise: float = Field(K.DEFAULT_PRESSURE_NOISE_M, ge=0.0, le=2.0)
    location: Optional[str] = None
    start_time: Optional[int] = Field(None, ge=K.EVENT_START_MIN, le=K.EVENT_START_MAX)
    duration_s: Optional[int] = Field(None, ge=K.REPORT_STEP, le=K.SIM_DURATION)   # None = persists to the end

    @field_validator("start_time", "duration_s")
    @classmethod
    def _aligned(cls, v):
        if v is not None and v % K.REPORT_STEP:
            raise ValueError(f"must be a multiple of {K.REPORT_STEP} s")
        return v

    @model_validator(mode="after")
    def _check_location(self):
        valid = valid_locations(self.event_class)
        if self.location is not None and self.location not in valid:
            raise ValueError(f"location '{self.location}' invalid for {self.event_class}; expected one of {valid}")
        return self


def valid_locations(event_class: str) -> list[str]:
    if event_class in K.LEAK_CLASSES:
        return N.leak_pipes()
    if event_class in K.SENSOR_CLASSES:
        return N.sensor_ids()
    if event_class in K.PUMP_CLASSES:
        return N.pumps()
    if event_class in ("demand_increase", "demand_decrease"):
        return N.zones()
    if event_class == "demand_local":
        return N.junctions()
    return []


def resolve(spec: ScenarioSpec) -> ScenarioSpec:
    rng = np.random.default_rng([spec.seed, 7])
    locs = valid_locations(spec.event_class)
    loc = spec.location or (str(rng.choice(locs)) if locs else None)
    n_slots = (K.EVENT_START_MAX - K.EVENT_START_MIN) // K.REPORT_STEP
    start = spec.start_time or (K.EVENT_START_MIN + int(rng.integers(0, n_slots + 1)) * K.REPORT_STEP)
    if spec.event_class == "normal":
        loc, start = None, None
    return spec.model_copy(update={"location": loc, "start_time": start})


def severity_params(event_class: str, s: float) -> dict:
    """Physical magnitude for a severity in [0, 1]."""
    return {
        "normal": {},
        "abrupt_leak": {"diameter_m": 0.014 + 0.016 * s},
        "incipient_leak": {"diameter_m": 0.014 + 0.016 * s, "ramp_hours": 18 - 8 * s},
        "sensor_bias": {"shift_m": 1.0 + 3.0 * s, "shift_rel": 0.05 + 0.15 * s},
        "sensor_drift": {"drift_m_per_day": 2.0 + 4.0 * s, "drift_rel_per_day": 0.05 + 0.15 * s},
        "sensor_stuck": {},
        "sensor_dropout": {"missing_fraction": round(0.4 + 0.6 * s, 3)},
        "pump_outage": {"speed": 0.0},
        "pump_degraded": {"speed": 0.92 - 0.27 * s},
        "demand_increase": {"multiplier": 1.25 + 0.55 * s},
        "demand_decrease": {"multiplier": 0.70 - 0.35 * s},
        "demand_local": {"extra_demand_L_s": 3.0 + 9.0 * s},
    }[event_class]


# ---------------------------------------------------------------- hydraulic engine
@lru_cache(maxsize=1)
def _base_config():
    if not K.CITY_INP.exists():
        raise SimulationError(f"Network file missing: {K.CITY_INP}")
    return load_inp(str(K.CITY_INP), flow_units_id=K.FLOW_UNITS_CMH)


def all_links() -> list[str]:
    return [l["id"] for l in N.topology()["links"]]


def add_events(sim, events: list, mismatch: float, seed: int) -> None:
    """Same order as aquascope.simulation.add_events_with_mismatch (non-leak events, then the model mismatch on the
    unsplit network, then the leaks that split their pipe), with pump state events routed as actuator events too."""
    leaks = [e for e in events if isinstance(e, (AbruptLeakage, IncipientLeakage))]
    for ev in events:
        if isinstance(ev, (PumpSpeedEvent, PumpStateEvent)):
            sim.add_actuator_event(ev)
        elif ev not in leaks:
            sim.add_system_event(ev)
    if mismatch > 0:
        if hydraulic_model() == HYD_CORRECTED:
            _mismatch_uncertainty(mismatch, seed).apply(sim.epanet_api)
        else:
            sim.set_model_uncertainty(_mismatch_uncertainty(mismatch, seed))
    for ev in leaks:
        sim.add_leakage(ev)


def hydraulic_run(system_events: list = (), mismatch: float = 0.0, mismatch_seed: int = 0) -> dict:
    """Clean full-network state: pressure at every junction (m), flow in every link and pump (L/s, + = from -> to)."""
    try:
        with ScenarioSimulator(scenario_config=_base_config()) as sim:
            sim.set_general_parameters(simulation_duration=K.SIM_DURATION, hydraulic_time_step=K.HYD_STEP,
                                       reporting_time_step=K.REPORT_STEP)
            add_events(sim, list(system_events), mismatch, mismatch_seed)
            leak_nodes = [n for n in sim.epanet_api.get_all_nodes_id() if n.startswith("leak_node_")]
            extra_links = [l for l in sim.epanet_api.get_all_links_id() if l.startswith("leak_pipe_")]
            juncs = N.junctions()
            sim.set_pressure_sensors(juncs)
            sim.set_flow_sensors(all_links() + extra_links)
            if leak_nodes:
                sim.set_demand_sensors(leak_nodes)
            res = sim.run_simulation()
            p = np.asarray(res.get_data_pressures(), dtype=float)[:N_SAMPLES]
            f = np.asarray(res.get_data_flows(), dtype=float)[:N_SAMPLES] / 3.6          # m3/h -> L/s
            t = np.asarray(res.sensor_readings_time, dtype=int)[:N_SAMPLES]
            leak = (np.asarray(res.get_data_demands(), dtype=float)[:N_SAMPLES] / 3.6).sum(axis=1) if leak_nodes else None
    except Exception as e:
        raise SimulationError(f"EPANET simulation failed: {type(e).__name__}: {e}") from e
    if not np.isfinite(p).all() or not np.isfinite(f).all() or (leak is not None and not np.isfinite(leak).all()):
        raise SimulationError("EPANET returned non-finite values")
    links = all_links() + extra_links
    return {"time": t, "pressure": {n: p[:, i] for i, n in enumerate(juncs)},
            "flow": {l: f[:, i] for i, l in enumerate(links)}, "leak_flow": leak}


def _base_demand_cmh(node: str) -> float:
    return {n["id"]: n["base_demand_cmh"] for n in N.topology()["nodes"] if n["kind"] == "junction"}[node]


def hydraulic_events(event_class: str, location: str, start: int, params: dict, duration: Optional[int] = None) -> list:
    end = K.SIM_DURATION if duration is None else min(start + duration, K.SIM_DURATION)
    if event_class == "abrupt_leak":
        return [leak_event("abrupt", link_id=location, diameter=float(params["diameter_m"]), start_time=start, end_time=end)]
    if event_class == "incipient_leak":
        peak = min(start + int(params["ramp_hours"] * 3600), end - K.REPORT_STEP)
        return [leak_event("incipient", link_id=location, diameter=float(params["diameter_m"]), start_time=start,
                           end_time=end, peak_time=peak)]
    if event_class in K.PUMP_CLASSES:
        if event_class == "pump_outage":     # EPyT-Flow rejects speed 0: an outage is the pump closed
            ev = [PumpStateEvent(pump_state=0, pump_id=location, time=start)]
            if end < K.SIM_DURATION:
                ev.append(PumpStateEvent(pump_state=1, pump_id=location, time=end))
            return ev
        ev = [PumpSpeedEvent(pump_id=location, pump_speed=float(params["speed"]), time=start)]
        if end < K.SIM_DURATION:
            ev.append(PumpSpeedEvent(pump_id=location, pump_speed=1.0, time=end))
        return ev
    if event_class in ("demand_increase", "demand_decrease"):
        return [DemandSurgeEvent(node_id=n, multiplier=float(params["multiplier"]), start_time=start, end_time=end)
                for n in N.zone_junctions(location)]
    if event_class == "demand_local":
        base_ls = _base_demand_cmh(location) / 3.6
        mult = 1.0 + float(params["extra_demand_L_s"]) / max(base_ls, 1e-3)
        return [DemandSurgeEvent(node_id=location, multiplier=mult, start_time=start, end_time=end)]
    return []


@lru_cache(maxsize=1)
def nominal() -> dict:
    """The diagnostic digital twin: nominal model, no mismatch, no events."""
    return hydraulic_run([], 0.0)


@lru_cache(maxsize=4096)
def _hyp_cached(event_class: str, location: str, start: int, key: tuple, model: str) -> dict:
    with using_hydraulic_model(model):
        return hydraulic_run(hydraulic_events(event_class, location, start, dict(key)), 0.0)


def hypothesis_run(event_class: str, location: Optional[str], start: int, params: dict) -> dict:
    """Nominal model with one hypothesised hydraulic event injected (sensor faults and normal -> nominal)."""
    if event_class in K.SENSOR_CLASSES or event_class == "normal":
        return nominal()
    key = tuple(sorted((k, round(float(v), 6)) for k, v in params.items()))
    return _hyp_cached(event_class, location, int(start), key, hydraulic_model())


# ---------------------------------------------------------------- observation layer (sensor faults live here)
def observe(hyd: dict, spec: ScenarioSpec, params: dict, rng) -> tuple[dict, dict]:
    """Noisy sensor readings from the clean state, then the measurement-layer fault. Returns (telemetry, applied-fault
    record). NaN marks a missing reading."""
    t = hyd["time"]
    out = {"pressure": {}, "flow": {}}
    fault_on = (t >= spec.start_time) if spec.start_time is not None else np.zeros(len(t), bool)
    if spec.duration_s is not None and spec.start_time is not None:
        fault_on &= t < spec.start_time + spec.duration_s
    for s in N.pressure_sensors():
        clean = hyd["pressure"][s["node"]]
        out["pressure"][s["id"]] = clean + rng.normal(0.0, spec.pressure_noise, clean.shape) if spec.pressure_noise > 0 else clean.copy()
    for s in N.flow_sensors():
        clean = hyd["flow"][s["link"]]
        out["flow"][s["id"]] = clean * (1 + rng.normal(0.0, K.DEFAULT_FLOW_NOISE_REL, clean.shape))
    applied = {}
    if spec.event_class in K.SENSOR_CLASSES:
        kind = "pressure" if spec.location.startswith("PS") else "flow"
        x = out[kind][spec.location]
        sign = 1.0 if rng.random() < 0.5 else -1.0
        idx = np.flatnonzero(fault_on)
        if spec.event_class == "sensor_bias":
            x[idx] = x[idx] + (sign * params["shift_m"] if kind == "pressure" else sign * params["shift_rel"] * np.abs(x[idx]))
            applied = {"sign": sign}
        elif spec.event_class == "sensor_drift":
            days = (t[idx] - spec.start_time) / K.DAY
            x[idx] = x[idx] + (sign * params["drift_m_per_day"] * days if kind == "pressure"
                               else sign * params["drift_rel_per_day"] * days * np.abs(x[idx]))
            applied = {"sign": sign}
        elif spec.event_class == "sensor_stuck":
            if len(idx):
                x[idx] = x[max(idx[0] - 1, 0)]
        elif spec.event_class == "sensor_dropout":
            miss = rng.random(len(idx)) < params["missing_fraction"]
            x[idx[miss]] = np.nan
            applied = {"missing_samples": int(miss.sum())}
        out[kind][spec.location] = x
    return out, applied


def sensor_status(telemetry: dict) -> dict:
    """Operational status as the platform can derive it from the data alone (never from the hidden fault): 'no_data' if
    the latest reading is missing, 'stale' if the last 6 readings are identical, else 'ok'."""
    status = {}
    for kind in ("pressure", "flow"):
        for sid, x in telemetry[kind].items():
            x = np.asarray(x, float)
            last = x[-6:]
            status[sid] = ("no_data" if np.isnan(x[-1]) else "stale" if (len(last) == 6 and np.nanmax(last) == np.nanmin(last)
                           and not np.isnan(last).any() and last[0] != 0) else "ok")
    return status


def scenario_id(spec: ScenarioSpec) -> str:
    return hashlib.sha1(json.dumps([K.MODEL_ID, spec.model_dump()], sort_keys=True).encode()).hexdigest()[:10]


def run_scenario(spec: ScenarioSpec) -> dict:
    spec = resolve(spec)
    params = severity_params(spec.event_class, spec.severity)
    rng = np.random.default_rng([spec.seed, 11])
    t0 = time.perf_counter()
    hyd = hydraulic_run(hydraulic_events(spec.event_class, spec.location, spec.start_time, params, spec.duration_s)
                        if spec.event_class != "normal" and spec.event_class not in K.SENSOR_CLASSES else [],
                        spec.mismatch, mismatch_seed=spec.seed)
    tel, applied = observe(hyd, spec, params, rng)
    times = hyd["time"]
    tel_out = {"time": times, "pressure": tel["pressure"], "flow": tel["flow"]}
    active = np.zeros(len(times), dtype=int)
    if spec.start_time is not None:
        active[times >= spec.start_time] = 1
        if spec.duration_s is not None:
            active[times >= spec.start_time + spec.duration_s] = 0
    fam = K.CLASS_FAMILY[spec.event_class]
    sid = scenario_id(spec)
    return {
        "scenario_id": sid, "model_id": K.MODEL_ID, "seed": spec.seed, "network_id": K.MODEL_ID,
        "simulation_mode": K.SIMULATION_MODE, "spec": spec.model_dump(),
        "ground_truth": {"event_class": spec.event_class, "family": fam, "subtype": spec.event_class,
                         "location": spec.location, "start_time": spec.start_time, "duration_s": spec.duration_s,
                         "severity": spec.severity, "physical_parameters": params | applied,
                         "per_step_event_active": active.tolist()},
        "sensor_config": {"pressure": N.pressure_sensors(), "flow": N.flow_sensors(),
                          "pressure_noise_std_m": spec.pressure_noise, "flow_noise_rel": K.DEFAULT_FLOW_NOISE_REL,
                          "units": {"pressure": K.PRESSURE_UNIT, "flow": K.FLOW_UNIT}},
        "model_mismatch": {"level": spec.mismatch, "perturbed": ["pipe roughness", "base demand", "demand pattern"],
                           "distribution": "uniform relative", "seed": spec.seed},
        "telemetry": tel_out,
        "telemetry_ref": f"city/scenarios/{sid}/telemetry",
        "hidden_state": {"pressure": hyd["pressure"], "flow": hyd["flow"], "leak_flow_L_s": hyd["leak_flow"],
                         "hydraulic_model": hydraulic_model()},
        "metadata": {"duration_s": K.SIM_DURATION, "hydraulic_step_s": K.HYD_STEP, "report_step_s": K.REPORT_STEP,
                     "dashboard_refresh_s": K.DASHBOARD_REFRESH_S, "reference_period_s": [0, K.REFERENCE_END],
                     "runtime_s": round(time.perf_counter() - t0, 3)},
    }
