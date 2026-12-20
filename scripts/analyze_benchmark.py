"""Statistical profile and reproducibility checks for a generated DWR-Bench dataset."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

REGIME_BANDS = {
    "Normal": (0.65, 0.75),
    "Peak/Rush": (0.85, 0.95),
    "Cascading Outage": (0.85, 0.95),
}


def bootstrap_mean_ci(values, seed=20261215, repetitions=2000):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return {"mean": None, "ci95_low": None, "ci95_high": None}
    rng = np.random.default_rng(seed)
    means = np.empty(repetitions)
    for index in range(repetitions):
        means[index] = rng.choice(values, size=len(values), replace=True).mean()
    return {
        "mean": float(values.mean()),
        "ci95_low": float(np.quantile(means, 0.025)),
        "ci95_high": float(np.quantile(means, 0.975)),
    }


def analyze(days_path, bookings_path, output_path):
    days = pd.read_csv(days_path)
    jobs = pd.read_csv(bookings_path)
    required_days = {"day_id", "regime", "realized_bay_utilization", "seed"}
    required_jobs = {"day_id", "duration_min", "parts_delayed"}
    if not required_days.issubset(days.columns):
        raise ValueError(f"Days file is missing: {sorted(required_days - set(days.columns))}")
    if not required_jobs.issubset(jobs.columns):
        raise ValueError(f"Bookings file is missing: {sorted(required_jobs - set(jobs.columns))}")

    if days["day_id"].duplicated().any():
        raise ValueError("Duplicate day_id values detected.")
    if jobs["day_id"].isin(days["day_id"]).mean() != 1:
        raise ValueError("Some booking records reference an unknown day_id.")

    report = {
        "dataset_status": "synthetic",
        "generated_days": int(len(days)),
        "booking_records": int(len(jobs)),
        "unique_duration_values": int(jobs["duration_min"].nunique()),
        "duration_min": int(jobs["duration_min"].min()),
        "duration_max": int(jobs["duration_min"].max()),
        "duration_multiple_of_15_count": int((jobs["duration_min"] % 15 == 0).sum()),
        "regimes": {},
        "checks": {},
        "limitations": [
            "Synthetic data does not establish external validity against a real workshop.",
            "Bootstrap intervals quantify variation in this generated benchmark, not real-world population uncertainty.",
            "Distributional assumptions and scenario parameters require domain calibration before operational use."
        ],
    }

    for regime, group in days.groupby("regime", sort=False):
        low, high = REGIME_BANDS.get(regime, (None, None))
        utilization = pd.to_numeric(group["realized_bay_utilization"], errors="coerce").dropna()
        ci = bootstrap_mean_ci(utilization, seed=20261215 + len(report["regimes"]))
        report["regimes"][str(regime)] = {
            "days": int(len(group)),
            "utilization_mean": ci["mean"],
            "utilization_ci95": [ci["ci95_low"], ci["ci95_high"]],
            "utilization_min": float(utilization.min()) if len(utilization) else None,
            "utilization_max": float(utilization.max()) if len(utilization) else None,
            "days_within_target_band": int(((utilization >= low) & (utilization <= high)).sum()) if low is not None else None,
            "target_band": [low, high],
            "parts_delay_booking_count": int(
                jobs.loc[jobs["day_id"].isin(group["day_id"]), "parts_delayed"].astype(str).str.lower().isin(["true", "1"]).sum()
            ),
        }

    cascading_days = days[days["regime"] == "Cascading Outage"]
    cascading_jobs = jobs[jobs["day_id"].isin(cascading_days["day_id"])]
    cascading_parts = cascading_jobs["parts_delayed"].astype(str).str.lower().isin(["true", "1"])

    expected = {"Normal", "Peak/Rush", "Cascading Outage"}
    report["checks"] = {
        "all_three_regimes_present": expected.issubset(set(days["regime"])),
        "all_days_have_unique_seeds": bool(days["seed"].is_unique),
        "all_durations_positive": bool((jobs["duration_min"] > 0).all()),
        "all_durations_within_25_240_min": bool(jobs["duration_min"].between(25, 240).all()),
        "all_days_within_regime_utilization_bands": all(
            item["days_within_target_band"] == item["days"]
            for item in report["regimes"].values()
        ),
        "all_cascading_days_have_bay_failure": bool(
            len(cascading_days) > 0
            and cascading_days["bay_down"].fillna("").astype(str).str.strip().ne("").all()
        ),
        "all_cascading_days_have_technician_absence": bool(
            len(cascading_days) > 0
            and cascading_days["absent_technician"].fillna("").astype(str).str.strip().ne("").all()
        ),
        "all_cascading_days_have_parts_delay": bool(
            len(cascading_days) > 0
            and cascading_jobs.assign(_parts=cascading_parts)
                .groupby("day_id")["_parts"].any()
                .reindex(cascading_days["day_id"], fill_value=False).all()
        ),
    }
    report["checks"]["passed"] = all(report["checks"].values())

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Analyze DWR-Bench synthetic data.")
    parser.add_argument("--days", default="data/dwr_bench_days.csv")
    parser.add_argument("--bookings", default="data/dwr_bench_bookings.csv")
    parser.add_argument("--output", default="data/dwr_bench_analysis.json")
    args = parser.parse_args()
    report = analyze(args.days, args.bookings, args.output)
    print(json.dumps(report, indent=2))
    if not report["checks"]["passed"]:
        raise SystemExit("One or more benchmark integrity checks failed.")


if __name__ == "__main__":
    main()
