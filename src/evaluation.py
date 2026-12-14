"""Transparent per-plan metrics; verification findings come from the independent verifier."""
import pandas as pd


def evaluate_plan(plan, bookings):
    """Return schedule outcomes without labelling all scheduled jobs as 'moved'."""
    if plan.empty:
        return {
            "scheduled": 0,
            "escalated": 0,
            "review_required": int(len(bookings)),
            "mean_tardiness_min": None,
            "on_time_rate": None,
        }

    merged = plan.merge(bookings[["job_id", "due_min"]], on="job_id", how="left")
    statuses = merged["status"].astype(str).str.upper()
    scheduled = merged[statuses == "SCHEDULED"]
    tardiness = (
        pd.to_numeric(scheduled["end_min"], errors="coerce")
        - pd.to_numeric(scheduled["due_min"], errors="coerce")
    ).clip(lower=0)

    return {
        "scheduled": int((statuses == "SCHEDULED").sum()),
        "escalated": int((statuses == "ESCALATED").sum()),
        "review_required": int((statuses == "REVIEW_REQUIRED").sum()),
        "mean_tardiness_min": round(float(tardiness.mean()), 2) if tardiness.notna().any() else None,
        "on_time_rate": round(float((tardiness == 0).mean()), 4) if tardiness.notna().any() else None,
    }
