"""Design constants for AquaScope City (model aquascope-city-v1). Nothing here is tuned on a test split."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CITY_INP = DATA_DIR / "networks" / "AquaCity.inp"
CITY_SENSORS = DATA_DIR / "networks" / "AquaCity.sensors.json"
CITY_SUMMARY = DATA_DIR / "networks" / "AquaCity.summary.json"
CITY_ARTIFACTS = Path(os.environ.get("AQUASCOPE_CITY_ARTIFACT_DIR") or DATA_DIR / "city")
CITY_SCENARIOS = DATA_DIR / "city_scenarios"
for _d in (CITY_ARTIFACTS, CITY_SCENARIOS):
    _d.mkdir(parents=True, exist_ok=True)

MODEL_ID = "aquascope-city-v1"
CONTRACT_VERSION = "city-1.0.0"
FLOW_UNITS_CMH = 8   # EPANET EN_CMH. The INP is native SI: pressure and head are metres of water, flows L/s after /3.6.
PRESSURE_UNIT = "m"  # metres of water column (head above the node elevation); canonical for every city value
FLOW_UNIT = "L/s"

# Three separate clocks (never conflate them)
DAY = 86400
SIM_DURATION = 3 * DAY       # simulated horizon
HYD_STEP = 900               # EPANET hydraulic time step (s)
REPORT_STEP = 900            # telemetry sample interval of the simulated SCADA (s)
STEPS_PER_DAY = DAY // REPORT_STEP   # 96
N_SAMPLES = 3 * STEPS_PER_DAY        # 288 (the 72 h end sample is dropped)
DASHBOARD_REFRESH_S = 10     # operator dashboard poll interval (wall clock)
LIVE_STEPS_PER_TICK = 4      # default simulated report steps revealed per dashboard refresh (1 simulated hour per 10 s)
REFERENCE_END = DAY          # day 1 is the assumed event-free reference
EVENT_START_MIN = 30 * 3600
EVENT_START_MAX = 44 * 3600

FAMILIES = ["normal", "leak", "sensor", "pump", "demand"]
FAULT_FAMILIES = ["leak", "sensor", "pump", "demand"]
CLASSES = [
    "normal",
    "abrupt_leak", "incipient_leak",
    "sensor_bias", "sensor_drift", "sensor_stuck", "sensor_dropout",
    "pump_outage", "pump_degraded",
    "demand_increase", "demand_decrease", "demand_local",
]
CLASS_FAMILY = {
    "normal": "normal", "abrupt_leak": "leak", "incipient_leak": "leak",
    "sensor_bias": "sensor", "sensor_drift": "sensor", "sensor_stuck": "sensor", "sensor_dropout": "sensor",
    "pump_outage": "pump", "pump_degraded": "pump",
    "demand_increase": "demand", "demand_decrease": "demand", "demand_local": "demand",
}
LEAK_CLASSES = {"abrupt_leak", "incipient_leak"}
SENSOR_CLASSES = {"sensor_bias", "sensor_drift", "sensor_stuck", "sensor_dropout"}
PUMP_CLASSES = {"pump_outage", "pump_degraded"}
DEMAND_CLASSES = {"demand_increase", "demand_decrease", "demand_local"}
MISMATCH_LEVELS = [0.0, 0.05, 0.10]

DEFAULT_PRESSURE_NOISE_M = 0.10
DEFAULT_FLOW_NOISE_REL = 0.01
SIMULATION_MODE = "EPyT-Flow / EPANET hydraulic simulation"
