"""
Phase 3: Exploratory Data Analysis (EDA) on SYNTHETIC ventilator data.

Uses only the earliest 70% of dates (config.EDA_FRACTION) so the final
test period stays unseen. Creates figures in ml/reports/figures and a text
report in ml/reports.

Run from the project root:
    python ml/scripts/03_eda.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib

matplotlib.use("Agg")  # save figures to files, no pop-up windows
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from ml.src import config

T = config.TARGET_COLUMN
GREEN, RED, BLUE = "#1e8449", "#c0392b", "#1a6b8a"

NUMERIC = [
    "operating_hours_today",
    "cumulative_operating_hours",
    "days_since_last_service",
    "motor_temp_c",
    "vibration_mm_s",
    "error_count_7d",
    "ambient_humidity_pct",
    "filter_pressure_drop_kpa",
    "asset_age_years",
]

report_lines = []


def log(message: str = "") -> None:
    print(message)
    report_lines.append(message)


def save(fig, name: str) -> None:
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / name, dpi=130)
    plt.close(fig)
    log(f"   saved figure: {name}")


def binned_rate(d: pd.DataFrame, col: str, bins=None, q=None) -> pd.Series:
    """Positive rate (%) for groups (bins) of one feature."""
    if bins is not None:
        groups = pd.cut(d[col], bins=bins, include_lowest=True)
    else:
        groups = pd.qcut(d[col], q=q, duplicates="drop")
    rate = d.groupby(groups, observed=True)[T].mean() * 100
    rate.index = [str(i) for i in rate.index]
    return rate


# ---------------------------------------------------------------- figures
def fig_class_balance(d):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    counts = d[T].value_counts().reindex([0, 1], fill_value=0)
    axes[0].bar(["No failure (0)", "Failure within 30d (1)"], counts.values, color=[GREEN, RED])
    axes[0].set_title("Class balance")
    axes[0].set_ylabel("Rows")
    for i, v in enumerate(counts.values):
        axes[0].text(i, v, f"{v:,}", ha="center", va="bottom")

    rates = (d.groupby("department")[T].mean() * 100).sort_values(ascending=False)
    axes[1].bar(rates.index, rates.values, color=BLUE)
    axes[1].set_title("Positive rate by department (%)")
    axes[1].tick_params(axis="x", rotation=20)
    save(fig, "03_class_balance.png")


def fig_distributions(d):
    cols = [
        "motor_temp_c", "vibration_mm_s", "error_count_7d", "filter_pressure_drop_kpa",
        "ambient_humidity_pct", "days_since_last_service",
        "cumulative_operating_hours", "asset_age_years",
    ]
    fig, axes = plt.subplots(2, 4, figsize=(17, 7))
    for ax, col in zip(axes.ravel(), cols):
        sns.histplot(
            data=d, x=col, hue=T, stat="density", common_norm=False,
            bins=35, element="step", palette={0: GREEN, 1: RED}, ax=ax,
        )
        ax.set_title(col)
    fig.suptitle("Feature distributions: green = no failure, red = failure within 30 days")
    save(fig, "03_feature_distributions.png")


def fig_correlation(d):
    corr = d[NUMERIC + [T]].corr()
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax)
    ax.set_title("Correlation matrix (numeric features and target)")
    save(fig, "03_correlation_heatmap.png")


def fig_monthly_rate(d):
    monthly = d.set_index("date")[T].resample("MS").mean() * 100
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(monthly.index, monthly.values, marker="o", color=BLUE)
    ax.set_title("Positive rate over time (% of rows per month)")
    ax.set_ylabel("%")
    save(fig, "03_positive_rate_over_time.png")


def fig_binned_rates(d):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8))
    panels = [
        ("days_since_last_service", dict(bins=[-1, 30, 60, 90, 120, 10000])),
        ("error_count_7d", dict(bins=[-1, 0, 1, 3, 6, 200])),
        ("motor_temp_c", dict(q=5)),
        ("ambient_humidity_pct", dict(q=5)),
    ]
    for ax, (col, kwargs) in zip(axes.ravel(), panels):
        rate = binned_rate(d, col, **kwargs)
        ax.bar(rate.index, rate.values, color=BLUE)
        ax.set_title(f"Positive rate (%) by {col}")
        ax.tick_params(axis="x", rotation=25)
    save(fig, "03_rate_by_feature_bins.png")


def fig_asset_timeline(d, events):
    failures = events[(events["event_type"] == "failure") & (events["date"] <= d["date"].max())]
    if failures.empty:
        log("   (no failures in EDA period, timeline skipped)")
        return None
    asset = failures["asset_id"].value_counts().idxmax()
    a = d[d["asset_id"] == asset].sort_values("date")
    fdates = failures.loc[failures["asset_id"] == asset, "date"]

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True)
    for ax, col in zip(axes, ["motor_temp_c", "vibration_mm_s"]):
        ax.plot(a["date"], a[col], color=BLUE, linewidth=0.9)
        for fd in fdates:
            ax.axvline(fd, color=RED, linestyle="--", alpha=0.8)
        ax.set_ylabel(col)
    axes[0].set_title(f"{asset}: sensors over time (red dashed line = failure)")
    save(fig, "03_asset_timeline.png")
    return asset


# ------------------------------------------------------------------- main
def main() -> None:
    if not config.LABELED_FILE.exists():
        sys.exit("Missing labeled data. Run Phase 2 scripts 01 and 02 first.")

    sns.set_theme(style="whitegrid")
    full = pd.read_csv(config.LABELED_FILE, parse_dates=["date"])
    events = pd.read_csv(config.RAW_EVENTS_FILE, parse_dates=["date"])

    start, end = full["date"].min(), full["date"].max()
    cutoff = start + (end - start) * config.EDA_FRACTION
    d = full[full["date"] <= cutoff].copy()

    log("MediPredict AI - Phase 3 EDA report")
    log("(Data is SYNTHETIC. Not real hospital data.)")
    log("=" * 60)
    log(f"Full labeled data : {len(full):,} rows, {start.date()} to {end.date()}")
    log(f"EDA period (70%)  : {len(d):,} rows, {d['date'].min().date()} to {d['date'].max().date()}")
    log(f"Held out (unseen) : {len(full) - len(d):,} rows after {cutoff.date()}")

    log("\n--- 1. Class balance (EDA period) ---")
    counts = d[T].value_counts().reindex([0, 1], fill_value=0)
    rate = d[T].mean()
    log(f"No failure (0): {counts[0]:,}   Failure<=30d (1): {counts[1]:,}   Positive rate: {rate:.1%}")
    if counts[1] > 0:
        log(f"Imbalance ratio : about {counts[0] / counts[1]:.1f} : 1")
    log("Positive rate by department:")
    for k, v in d.groupby("department")[T].mean().sort_values(ascending=False).items():
        log(f"   {k:<20} {v:.1%}")
    log("Positive rate by model_type:")
    for k, v in d.groupby("model_type")[T].mean().sort_values(ascending=False).items():
        log(f"   {k:<20} {v:.1%}")

    log("\n--- 2. Rows and failures per asset ---")
    per_asset = d.groupby("asset_id").size()
    log(f"Rows per asset: min {per_asset.min()}, median {int(per_asset.median())}, max {per_asset.max()}")
    ev = events[(events["event_type"] == "failure") & (events["date"] <= cutoff)]
    fails_per_asset = ev.groupby("asset_id").size().reindex(d["asset_id"].unique(), fill_value=0)
    log(f"Failure events in EDA period: {len(ev)}")
    log(f"Assets with 0 failures: {int((fails_per_asset == 0).sum())} of {len(fails_per_asset)}")
    log(f"Failures per asset: min {fails_per_asset.min()}, median {int(fails_per_asset.median())}, max {fails_per_asset.max()}")

    log("\n--- 3. Feature summary (mean by class) ---")
    means = d.groupby(T)[NUMERIC].mean().T.round(3)
    means.columns = ["mean_when_0", "mean_when_1"]
    means["difference"] = (means["mean_when_1"] - means["mean_when_0"]).round(3)
    log(means.to_string())

    log("\n--- 4. Correlation of each feature with the target ---")
    corr = d[NUMERIC].corrwith(d[T]).sort_values(key=abs, ascending=False)
    for k, v in corr.items():
        log(f"   {k:<28} {v:+.3f}")

    log("\n--- 5. Positive rate by humidity quintile (a 'no effect' check) ---")
    for k, v in binned_rate(d, "ambient_humidity_pct", q=5).items():
        log(f"   {k:<22} {v:.1f}%")

    log("\n--- 6. Figures ---")
    fig_class_balance(d)
    fig_distributions(d)
    fig_correlation(d)
    fig_monthly_rate(d)
    fig_binned_rates(d)
    asset = fig_asset_timeline(d, events)
    if asset:
        log(f"   (timeline asset: {asset})")

    log("\n--- 7. Cautions for modelling ---")
    log("* Consecutive daily rows of one asset are almost identical, and their 30-day")
    log("  windows overlap, so the real amount of independent information is much")
    log("  smaller than the row count. Never split randomly by row; split by DATE.")
    log("* Failures are rare, so plain accuracy is misleading. Use precision, recall,")
    log("  F1, ROC-AUC and PR-AUC.")
    log("* These patterns exist because OUR generator put them there (synthetic data).")

    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.EDA_REPORT_FILE.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"\nReport saved: {config.EDA_REPORT_FILE}")


if __name__ == "__main__":
    main()
