import pandas as pd

from src.triage_agent import triage_bookings


def test_urgent_booking_receives_portfolio_tradeoff_proposal():
    bookings = pd.DataFrame([
        {
            "job_id": "EV-1", "priority": "NORMAL",
            "advisor_notes": "High-voltage battery warning; vehicle cannot be driven.",
            "customer_tier": "standard", "parts_delayed": False,
            "due_min": 120, "release_min": 0, "duration_min": 60,
        },
        {
            "job_id": "LOW-1", "priority": "LOW",
            "advisor_notes": "Customer can collect later today.",
            "customer_tier": "standard", "parts_delayed": False,
            "due_min": 500, "release_min": 0, "duration_min": 45,
        },
    ])

    decisions = triage_bookings(bookings, use_llm=False).set_index("job_id")
    urgent = decisions.loc["EV-1"]

    assert urgent["recommended_priority"] == "CRITICAL"
    assert "LOW-1" in urgent["displacement_candidate_job_ids"]
    assert "CP-SAT" in urgent["recovery_action"]
    assert urgent["source"] == "transparent_rules"
