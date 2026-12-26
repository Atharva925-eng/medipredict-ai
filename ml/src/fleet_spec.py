"""
Fleet definition for the SIMULATED MediPredict AI hospital fleet (Stage B).

Everything here is an ASSUMPTION written by us, not real hospital data.
The data generator now, and the database seeding later, import from this
file so the fleet is defined in exactly one place.
"""

FACILITY = "Facility / Plant Room"

CRITICALITY_LABELS = {1: "Low", 2: "Medium", 3: "High"}

# Ventilators: (mean, std) of daily usage hours depends on the hospital area.
VENTILATOR_USAGE_BY_AREA = {
    "ICU": (20.0, 3.0),
    "Emergency": (12.0, 4.0),
    "Operation Theatre": (8.0, 3.0),
    "Respiratory Ward": (14.0, 4.0),
}
VENTILATOR_AREA_WEIGHTS = [0.35, 0.20, 0.20, 0.25]  # same order as the dict above
VENTILATOR_MODELS = ["Model-A", "Model-B", "Model-C"]  # generic names, no real brands
MODEL_WEAR_FACTOR = {"Model-A": 1.0, "Model-B": 1.15, "Model-C": 0.9}

AREAS = list(VENTILATOR_USAGE_BY_AREA) + [FACILITY]

UPS_AREAS = ["ICU", "Emergency", "Operation Theatre", FACILITY]
UPS_AREA_WEIGHTS = [0.30, 0.25, 0.20, 0.25]

# Infrastructure usage: (mean, std) of daily running hours.
INFRA_USAGE = {
    "Generator": (1.5, 1.0),  # standby, runs for tests and short outages
    "UPS": (24.0, 0.0),  # always on
    "HVAC Air Handling Unit": (23.5, 0.8),
    "Medical Gas Compressor": (16.0, 3.0),
}

# Per asset type simulation settings (our assumptions).
#  usage_wear    : wear gained per day at 24 h of use
#  calendar_wear : wear gained per day just from time passing (ageing, standby)
#  repair_days   : days out of service after a failure
ASSET_TYPES = {
    "Ventilator": dict(
        prefix="VENT", service_interval=90, usage_wear=0.0045, calendar_wear=0.0,
        repair_days=3, temp_base=42, temp_gain=22, temp_noise=2.0,
        vib_base=1.0, vib_gain=3.5, err_base=0.2, err_gain=6.0,
    ),
    "Generator": dict(
        prefix="GEN", service_interval=90, usage_wear=0.020, calendar_wear=0.0030,
        repair_days=5, temp_base=65, temp_gain=25, temp_noise=2.5,
        vib_base=2.0, vib_gain=5.0, err_base=0.2, err_gain=5.0,
    ),
    "UPS": dict(
        prefix="UPS", service_interval=120, usage_wear=0.0, calendar_wear=0.0040,
        repair_days=2, temp_base=28, temp_gain=14, temp_noise=1.5,
        vib_base=0.5, vib_gain=1.5, err_base=0.3, err_gain=5.0,
    ),
    "HVAC Air Handling Unit": dict(
        prefix="HVAC", service_interval=120, usage_wear=0.0035, calendar_wear=0.0005,
        repair_days=4, temp_base=45, temp_gain=20, temp_noise=2.0,
        vib_base=1.5, vib_gain=4.0, err_base=0.2, err_gain=4.0,
    ),
    "Medical Gas Compressor": dict(
        prefix="MGC", service_interval=100, usage_wear=0.0050, calendar_wear=0.0005,
        repair_days=4, temp_base=60, temp_gain=25, temp_noise=2.5,
        vib_base=2.0, vib_gain=4.5, err_base=0.2, err_gain=5.5,
    ),
}

# Training fleet: larger, so the model sees enough failures.
TRAIN_FLEET_COUNTS = {
    "Ventilator": 24,
    "Generator": 8,
    "UPS": 8,
    "HVAC Air Handling Unit": 10,
    "Medical Gas Compressor": 10,
}

# Demo fleet: the 12 assets shown in the application.
# postpone_prob = chance a planned service is postponed (a simulation setting
# that makes some assets "neglected"; it is NOT saved in the assets table).
_DEMO_ROWS = [
    # asset_id, asset_type, area, model_type, install_year, postpone_prob
    ("VENT-01", "Ventilator", "ICU", "Model-A", 2019, 0.45),
    ("VENT-02", "Ventilator", "ICU", "Model-B", 2018, 0.25),
    ("VENT-03", "Ventilator", "Emergency", "Model-A", 2021, 0.10),
    ("VENT-04", "Ventilator", "Operation Theatre", "Model-C", 2022, 0.10),
    ("VENT-05", "Ventilator", "Respiratory Ward", "Model-B", 2020, 0.35),
    ("VENT-06", "Ventilator", "Respiratory Ward", "Model-C", 2023, 0.05),
    ("GEN-01", "Generator", FACILITY, "Standard", 2017, 0.40),
    ("GEN-02", "Generator", FACILITY, "Standard", 2020, 0.10),
    ("UPS-01", "UPS", "ICU", "Standard", 2021, 0.30),
    ("UPS-02", "UPS", "Emergency", "Standard", 2022, 0.10),
    ("HVAC-01", "HVAC Air Handling Unit", FACILITY, "Standard", 2019, 0.20),
    ("MGC-01", "Medical Gas Compressor", FACILITY, "Standard", 2018, 0.35),
]
DEMO_ASSETS = [
    dict(asset_id=a, asset_type=t, area=ar, model_type=m, install_year=y, postpone_prob=p)
    for a, t, ar, m, y, p in _DEMO_ROWS
]


def criticality_for(asset_type: str, area: str) -> int:
    """Simple operational criticality: 1 = low, 2 = medium, 3 = high (our assumption)."""
    if asset_type == "Ventilator":
        return 3 if area == "ICU" else 2
    if asset_type in ("Generator", "Medical Gas Compressor"):
        return 3
    if asset_type == "UPS":
        return 3 if area == "ICU" else 2
    return 2  # HVAC air handling unit


def usage_params(asset_type: str, area: str):
    """(mean, std) of daily usage hours for an asset."""
    if asset_type == "Ventilator":
        return VENTILATOR_USAGE_BY_AREA[area]
    return INFRA_USAGE[asset_type]
