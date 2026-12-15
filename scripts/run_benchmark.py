"""Generate DWR-Bench and evaluate a reproducible sample with CP-SAT."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents import run_neuro_symbolic_pipeline
from src.data_prep import generate_benchmark, generate_workshop_day
from src.evaluation import evaluate_plan
from src.baseline_agent import greedy_schedule
from src.verification import verify_schedule


def build_parser():
    parser = argparse.ArgumentParser(
        description="Generate DWR-Bench and evaluate a reproducible sample."
    )
    parser.add_argument("--days", type=int, default=2000, help="Number of synthetic days to generate.")
    parser.add_argument("--seed", type=int, default=20261214, help="Fixed random seed.")
    parser.add_argument(
        "--evaluate-days", type=int, default=30,
        help="Maximum number of generated days to pass to the solver."
    )
    parser.add_argument("--output", default="data", help="Directory for generated data and results.")
    parser.add_argument(
        "--time-limit", type=float, default=5.0,
        help="CP-SAT time limit in seconds for each individual solver call."
    )
    parser.add_argument(
        "--triage-mode", choices=("rules", "llm"), default="rules",
        help="Triage method. The LLM mode requires OPENAI_API_KEY and the optional OpenAI dependency."
    )
    return parser


def evaluate_sample(days, evaluate_days, time_limit, output_dir, triage_mode='rules'):
    """Solve the first N generated days and persist per-day results plus a summary."""
    # Select regimes in a reproducible round-robin order so small samples
    # do not accidentally over-represent whichever regime appears first.
    groups = [group.reset_index(drop=True) for _, group in days.groupby("regime", sort=True)]
    selected_rows = []
    offset = 0
    target_count = min(int(evaluate_days), len(days))
    while len(selected_rows) < target_count:
        added_this_round = False
        for group in groups:
            if offset < len(group):
                selected_rows.append(group.iloc[offset])
                added_this_round = True
                if len(selected_rows) >= target_count:
                    break
        if not added_this_round:
            break
        offset += 1
    selected = pd.DataFrame(selected_rows).reset_index(drop=True)
    rows = []

    for _, meta in selected.iterrows():
        base = {"day_id": str(meta.day_id), "regime": str(meta.regime)}
        try:
            bookings, bays, technicians, _ = generate_workshop_day(
                int(meta.seed), str(meta.regime), str(meta.day_id)
            )
            unavailable_bays = [meta.bay_down] if str(meta.bay_down) else []
            absent_technicians = [meta.absent_technician] if str(meta.absent_technician) else []

            # This limit is forwarded through the orchestration layer to
            # CpSolver.parameters.max_time_in_seconds on every replan attempt.
            result = run_neuro_symbolic_pipeline(
                bookings,
                bays,
                technicians,
                unavailable_bays,
                absent_technicians,
                use_llm=(triage_mode == 'llm'),
                time_limit=float(time_limit),
            )

            solver = result.get("solver", {})
            verification = result.get("verification", {})
            metrics = evaluate_plan(result["plan"], result["enriched_bookings"])
            comparison_bookings = result["enriched_bookings"]
            greedy_plan = greedy_schedule(
                comparison_bookings, bays, technicians, unavailable_bays, absent_technicians
            )
            greedy_metrics = evaluate_plan(greedy_plan, comparison_bookings)
            greedy_verification = verify_schedule(
                greedy_plan, comparison_bookings, bays, technicians,
                unavailable_bays, absent_technicians,
            )
            triage_sources = result["triage"]["source"].value_counts().to_dict()
            llm_fallback_count = int(result["triage"].get("llm_fallback_reason", pd.Series(dtype=object)).notna().sum())
            rows.append({
                **base,
                **metrics,
                "triage_mode_requested": triage_mode,
                "triage_source_counts": json.dumps({str(k): int(v) for k, v in triage_sources.items()}, sort_keys=True),
                "llm_fallback_count": llm_fallback_count,
                "greedy_scheduled": greedy_metrics.get("scheduled"),
                "greedy_escalated": greedy_metrics.get("escalated"),
                "greedy_mean_tardiness_min": greedy_metrics.get("mean_tardiness_min"),
                "greedy_on_time_rate": greedy_metrics.get("on_time_rate"),
                "greedy_verification_valid": bool(greedy_verification.get("valid", False)),
                "greedy_verification_violation_count": greedy_verification.get("violation_count"),
                "cp_sat_scheduled_delta_vs_greedy": (
                    metrics.get("scheduled", 0) - greedy_metrics.get("scheduled", 0)
                ),
                "cp_sat_tardiness_delta_vs_greedy": (
                    metrics.get("mean_tardiness_min") - greedy_metrics.get("mean_tardiness_min")
                    if metrics.get("mean_tardiness_min") is not None
                    and greedy_metrics.get("mean_tardiness_min") is not None else None
                ),
                "solver_status": solver.get("status", "NOT_REPORTED"),
                "solver_attempt_statuses": json.dumps([
                    item.get("solver_status", "NOT_REPORTED")
                    for item in solver.get("replan_history", [])
                ]),
                "solver_calls": int(solver.get("replan_attempts", 1)),
                "final_solver_wall_time_sec": solver.get("wall_time_sec"),
                "total_solver_wall_time_sec": solver.get(
                    "total_solver_wall_time_sec", solver.get("wall_time_sec")
                ),
                "time_limit_seconds_per_solver_call": float(time_limit),
                "verification_valid": bool(verification.get("valid", False)),
                "verification_violation_count": verification.get("violation_count"),
                "publishable": bool(solver.get("publishable", False)),
                "error": "",
            })
        except Exception as exc:
            rows.append({
                **base,
                "triage_mode_requested": triage_mode,
                "triage_source_counts": "{}",
                "llm_fallback_count": None,
                "solver_status": "ERROR",
                "solver_attempt_statuses": "[]",
                "solver_calls": 0,
                "final_solver_wall_time_sec": None,
                "total_solver_wall_time_sec": None,
                "time_limit_seconds_per_solver_call": float(time_limit),
                "verification_valid": False,
                "verification_violation_count": None,
                "greedy_scheduled": None,
                "greedy_escalated": None,
                "greedy_mean_tardiness_min": None,
                "greedy_on_time_rate": None,
                "greedy_verification_valid": False,
                "greedy_verification_violation_count": None,
                "publishable": False,
                "error": f"{type(exc).__name__}: {exc}",
            })
            # Missing OR-Tools is an environment-wide issue; do not repeat the same failure.
            if isinstance(exc, RuntimeError) and "OR-Tools is required" in str(exc):
                break

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    results = pd.DataFrame(rows)
    results.to_csv(output / "benchmark_results_sample.csv", index=False)

    final_statuses = results["solver_status"].value_counts().to_dict() if not results.empty else {}
    attempt_statuses = {}
    if not results.empty:
        for encoded in results.loc[results["solver_status"] != "ERROR", "solver_attempt_statuses"]:
            for status in json.loads(encoded or "[]"):
                attempt_statuses[status] = attempt_statuses.get(status, 0) + 1
    completed_days = int((results["solver_status"] != "ERROR").sum()) if not results.empty else 0
    completed = results[results["solver_status"] != "ERROR"] if not results.empty else results
    regime_comparison = {}
    if not completed.empty:
        comparison_columns = [
            column for column in (
                "scheduled", "escalated", "mean_tardiness_min", "on_time_rate",
                "greedy_scheduled", "greedy_escalated",
                "greedy_mean_tardiness_min", "greedy_on_time_rate",
                "verification_valid", "greedy_verification_valid",
            ) if column in completed.columns
        ]
        for regime_name, group in completed.groupby("regime"):
            regime_comparison[str(regime_name)] = {
                column: (
                    float(group[column].dropna().mean())
                    if group[column].notna().any() else None
                )
                for column in comparison_columns
            }

    triage_source_totals = {}
    if not results.empty:
        for encoded in results.loc[results["solver_status"] != "ERROR", "triage_source_counts"]:
            for source, count in json.loads(encoded or "{}").items():
                triage_source_totals[source] = triage_source_totals.get(source, 0) + int(count)

    summary = {
        "triage_mode_requested": triage_mode,
        "triage_source_totals": triage_source_totals,
        "llm_fallback_count": int(completed["llm_fallback_count"].fillna(0).sum()) if not completed.empty else 0,
        "generated_days": int(len(days)),
        "requested_evaluation_days": int(evaluate_days),
        "evaluation_attempts": int(len(results)),
        "completed_evaluation_days": completed_days,
        "error_count": int(len(results) - completed_days),
        "total_solver_calls": int(completed["solver_calls"].fillna(0).sum()) if not completed.empty else 0,
        "total_solver_wall_time_sec": round(
            float(completed["total_solver_wall_time_sec"].fillna(0).sum()), 6
        ) if not completed.empty else 0.0,
        "time_limit_seconds_per_solver_call": float(time_limit),
        "final_solver_status_counts": {str(key): int(value) for key, value in final_statuses.items()},
        "solver_attempt_status_counts": {str(key): int(value) for key, value in attempt_statuses.items()},
        "mean_metrics_by_regime": regime_comparison,
        "results_file": str(output / "benchmark_results_sample.csv"),
    }
    (output / "benchmark_summary_sample.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    print("\nBenchmark evaluation summary:")
    print(json.dumps(summary, indent=2))
    if not completed.empty:
        print("\nMean metrics by regime:")
        metric_columns = [
            column for column in (
                "scheduled", "escalated", "review_required",
                "mean_tardiness_min", "on_time_rate",
                "greedy_scheduled", "greedy_escalated",
                "greedy_mean_tardiness_min", "greedy_on_time_rate"
            ) if column in completed.columns
        ]
        if metric_columns:
            print(completed.groupby("regime")[metric_columns].mean(numeric_only=True).round(3).to_string())

    return summary


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.days < 1:
        parser.error("--days must be at least 1.")
    if args.evaluate_days < 1:
        parser.error("--evaluate-days must be at least 1.")
    if args.time_limit <= 0:
        parser.error("--time-limit must be greater than 0.")

    days, _, manifest = generate_benchmark(args.output, args.days, args.seed)
    print("Generated dataset manifest:")
    print(json.dumps(manifest, indent=2))

    if args.triage_mode == "llm":
        if not os.getenv("OPENAI_API_KEY"):
            parser.error("--triage-mode llm requires OPENAI_API_KEY; no silent rules-only substitution is performed.")
        try:
            import openai  # noqa: F401
        except ImportError:
            parser.error("--triage-mode llm requires the optional dependency. Install with: pip install -r requirements-llm.txt")

    summary = evaluate_sample(days, args.evaluate_days, args.time_limit, args.output, args.triage_mode)
    if summary["error_count"]:
        raise SystemExit(
            f"Benchmark finished with {summary['error_count']} solver error(s). "
            f"Inspect {Path(args.output) / 'benchmark_results_sample.csv'} for details."
        )


if __name__ == "__main__":
    main()
