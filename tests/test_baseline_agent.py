import pandas as pd

from src.baseline_agent import greedy_schedule
from src.verification import verify_schedule


def test_greedy_baseline_respects_hard_constraints_and_disruptions():
    bookings = pd.DataFrame([
        {"job_id": "J1", "priority": "CRITICAL", "required_skill": "general",
         "duration_min": 60, "release_min": 0, "due_min": 120},
        {"job_id": "J2", "priority": "NORMAL", "required_skill": "ev",
         "duration_min": 45, "release_min": 0, "due_min": 180},
    ])
    bays = pd.DataFrame([
        {"bay_id": "B1", "equipment": ["general"]},
        {"bay_id": "B2", "equipment": ["ev"]},
    ])
    techs = pd.DataFrame([
        {"tech_id": "T1", "skills": ["general"], "shift_start": 0, "shift_end": 600},
        {"tech_id": "T2", "skills": ["ev"], "shift_start": 0, "shift_end": 600},
    ])

    plan = greedy_schedule(bookings, bays, techs, unavailable_bays=["B2"])
    audit = verify_schedule(plan, bookings, bays, techs, unavailable_bays=["B2"])

    assert audit["valid"]
    assert plan.set_index("job_id").loc["J1", "status"] == "SCHEDULED"
    assert plan.set_index("job_id").loc["J2", "status"] == "ESCALATED"
