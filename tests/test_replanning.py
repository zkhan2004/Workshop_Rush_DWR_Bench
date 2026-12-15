import pandas as pd

from src import agents


def test_pipeline_replans_after_verifier_feedback(monkeypatch):
    bookings = pd.DataFrame([{
        "job_id": "J1", "priority": "NORMAL",
        "required_skill": "general", "duration_min": 30,
    }])
    bays = pd.DataFrame([{"bay_id": "B1", "equipment": ["general"]}])
    technicians = pd.DataFrame([{
        "tech_id": "T1", "skills": ["general"],
        "shift_start": 0, "shift_end": 600,
    }])

    monkeypatch.setattr(
        agents,
        "triage_bookings",
        lambda frame, use_llm, verifier_feedback=None: pd.DataFrame([{
            "job_id": "J1", "recommended_priority": "NORMAL",
            "compensation_tier": "None", "rationale": "Test",
            "recovery_action": "Test recovery", "tradeoff_rationale": "Test trade-off",
            "displacement_candidate_job_ids": [], "source": "test",
        }]),
    )

    calls = []

    def fake_solve(*args, forbidden_assignments=None, **kwargs):
        calls.append(set(forbidden_assignments or []))
        plan = pd.DataFrame([{
            "job_id": "J1", "status": "SCHEDULED",
            "bay_id": "B1", "technician_id": "T1",
            "start_min": 0, "end_min": 30, "duration_min": 30,
        }])
        return plan, {"status": "OPTIMAL", "wall_time_sec": 0.25}

    verification_calls = {"count": 0}

    def fake_verify(*args, **kwargs):
        verification_calls["count"] += 1
        if verification_calls["count"] == 1:
            return {
                "valid": False, "violation_count": 1,
                "violations": [{"job_id": "J1", "rule": "test_feedback"}],
            }
        return {"valid": True, "violation_count": 0, "violations": []}

    monkeypatch.setattr(agents, "solve_schedule", fake_solve)
    monkeypatch.setattr(agents, "verify_schedule", fake_verify)

    result = agents.run_neuro_symbolic_pipeline(
        bookings, bays, technicians, use_llm=False, max_replans=2
    )

    assert len(calls) == 2
    assert calls[0] == set()
    assert ("J1", "B1", "T1") in calls[1]
    assert result["solver"]["publishable"]
    assert result["solver"]["replan_attempts"] == 2


    assert result["solver"]["total_solver_wall_time_sec"] == 0.5
    assert result["solver"]["replan_history"][0]["solver_wall_time_sec"] == 0.25
