import pandas as pd

from src.agents import _attach_triage_recommendations


def test_triage_displacement_candidates_are_passed_to_optimizer():
    bookings = pd.DataFrame([
        {"job_id": "J1", "priority": "CRITICAL"},
        {"job_id": "J2", "priority": "LOW"},
    ])
    triage = pd.DataFrame([
        {
            "job_id": "J1",
            "recommended_priority": "CRITICAL",
            "compensation_tier": "Manager review",
            "rationale": "Urgent repair",
            "recovery_action": "Protect urgent repair",
            "tradeoff_rationale": "Candidate deferral is advisory",
            "displacement_candidate_job_ids": ["J2"],
            "source": "transparent_rules",
        },
        {
            "job_id": "J2",
            "recommended_priority": "LOW",
            "compensation_tier": "None",
            "rationale": "Routine repair",
            "recovery_action": "Retain order",
            "tradeoff_rationale": "No displacement",
            "displacement_candidate_job_ids": [],
            "source": "transparent_rules",
        },
    ])

    enriched = _attach_triage_recommendations(bookings, triage)
    candidate = enriched.set_index("job_id")["negotiation_defer_candidate"].to_dict()

    assert candidate == {"J1": False, "J2": True}
