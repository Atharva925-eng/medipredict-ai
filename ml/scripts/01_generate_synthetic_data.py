"""
Step 1 of Phase 2: generate SYNTHETIC ventilator data.

This is NOT real hospital data. Failures are produced by a simple wear model
written by us (see docs/data_dictionary.md). Any model trained on it learns
our assumptions, not real ventilator behaviour.

Run from the project root:
    python ml/scripts/01_generate_synthetic_data.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd

from ml.src import config

# department -> (mean, std) of daily operating hours
DEPARTMENTS = {
    "ICU": (20.0, 3.0),
    "Emergency": (12.0, 4.0),
    "Operation Theatre": (8.0, 3.0),
    "Respiratory Ward": (14.0, 4.0),
}
DEPARTMENT_WEIGHTS = [0.35, 0.20, 0.20, 0.25]
MODEL_TYPES = ["Model-A", "Model-B", "Model-C"]  # generic names, no real brands
MODEL_WEAR_FACTOR = {"Model-A": 1.0, "Model-B": 1.15, "Model-C": 0.9}


def make_assets(rng: np.random.Generator) -> pd.DataFrame:
    names = list(DEPARTMENTS)
    rows = []
    for i in range(1, config.N_ASSETS + 1):
        rows.append(
            {
                "asset_id": f"V-{i:03d}",
                "department": str(rng.choice(names, p=DEPARTMENT_WEIGHTS)),
                "model_type": str(rng.choice(MODEL_TYPES)),
                "install_year": int(rng.integers(2016, 2024)),
                "serial_number": f"VT-{1000 + i}",
            }
        )
    return pd.DataFrame(rows)


def simulate_asset(rng, asset, dates):
    """Simulate one ventilator day by day. Returns (readings, events)."""
    mean_hours, sd_hours = DEPARTMENTS[asset["department"]]
    model_factor = MODEL_WEAR_FACTOR[asset["model_type"]]

    # Hidden "wear" state: 0 = like new, 1 = badly worn. Sensors reflect it.
    wear = float(rng.uniform(0.05, 0.40))
    cumulative_hours = float(rng.uniform(5000, 30000))
    days_since_service = int(rng.integers(0, 60))
    next_service_in = int(rng.integers(75, 111)) - days_since_service
    repair_days_left = 0

    doy = dates.day_of_year.to_numpy()
    humidity = (
        55
        + 15 * np.sin(2 * np.pi * doy / 365)
        + rng.normal(0, 5)
        + rng.normal(0, 3, len(dates))
    )
    humidity = np.clip(humidity, 10, 100)

    readings, events = [], []

    for day_idx, date in enumerate(dates):
        days_since_service += 1
        next_service_in -= 1

        # Machine is in the workshop after a failure: no readings.
        if repair_days_left > 0:
            repair_days_left -= 1
            continue

        hours = float(np.clip(rng.normal(mean_hours, sd_hours), 0, 24))
        age_factor = 1 + 0.03 * (date.year - asset["install_year"])
        wear += (
            0.0045 * (hours / 24) * model_factor * age_factor
            + abs(rng.normal(0, 0.0003))
        )
        wear = min(wear, 1.5)
        cumulative_hours += hours

        # Planned preventive service (20% of the time it gets postponed).
        if next_service_in <= 0:
            if rng.random() < 0.80:
                wear *= 0.35
                days_since_service = 0
                next_service_in = int(rng.integers(75, 111))
                events.append(
                    {
                        "asset_id": asset["asset_id"],
                        "date": date,
                        "event_type": "preventive_service",
                        "description": "Preventive service (filter and general check)",
                    }
                )
            else:
                next_service_in = 30

        # Sensors are noisy views of the hidden wear state.
        motor_temp = 42 + 22 * wear + rng.normal(0, 2.0)
        vibration = max(1.0 + 3.5 * wear**2 + rng.normal(0, 0.2), 0.05)
        errors = int(rng.poisson(0.2 + 6 * wear**2))
        pressure = 0.8 + 1.5 * wear + rng.normal(0, 0.1)

        readings.append(
            {
                "asset_id": asset["asset_id"],
                "date": date,
                "operating_hours_today": round(hours, 2),
                "cumulative_operating_hours": round(cumulative_hours, 1),
                "days_since_last_service": days_since_service,
                "motor_temp_c": round(motor_temp, 2),
                "vibration_mm_s": round(vibration, 3),
                "error_count_7d": errors,
                "ambient_humidity_pct": round(float(humidity[day_idx]), 1),
                "filter_pressure_drop_kpa": round(pressure, 3),
            }
        )

        # Failure chance rises steeply with wear. Humidity has NO effect.
        hazard = 0.0004 + 0.03 * wear**3
        if rng.random() < hazard:
            events.append(
                {
                    "asset_id": asset["asset_id"],
                    "date": date,
                    "event_type": "failure",
                    "description": "Unplanned failure",
                }
            )
            events.append(
                {
                    "asset_id": asset["asset_id"],
                    "date": date + pd.Timedelta(days=3),
                    "event_type": "corrective_repair",
                    "description": "Corrective repair completed",
                }
            )
            repair_days_left = 3
            wear = 0.10
            days_since_service = 0
            next_service_in = int(rng.integers(75, 111))

    return readings, events


def inject_data_quality_problems(df: pd.DataFrame, rng) -> pd.DataFrame:
    """Real data is messy, so we add realistic mess ON PURPOSE for preprocessing to fix."""
    df = df.copy()
    n = len(df)

    # About 1.5% missing values in some sensors
    for col in [
        "motor_temp_c",
        "vibration_mm_s",
        "filter_pressure_drop_kpa",
        "ambient_humidity_pct",
    ]:
        df.loc[rng.random(n) < 0.015, col] = np.nan

    # A few impossible sensor glitches
    g1 = rng.random(n) < 0.002
    df.loc[g1, "motor_temp_c"] = rng.choice([-40.0, 250.0], size=int(g1.sum()))
    g2 = rng.random(n) < 0.002
    df.loc[g2, "vibration_mm_s"] = 99.0

    # 30 duplicated rows, then shuffle so the file is not neatly ordered
    duplicates = df.sample(n=30, random_state=config.RANDOM_SEED)
    df = pd.concat([df, duplicates], ignore_index=True)
    return df.sample(frac=1, random_state=config.RANDOM_SEED).reset_index(drop=True)


def main() -> None:
    rng = np.random.default_rng(config.RANDOM_SEED)
    dates = pd.date_range(config.START_DATE, periods=config.N_DAYS, freq="D")

    assets = make_assets(rng)
    all_readings, all_events = [], []
    for _, asset in assets.iterrows():
        r, e = simulate_asset(rng, asset, dates)
        all_readings.extend(r)
        all_events.extend(e)

    readings = pd.DataFrame(all_readings)
    events = pd.DataFrame(all_events).sort_values(["date", "asset_id"])
    readings = inject_data_quality_problems(readings, rng)

    config.DATA_RAW.mkdir(parents=True, exist_ok=True)
    assets.to_csv(config.RAW_ASSETS_FILE, index=False)
    readings.to_csv(config.RAW_READINGS_FILE, index=False)
    events.to_csv(config.RAW_EVENTS_FILE, index=False)

    n_fail = int((events["event_type"] == "failure").sum())
    print("SYNTHETIC data generated (not real hospital data)")
    print(f"  Assets          : {len(assets)}")
    print(f"  Reading rows    : {len(readings)}  (includes 30 injected duplicates)")
    print(f"  Date range      : {dates[0].date()} to {dates[-1].date()}")
    print(f"  Failure events  : {n_fail}")
    print(f"  Saved to        : {config.DATA_RAW}")


if __name__ == "__main__":
    main()
