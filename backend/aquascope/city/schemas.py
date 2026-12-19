"""Response schemas of the AquaScope City API (contract city-1.0.0). Used as FastAPI response models, so every response is
validated on the way out. Units are explicit fields, timestamps are simulated seconds from the start of the record plus a
wall-clock UTC stamp for live frames, and a missing reading is `null` (never a fabricated number)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Units(Strict):
    pressure: Literal["m"] = "m"
    flow: Literal["L/s"] = "L/s"
    length: Literal["m"] = "m"
    elevation: Literal["m"] = "m"
    diameter: Literal["mm"] = "mm"
    demand: Literal["m3/h"] = "m3/h"


class Node(Strict):
    id: str
    kind: Literal["junction", "reservoir", "tank"]
    zone: str
    x: float
    y: float
    elevation_m: float
    base_demand_cmh: Optional[float] = None
    pattern: Optional[str] = None
    min_level_m: Optional[float] = None
    max_level_m: Optional[float] = None
    diameter_m: Optional[float] = None
    pressure_sensor: Optional[str] = None


class Link(Strict):
    id: str
    kind: Literal["pipe", "pump"]
    role: str
    zone: str
    from_node: str = Field(alias="from")
    to_node: str = Field(alias="to")
    length_m: Optional[float] = None
    diameter_mm: Optional[float] = None
    roughness_hw: Optional[float] = None
    flow_sensor: Optional[str] = None


class NetworkOut(Strict):
    model_id: str
    contract_version: str
    summary: dict
    units: Units
    nodes: list[Node]
    links: list[Link]


class SensorOut(Strict):
    id: str
    type: Literal["pressure", "flow"]
    node: Optional[str] = None
    link: Optional[str] = None
    role: Optional[str] = None
    zone: str
    x: float
    y: float
    unit: Literal["m", "L/s"]


class SensorsOut(Strict):
    model_id: str
    method: str
    pressure_unit: str
    flow_unit: str
    flow_sign: str
    sensors: list[SensorOut]


class SensorReading(Strict):
    id: str
    type: Literal["pressure", "flow"]
    node: Optional[str] = None
    link: Optional[str] = None
    zone: str
    x: float
    y: float
    unit: Literal["m", "L/s"]
    value: Optional[float] = None                 # null = missing; never filled
    expected: Optional[float] = None              # the physics model's expectation for this sensor now
    status: Literal["ok", "no_data", "stale"]
    last_updated_sim_s: int
    last_updated_utc: str


class Series(Strict):
    since: int                                    # index of the first returned sample
    time_s: list[int]
    pressure: dict[str, list[Optional[float]]]
    flow: dict[str, list[Optional[float]]]
    expected_pressure: dict[str, list[float]]
    expected_flow: dict[str, list[float]]


class Summary(Strict):
    pressure_status: Literal["normal", "deviating"]
    pressure_min_m: Optional[float]
    pressure_mean_m: Optional[float]
    flow_status: Literal["normal", "deviating"]
    supply_total_L_s: Optional[float]
    active_sensors: int
    total_sensors: int
    active_alerts: int


class Alert(Strict):
    active: bool
    statistic: float
    threshold: float
    first_alert_sample: Optional[int]
    first_alert_time_s: Optional[int]


class LiveFrame(Strict):
    session_id: str
    contract_version: str
    model_id: str
    scenario_id: str
    tick: int
    cursor: int
    finished: bool
    simulated_time_s: int
    simulated_label: str
    server_time_utc: str
    data_source: str = "SIMULATED"      # SIMULATED | LIVE_DEVICE | IMPORTED (Core only produces SIMULATED today)
    refresh_interval_s: int
    sample_interval_s: int
    steps_per_tick: int
    units: Units
    sensors: list[SensorReading]
    series: Series
    summary: Summary
    alert: Alert
    diagnosis_available: bool
    diagnosis_available_from_sample: int


class ScenarioIn(Strict):
    event_class: str = "normal"
    seed: int = Field(0, ge=0, le=2**31 - 1)
    severity: float = Field(0.5, ge=0.0, le=1.0)
    mismatch: float = Field(0.05, ge=0.0, le=0.3)
    pressure_noise: float = Field(0.1, ge=0.0, le=2.0)
    location: Optional[str] = None
    start_time: Optional[int] = None
    duration_s: Optional[int] = None


class ScenarioOut(Strict):
    scenario_id: str
    model_id: str
    contract_version: str
    created_utc: str
    seed: int
    mismatch: float
    pressure_noise: float
    telemetry_ref: str
    sample_interval_s: int
    samples: int
    sensor_count: int
    units: Units


class SessionIn(Strict):
    scenario_id: str
    start_sample: int = Field(96, ge=96, le=216)
    steps_per_tick: int = Field(4, ge=1, le=8)
    confirm_replace: bool = False


class TelemetryOut(Strict):
    scenario_id: str
    model_id: str
    telemetry_ref: str
    units: Units
    since: int
    time_s: list[int]
    pressure: dict[str, list[Optional[float]]]
    flow: dict[str, list[Optional[float]]]
    status: dict[str, str]
