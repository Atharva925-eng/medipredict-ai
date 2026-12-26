"""
Stage B: generate the SIMULATED hospital fleet.

Creates two fleets with the SAME rules but different random seeds:
  - demo fleet     (12 assets): the assets shown in the application
  - training fleet (60 assets): used later to train the model

This is NOT real hospital data. Failures come from a simple wear model we
wrote (see docs/fleet_design.md).

Run from the project root:
    python ml/scripts/04_generate_fleet_data.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd

from ml.src import config
from ml.src import fleet_spec as fs

ASSET_COLUMNS = [
    "asset_id", "asset_name", "asset_type", "area", "model_type", "install_year",
    "serial_number", "criticality", "criticality_label", "service_interval_days",
]


def make_training_assets(rng):
    """Random but reproducible training fleet."""
    records = []
    for asset_type, count in fs.TRAIN_FLEET_COUNTS.items():
        prefix = fs.ASSET_TYPES[asset_type]["prefix"]
        for i in range(1, count + 1):
            if asset_type == "Ventilator":
                area = str(rng.choice(list(fs.VENTILATOR_USAGE_BY_AREA), p=fs.VENTILATOR_AREA_WEIGHTS))
                model_type = str(rng.choice(fs.VENTILATOR_MODELS))
            elif asset_type == "UPS":
                area = str(rng.choice(fs.UPS_AREAS, p=fs.UPS_AREA_WEIGHTS))
                model_type = "Standard"
            else:
                area = fs.FACILITY
                model_type = "Standard"
            records.append(
                {
                    "asset_id": f"TR-{prefix}-{i:03d}",
                    "asset_type": asset_type,
                    "area": area,
                    "model_type": model_type,
                    "install_year": int(rng.integers(2015, 2024)),
                    "postpone_prob": float(rng.uniform(0.05, 0.40)),
                }
            )
    return records


def complete_record(base):
    spec = fs.ASSET_TYPES[base["asset_type"]]
    rec = dict(base)
    crit = fs.criticality_for(base["asset_type"], base["area"])
    rec["asset_name"] = f"{base['asset_type']} {base['asset_id']}"
    rec["serial_number"] = f"SN-{base['asset_id']}"
    rec["criticality"] = crit
    rec["criticality_label"] = fs.CRITICALITY_LABELS[crit]
    rec["service_interval_days"] = spec["service_interval"]
    return rec


def make_event(asset_id, date, event_type, description):
    return {"asset_id": asset_id, "date": date, "event_type": event_type, "description": description}


def simulate_asset(rng, asset, dates):
    """Simulate one asset day by day. Returns (readings, events)."""
    spec = fs.ASSET_TYPES[asset["asset_type"]]
    postpone_prob = asset["postpone_prob"]
    mean_hours, sd_hours = fs.usage_params(asset["asset_type"], asset["area"])
    model_factor = fs.MODEL_WEAR_FACTOR.get(asset["model_type"], 1.0)
    interval = spec["service_interval"]

    # Hidden "wear" state: 0 = like new, 1 = badly worn. Sensors reflect it.
    wear = float(rng.uniform(0.05, 0.40))
    cumulative_hours = float(rng.uniform(3000, 30000))
    days_since_service = int(rng.integers(0, interval))
    next_service_in = interval + int(rng.integers(-10, 21)) - days_since_service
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
    aid = asset["asset_id"]

    for day_idx, date in enumerate(dates):
        days_since_service += 1
        next_service_in -= 1

        # Out of service after a failure: no readings.
        if repair_days_left > 0:
            repair_days_left -= 1
            continue

        hours = float(np.clip(rng.normal(mean_hours, sd_hours), 0, 24))
        age_factor = 1 + 0.03 * (date.year - asset["install_year"])
        wear += (
            spec["usage_wear"] * (hours / 24) * model_factor * age_factor
            + spec["calendar_wear"]
            + abs(rng.normal(0, 0.0003))
        )
        wear = min(wear, 1.5)
        cumulative_hours += hours

        # Planned preventive service. It is sometimes postponed.
        if next_service_in <= 0:
            if rng.random() >= postpone_prob:
                wear *= 0.35
                days_since_service = 0
                next_service_in = interval + int(rng.integers(-10, 21))
                events.append(make_event(aid, date, "preventive_service", "Preventive service completed"))
            else:
                next_service_in = 30  # postponed by 30 days

        temperature = spec["temp_base"] + spec["temp_gain"] * wear + rng.normal(0, spec["temp_noise"])
        vibration = max(spec["vib_base"] + spec["vib_gain"] * wear**2 + rng.normal(0, 0.2), 0.05)
        errors = int(rng.poisson(spec["err_base"] + spec["err_gain"] * wear**2))

        readings.append(
            {
                "asset_id": aid,
                "date": date,
                "usage_hours_today": round(hours, 2),
                "cumulative_operating_hours": round(cumulative_hours, 1),
                "days_since_last_service": days_since_service,
                "service_interval_days": interval,
                "temperature_c": round(float(temperature), 2),
                "vibration_mm_s": round(float(vibration), 3),
                "error_count_daily": errors,
                "ambient_humidity_pct": round(float(humidity[day_idx]), 1),
            }
        )

        # Failure chance rises steeply with wear. Humidity has NO effect.
        hazard = 0.0004 + 0.03 * wear**3
        if rng.random() < hazard:
            events.append(make_event(aid, date, "failure", "Unplanned failure"))
            events.append(
                make_event(
                    aid,
                    date + pd.Timedelta(days=spec["repair_days"]),
                    "corrective_repair",
                    "Corrective repair completed",
                )
            )
            repair_days_left = spec["repair_days"]
            wear = 0.10
            days_since_service = 0
            next_service_in = interval + int(rng.integers(-10, 21))

    return readings, events


def build_fleet(seed, is_training):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(config.FLEET_START_DATE, periods=config.FLEET_N_DAYS, freq="D")
    base = make_training_assets(rng) if is_training else [dict(a) for a in fs.DEMO_ASSETS]
    records = [complete_record(b) for b in base]

    all_readings, all_events = [], []
    for rec in records:
        r, e = simulate_asset(rng, rec, dates)
        all_readings.extend(r)
        all_events.extend(e)

    assets = pd.DataFrame(records)[ASSET_COLUMNS]
    readings = pd.DataFrame(all_readings).sort_values(["asset_id", "date"]).reset_index(drop=True)
    events = pd.DataFrame(all_events).sort_values(["date", "asset_id"]).reset_index(drop=True)
    return assets, readings, events


def preview_positive_rate(readings, events, window=30):
    """Share of reading rows with a failure in the next `window` days (quick preview only)."""
    epoch = pd.Timestamp("2000-01-01")
    fails = events[events["event_type"] == "failure"]
    cutoff = readings["date"].max() - pd.Timedelta(days=window)
    pos = total = 0
    for aid, r in readings.groupby("asset_id"):
        f = np.sort((fails.loc[fails["asset_id"] == aid, "date"] - epoch).dt.days.to_numpy())
        d = (r.loc[r["date"] <= cutoff, "date"] - epoch).dt.days.to_numpy()
        if len(d) == 0:
            continue
        total += len(d)
        if len(f) == 0:
            continue
        idx = np.searchsorted(f, d, side="right")  # first failure strictly after d
        has_next = idx < len(f)
        gap = f[np.minimum(idx, len(f) - 1)] - d
        pos += int((has_next & (gap > 0) & (gap <= window)).sum())
    return pos / total if total else 0.0


def save_fleet(assets, readings, events, files):
    config.SIM_DIR.mkdir(parents=True, exist_ok=True)
    assets.to_csv(files[0], index=False)
    readings.to_csv(files[1], index=False)
    events.to_csv(files[2], index=False)


def print_demo_summary(assets, readings, events):
    print("\nDEMO FLEET (12 assets) - state at the end of the data")
    print(f"  {'asset':<8} {'type':<12} {'area':<17} crit  fails  since-service  errors/day(14d)")
    for a in assets.to_dict("records"):
        r = readings[readings["asset_id"] == a["asset_id"]].sort_values("date")
        last = r.iloc[-1]
        fails = int(((events["asset_id"] == a["asset_id"]) & (events["event_type"] == "failure")).sum())
        overdue = last["days_since_last_service"] > a["service_interval_days"]
        print(
            f"  {a['asset_id']:<8} {a['asset_type'][:12]:<12} {a['area'][:17]:<17} "
            f"{a['criticality']:>4}  {fails:>5}  "
            f"{int(last['days_since_last_service']):>4}/{a['service_interval_days']:<4}"
            f"{' OVERDUE' if overdue else '        '}  {r.tail(14)['error_count_daily'].mean():>6.1f}"
        )


def main() -> None:
    print("SIMULATED fleet data (not real hospital data)")
    last_day = pd.Timestamp(config.FLEET_START_DATE) + pd.Timedelta(days=config.FLEET_N_DAYS - 1)
    print(f"Period: {config.FLEET_START_DATE} to {last_day.date()}")

    # ---- training fleet ----
    t_assets, t_readings, t_events = build_fleet(config.FLEET_SEED_TRAIN, is_training=True)
    save_fleet(
        t_assets, t_readings, t_events,
        (config.TRAIN_ASSETS_FILE, config.TRAIN_READINGS_FILE, config.TRAIN_EVENTS_FILE),
    )
    print(f"\nTRAINING FLEET: {len(t_assets)} assets, {len(t_readings):,} reading rows")
    fails = t_events[t_events["event_type"] == "failure"].merge(
        t_assets[["asset_id", "asset_type"]], on="asset_id"
    )
    per_type = fails.groupby("asset_type").size().reindex(list(fs.TRAIN_FLEET_COUNTS), fill_value=0)
    for name, n in per_type.items():
        print(f"  failures, {name:<24} {n}")
    rate = preview_positive_rate(t_readings, t_events)
    print(f"  preview: rows with a failure in the next 30 days = {rate:.1%}")
    if not 0.02 <= rate <= 0.30:
        print("  WARNING: this rate is outside 2%-30%. Tell your mentor before continuing.")

    # ---- demo fleet ----
    d_assets, d_readings, d_events = build_fleet(config.FLEET_SEED_DEMO, is_training=False)
    save_fleet(
        d_assets, d_readings, d_events,
        (config.DEMO_ASSETS_FILE, config.DEMO_READINGS_FILE, config.DEMO_EVENTS_FILE),
    )
    print(f"\nDEMO FLEET: {len(d_assets)} assets, {len(d_readings):,} reading rows")
    print_demo_summary(d_assets, d_readings, d_events)
    print(f"\nSaved to: {config.SIM_DIR}")


if __name__ == "__main__":
    main()
