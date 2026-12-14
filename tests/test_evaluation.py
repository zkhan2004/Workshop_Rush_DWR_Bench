import pandas as pd

from src.evaluation import evaluate_plan


def test_evaluation_counts_review_required_separately():
    plan = pd.DataFrame([
        {"job_id": "J1", "status": "SCHEDULED", "end_min": 70},
        {"job_id": "J2", "status": "REVIEW_REQUIRED", "end_min": None},
        {"job_id": "J3", "status": "ESCALATED", "end_min": None},
    ])
    bookings = pd.DataFrame([
        {"job_id": "J1", "due_min": 60},
        {"job_id": "J2", "due_min": 90},
        {"job_id": "J3", "due_min": 90},
    ])

    result = evaluate_plan(plan, bookings)

    assert result["scheduled"] == 1
    assert result["escalated"] == 1
    assert result["review_required"] == 1
    assert result["mean_tardiness_min"] == 10.0
    assert result["on_time_rate"] == 0.0


def test_empty_plan_is_reported_as_review_required_not_escalated():
    bookings = pd.DataFrame([
        {"job_id": "J1", "due_min": 90},
        {"job_id": "J2", "due_min": 120},
    ])

    result = evaluate_plan(pd.DataFrame(), bookings)

    assert result["scheduled"] == 0
    assert result["escalated"] == 0
    assert result["review_required"] == 2
    assert result["mean_tardiness_min"] is None
    assert result["on_time_rate"] is None
