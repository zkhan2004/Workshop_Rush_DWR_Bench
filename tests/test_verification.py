import pandas as pd

from src.verification import verify_schedule


def _resources():
    bookings = pd.DataFrame([{
        "job_id": "J1", "required_skill": "general",
        "duration_min": 60, "release_min": 0, "due_min": 120,
    }])
    bays = pd.DataFrame([{"bay_id": "B1", "equipment": ["general"]}])
    techs = pd.DataFrame([{
        "tech_id": "T1", "skills": ["general"],
        "shift_start": 0, "shift_end": 600,
    }])
    return bookings, bays, techs


def _valid_plan():
    return pd.DataFrame([{
        "job_id": "J1", "status": "SCHEDULED",
        "bay_id": "B1", "technician_id": "T1",
        "start_min": 10, "end_min": 70, "duration_min": 60,
    }])


def test_valid_schedule_passes_independent_verification():
    bookings, bays, techs = _resources()
    result = verify_schedule(_valid_plan(), bookings, bays, techs)
    assert result["valid"]
    assert result["violation_count"] == 0
    assert result["completeness_rate"] == 1.0


def test_empty_plan_is_invalid_when_bookings_are_undecided():
    bookings, bays, techs = _resources()
    plan = pd.DataFrame(columns=[
        "job_id", "status", "bay_id", "technician_id",
        "start_min", "end_min", "duration_min",
    ])
    result = verify_schedule(plan, bookings, bays, techs)
    assert not result["valid"]
    assert any(v["rule"] == "missing_job_decision" for v in result["violations"])


def test_empty_plan_is_valid_for_empty_booking_set():
    bookings, bays, techs = _resources()
    bookings = bookings.iloc[0:0]
    plan = pd.DataFrame(columns=[
        "job_id", "status", "bay_id", "technician_id",
        "start_min", "end_min", "duration_min",
    ])
    assert verify_schedule(plan, bookings, bays, techs)["valid"]


def test_verifier_flags_incompatible_bay():
    bookings, bays, techs = _resources()
    bookings.loc[0, "required_skill"] = "ev_high_voltage"
    result = verify_schedule(_valid_plan(), bookings, bays, techs)
    assert not result["valid"]
    assert any(v["rule"] == "bay_equipment" for v in result["violations"])


def test_verifier_flags_duration_mismatch():
    bookings, bays, techs = _resources()
    plan = _valid_plan()
    plan.loc[0, "duration_min"] = 45
    result = verify_schedule(plan, bookings, bays, techs)
    assert not result["valid"]
    assert any(v["rule"] == "duration_mismatch" for v in result["violations"])


def test_verifier_flags_missing_release_constraint():
    bookings, bays, techs = _resources()
    bookings.loc[0, "release_min"] = 30
    result = verify_schedule(_valid_plan(), bookings, bays, techs)
    assert not result["valid"]
    assert any(v["rule"] == "job_release_window" for v in result["violations"])


def test_verifier_flags_out_of_service_resources():
    bookings, bays, techs = _resources()
    result = verify_schedule(
        _valid_plan(), bookings, bays, techs,
        unavailable_bays=["B1"], absent_technicians=["T1"],
    )
    rules = {v["rule"] for v in result["violations"]}
    assert {"bay_offline", "technician_absent"} <= rules


def test_verifier_flags_overlapping_assignments():
    bookings, bays, techs = _resources()
    second = bookings.copy()
    second["job_id"] = "J2"
    bookings = pd.concat([bookings, second], ignore_index=True)
    second_plan = _valid_plan().copy()
    second_plan["job_id"] = "J2"
    plan = pd.concat([_valid_plan(), second_plan], ignore_index=True)
    result = verify_schedule(plan, bookings, bays, techs)
    rules = {v["rule"] for v in result["violations"]}
    assert "bay_overlap" in rules
    assert "technician_overlap" in rules
