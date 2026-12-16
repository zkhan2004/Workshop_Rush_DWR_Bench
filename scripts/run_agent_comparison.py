"""Paired rule-based versus LLM triage evaluation on identical DWR-Bench days.

The LLM mode is opt-in because it makes one or more API calls per booking.
All resource assignments remain the responsibility of CP-SAT.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents import run_neuro_symbolic_pipeline
from src.baseline_agent import greedy_schedule
from src.data_prep import generate_benchmark, generate_workshop_day
from src.evaluation import evaluate_plan
from src.verification import verify_schedule


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run paired rule-based and optional LLM triage experiments."
    )
    parser.add_argument("--days", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--evaluate-days", type=int, default=3)
    parser.add_argument("--time-limit", type=float, default=5.0,
                        help="CP-SAT time limit in seconds per solver call.")
    parser.add_argument("--output", default="data")
    parser.add_argument("--triage-modes", choices=("rules", "llm", "both"), default="rules",
                        help="'llm' and 'both' require OPENAI_API_KEY and can incur API costs.")
    return parser


def select_stratified_days(days: pd.DataFrame, count: int) -> pd.DataFrame:
    groups = [g.reset_index(drop=True) for _, g in days.groupby("regime", sort=True)]
    selected = []
    offset = 0
    target = min(int(count), len(days))
    while len(selected) < target:
        added = False
        for group in groups:
            if offset < len(group):
                selected.append(group.iloc[offset])
                added = True
                if len(selected) >= target:
                    break
        if not added:
            break
        offset += 1
    return pd.DataFrame(selected).reset_index(drop=True)


def bootstrap_paired_difference(values, seed=20261216, repetitions=2000):
    """Bootstrap the mean paired difference (LLM minus rules)."""
    values = pd.to_numeric(pd.Series(values), errors="coerce").dropna().to_numpy(dtype=float)
    if not len(values):
        return {"n": 0, "mean_difference": None, "ci95_low": None, "ci95_high": None}
    rng = np.random.default_rng(seed)
    sampled = np.empty(repetitions, dtype=float)
    for i in range(repetitions):
        sampled[i] = rng.choice(values, size=len(values), replace=True).mean()
    return {
        "n": int(len(values)),
        "mean_difference": float(values.mean()),
        "ci95_low": float(np.quantile(sampled, 0.025)),
        "ci95_high": float(np.quantile(sampled, 0.975)),
    }


def run_comparison(days, evaluate_days, time_limit, output_dir, triage_modes):
    selected = select_stratified_days(days, evaluate_days)
    modes = ["rules", "llm"] if triage_modes == "both" else [triage_modes]
    rows = []

    for _, meta in selected.iterrows():
        day_id = str(meta["day_id"])
        regime = str(meta["regime"])
        base = {"day_id": day_id, "regime": regime, "seed": int(meta["seed"])}
        try:
            bookings, bays, technicians, _ = generate_workshop_day(
                seed=int(meta["seed"]), regime=regime, day_id=day_id
            )
            unavailable_bays = [str(meta["bay_down"])] if str(meta["bay_down"]) else []
            absent_technicians = [str(meta["absent_technician"])] if str(meta["absent_technician"]) else []

            for mode in modes:
                use_llm = mode == "llm"
                result = run_neuro_symbolic_pipeline(
                    bookings, bays, technicians,
                    unavailable_bays=unavailable_bays,
                    absent_technicians=absent_technicians,
                    use_llm=use_llm,
                    time_limit=float(time_limit),
                )
                plan = result["plan"]
                enriched = result["enriched_bookings"]
                solver = result["solver"]
                verification = result["verification"]
                metrics = evaluate_plan(plan, enriched)

                greedy_plan = greedy_schedule(
                    enriched, bays, technicians, unavailable_bays, absent_technicians
                )
                greedy_metrics = evaluate_plan(greedy_plan, enriched)
                greedy_verification = verify_schedule(
                    greedy_plan, enriched, bays, technicians,
                    unavailable_bays, absent_technicians,
                )

                triage = result["triage"]
                source_counts = triage["source"].value_counts().to_dict() if "source" in triage else {}
                structured_count = int(source_counts.get("openai_structured", 0))
                fallback_count = int(len(triage) - structured_count) if use_llm else 0
                attempt_statuses = [
                    item.get("solver_status", "NOT_REPORTED")
                    for item in solver.get("replan_history", [])
                ]

                rows.append({
                    **base,
                    "triage_mode_requested": mode,
                    "triage_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini") if use_llm else "not_used",
                    "bookings": int(len(bookings)),
                    **metrics,
                    "solver_status": solver.get("status", "NOT_REPORTED"),
                    "solver_publishable": bool(solver.get("publishable", False)),
                    "solver_calls": int(solver.get("replan_attempts", len(attempt_statuses))),
                    "solver_attempt_statuses": json.dumps(attempt_statuses),
                    "final_solver_wall_time_sec": solver.get("wall_time_sec"),
                    "total_solver_wall_time_sec": solver.get("total_solver_wall_time_sec"),
                    "verification_valid": bool(verification.get("valid", False)),
                    "verification_violation_count": int(verification.get("violation_count", 0)),
                    "verification_completeness_rate": verification.get("completeness_rate"),
                    "triage_structured_llm_count": structured_count,
                    "triage_rule_fallback_count": fallback_count,
                    "triage_fallback_rate": (fallback_count / len(triage)) if use_llm and len(triage) else 0.0,
                    "greedy_scheduled": greedy_metrics.get("scheduled"),
                    "greedy_escalated": greedy_metrics.get("escalated"),
                    "greedy_mean_tardiness_min": greedy_metrics.get("mean_tardiness_min"),
                    "greedy_on_time_rate": greedy_metrics.get("on_time_rate"),
                    "greedy_verification_valid": bool(greedy_verification.get("valid", False)),
                    "greedy_verification_violation_count": int(greedy_verification.get("violation_count", 0)),
                    "error": "",
                })
        except Exception as exc:
            for mode in modes:
                rows.append({
                    **base,
                    "triage_mode_requested": mode,
                    "solver_status": "ERROR",
                    "solver_publishable": False,
                    "verification_valid": False,
                    "error": f"{type(exc).__name__}: {exc}",
                })

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    results = pd.DataFrame(rows)
    results_path = output / "agent_comparison_results.csv"
    results.to_csv(results_path, index=False)

    summary = {
        "experiment": "Paired rule-based versus LLM triage with CP-SAT scheduling",
        "dataset_status": "synthetic",
        "generated_days": int(len(days)),
        "requested_evaluation_days": int(evaluate_days),
        "selected_days": int(len(selected)),
        "triage_modes": modes,
        "llm_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini") if "llm" in modes else None,
        "time_limit_seconds_per_solver_call": float(time_limit),
        "results_file": str(results_path),
        "mode_summary": {},
        "paired_llm_minus_rules": {},
    }

    for mode, group in results.groupby("triage_mode_requested", dropna=False):
        successful = group[group["solver_status"] != "ERROR"] if "solver_status" in group else group.iloc[0:0]
        summary["mode_summary"][str(mode)] = {
            "days_attempted": int(len(group)),
            "days_without_runner_error": int(len(successful)),
            "solver_status_counts": successful["solver_status"].value_counts().to_dict() if not successful.empty else {},
            "verification_pass_rate": float(successful["verification_valid"].astype(bool).mean()) if not successful.empty else None,
            "mean_scheduled": float(successful["scheduled"].mean()) if not successful.empty and "scheduled" in successful else None,
            "mean_escalated": float(successful["escalated"].mean()) if not successful and "escalated" in successful else (
                float(successful["escalated"].mean()) if not successful.empty and "escalated" in successful else None
            ),
            "mean_tardiness_min": float(successful["mean_tardiness_min"].dropna().mean()) if not successful.empty and successful["mean_tardiness_min"].notna().any() else None,
            "mean_on_time_rate": float(successful["on_time_rate"].dropna().mean()) if not successful.empty and successful["on_time_rate"].notna().any() else None,
            "llm_structured_decisions": int(successful["triage_structured_llm_count"].fillna(0).sum()) if not successful.empty and "triage_structured_llm_count" in successful else 0,
            "llm_rule_fallback_decisions": int(successful["triage_rule_fallback_count"].fillna(0).sum()) if not successful.empty and "triage_rule_fallback_count" in successful else 0,
        }

    if triage_modes == "both" and not results.empty:
        paired = results.pivot(index="day_id", columns="triage_mode_requested")
        for metric in ("scheduled", "escalated", "mean_tardiness_min", "on_time_rate"):
            if (metric, "llm") in paired.columns and (metric, "rules") in paired.columns:
                difference = paired[(metric, "llm")] - paired[(metric, "rules")]
                summary["paired_llm_minus_rules"][metric] = bootstrap_paired_difference(difference)
        summary["paired_days"] = int(len(paired))

    summary_path = output / "agent_comparison_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=2, default=str))
    return summary


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.days < 1 or args.evaluate_days < 1:
        parser.error("--days and --evaluate-days must be at least 1.")
    if args.time_limit <= 0:
        parser.error("--time-limit must be greater than zero.")
    if args.triage_modes in ("llm", "both") and not os.getenv("OPENAI_API_KEY"):
        parser.error("--triage-modes llm/both requires OPENAI_API_KEY. Use --triage-modes rules for a no-API run.")

    days, _, manifest = generate_benchmark(args.output, args.days, args.seed)
    print("Generated DWR-Bench manifest:")
    print(json.dumps(manifest, indent=2))
    run_comparison(days, args.evaluate_days, args.time_limit, args.output, args.triage_modes)


if __name__ == "__main__":
    main()
