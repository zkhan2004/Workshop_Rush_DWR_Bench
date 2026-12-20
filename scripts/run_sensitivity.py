"""Assess DWR-Bench generator sensitivity across independent random seeds.

This profiles the synthetic generator; it does not run CP-SAT and does not
establish external validity against real workshop data.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from src.data_prep import REGIMES, generate_benchmark

TARGET_BANDS = {
    "Normal": (0.65, 0.75),
    "Peak/Rush": (0.85, 0.95),
    "Cascading Outage": (0.85, 0.95),
}


def bootstrap_mean_ci(values, seed=20261216, repetitions=2000):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return {"mean": None, "ci95_low": None, "ci95_high": None}
    rng = np.random.default_rng(seed)
    means = np.array([
        rng.choice(values, size=len(values), replace=True).mean()
        for _ in range(repetitions)
    ])
    return {
        "mean": float(values.mean()),
        "ci95_low": float(np.quantile(means, 0.025)),
        "ci95_high": float(np.quantile(means, 0.975)),
    }


def run_sensitivity(seeds, days_per_seed, output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    pooled = {regime: [] for regime in REGIMES}

    for seed in seeds:
        seed_dir = output / f"seed_{seed}"
        days, bookings, manifest = generate_benchmark(
            output_dir=seed_dir, n_days=days_per_seed, seed=seed
        )
        for regime, group in days.groupby("regime"):
            values = pd.to_numeric(group["realized_bay_utilization"], errors="coerce").dropna()
            low, high = TARGET_BANDS[regime]
            pooled[regime].extend(values.tolist())
            regime_jobs = bookings[bookings["day_id"].isin(group["day_id"])]
            rows.append({
                "seed": int(seed),
                "regime": str(regime),
                "days": int(len(group)),
                "booking_records": int(len(regime_jobs)),
                "mean_bookings_per_day": float(regime_jobs.groupby("day_id").size().mean()),
                "mean_realized_utilization": float(values.mean()) if len(values) else None,
                "std_realized_utilization": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
                "days_in_target_band": int(values.between(low, high).sum()),
                "target_band": f"{low:.0%}-{high:.0%}",
                "all_days_in_target_band": bool(len(values) == len(group) and values.between(low, high).all()),
            })

    results = pd.DataFrame(rows)
    results.to_csv(output / "sensitivity_results.csv", index=False)

    summary = {
        "experiment": "DWR-Bench generator seed sensitivity",
        "dataset_status": "synthetic",
        "seeds": [int(seed) for seed in seeds],
        "days_per_seed": int(days_per_seed),
        "total_generated_days": int(len(seeds) * days_per_seed),
        "regime_summaries": {},
        "interpretation": (
            "Intervals describe variation in generated synthetic scenarios. "
            "They do not establish real-world population validity."
        ),
    }
    for regime in REGIMES:
        regime_rows = results[results["regime"] == regime]
        summary["regime_summaries"][regime] = {
            "seed_level_mean_utilization": bootstrap_mean_ci(
                regime_rows["mean_realized_utilization"].dropna(),
                seed=20261216 + REGIMES.index(regime),
            ),
            "pooled_day_level_utilization": bootstrap_mean_ci(
                pooled[regime],
                seed=20261226 + REGIMES.index(regime),
            ),
            "all_generated_days_within_target_band": bool(
                len(regime_rows) == len(seeds)
                and regime_rows["all_days_in_target_band"].all()
            ),
        }

    summary_path = output / "sensitivity_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return summary


def main():
    parser = argparse.ArgumentParser(description="Run multi-seed DWR-Bench generator sensitivity analysis.")
    parser.add_argument("--seeds", default="20261214,20261215,20261216",
                        help="Comma-separated generation seeds.")
    parser.add_argument("--days-per-seed", type=int, default=2000)
    parser.add_argument("--output", default="data/sensitivity")
    args = parser.parse_args()
    seeds = [int(value.strip()) for value in args.seeds.split(",") if value.strip()]
    if not seeds or args.days_per_seed < 1:
        parser.error("Provide at least one seed and --days-per-seed >= 1.")
    run_sensitivity(seeds, args.days_per_seed, args.output)


if __name__ == "__main__":
    main()
