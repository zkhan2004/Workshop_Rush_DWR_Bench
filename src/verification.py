"""Independent hard-constraint verifier for Workshop Rush schedules.

The verifier deliberately does not trust solver metadata. It audits schedule
completeness, assignments, resource compatibility, time windows, durations,
and resource overlaps using the original booking/resource tables.
"""
from __future__ import annotations

import math
import pandas as pd


def _as_int(value, default=None):
    try:
        if pd.isna(value):
            return default
        number = float(value)
        if not math.isfinite(number) or not number.is_integer():
            return default
        return int(number)
    except (TypeError, ValueError):
        return default


def verify_schedule(
    plan,
    bookings,
    bays,
    technicians,
    unavailable_bays=None,
    absent_technicians=None,
    workshop_horizon=600,
):
    unavailable_bays = set(unavailable_bays or [])
    absent_technicians = set(absent_technicians or [])

    required_plan = {
        "job_id", "status", "bay_id", "technician_id",
        "start_min", "end_min", "duration_min",
    }
    required_bookings = {
        "job_id", "required_skill", "duration_min",
    }
    required_bays = {"bay_id", "equipment"}
    required_technicians = {
        "tech_id", "skills", "shift_start", "shift_end",
    }

    violations = []

    def add(job_id, rule, **details):
        item = {"job_id": str(job_id), "rule": rule}
        item.update(details)
        violations.append(item)

    for name, frame, required in (
        ("plan", plan, required_plan),
        ("bookings", bookings, required_bookings),
        ("bays", bays, required_bays),
        ("technicians", technicians, required_technicians),
    ):
        missing_columns = sorted(required - set(frame.columns))
        if missing_columns:
            add("__DATA__", "missing_columns", table=name, columns=missing_columns)

    if any(v["rule"] == "missing_columns" for v in violations):
        return {
            "valid": False,
            "violation_count": len(violations),
            "violations": violations,
            "scheduled_count": 0,
            "escalated_count": 0,
            "booking_count": int(len(bookings)),
            "decision_count": int(len(plan)),
            "completeness_rate": 0.0 if len(bookings) else 1.0,
        }

    if bookings["job_id"].duplicated().any():
        for jid in bookings.loc[bookings["job_id"].duplicated(), "job_id"]:
            add(jid, "duplicate_booking_id")

    jobs = bookings.drop_duplicates("job_id", keep="first").set_index("job_id").to_dict("index")
    baymap = bays.drop_duplicates("bay_id", keep="first").set_index("bay_id").to_dict("index")
    techmap = technicians.drop_duplicates("tech_id", keep="first").set_index("tech_id").to_dict("index")

    if plan["job_id"].duplicated().any():
        for jid in plan.loc[plan["job_id"].duplicated(), "job_id"]:
            add(jid, "duplicate_job_decision")

    plan_ids = set(plan["job_id"])
    booking_ids = set(bookings["job_id"])

    for jid in sorted(booking_ids - plan_ids, key=str):
        add(jid, "missing_job_decision")
    for jid in sorted(plan_ids - booking_ids, key=str):
        add(jid, "unknown_job")

    allowed_statuses = {"SCHEDULED", "ESCALATED"}
    for row in plan.to_dict("records"):
        jid = row["job_id"]
        status = str(row["status"]).upper()

        if status not in allowed_statuses:
            add(jid, "invalid_job_status", status=status)
            continue
        if jid not in jobs:
            continue

        if status == "ESCALATED":
            continue

        job = jobs[jid]
        bay_id = row["bay_id"]
        tech_id = row["technician_id"]
        bay = baymap.get(bay_id)
        tech = techmap.get(tech_id)

        start = _as_int(row["start_min"])
        end = _as_int(row["end_min"])
        assigned_duration = _as_int(row["duration_min"])
        expected_duration = _as_int(job.get("duration_min"))
        release = _as_int(job.get("release_min"), 0)

        if start is None or end is None:
            add(jid, "invalid_time_value")
            continue
        if end <= start:
            add(jid, "non_positive_interval", start_min=start, end_min=end)
        if assigned_duration is None or assigned_duration != expected_duration:
            add(jid, "duration_mismatch", expected=expected_duration, actual=assigned_duration)
        if end - start != expected_duration:
            add(jid, "interval_duration_mismatch", expected=expected_duration, actual=end - start)
        if start < release:
            add(jid, "job_release_window", release_min=release, start_min=start)
        if start < 0 or end > workshop_horizon:
            add(jid, "workshop_window", start_min=start, end_min=end, horizon=workshop_horizon)

        skill = job["required_skill"]
        if bay is None:
            add(jid, "unknown_bay", bay_id=str(bay_id))
        elif skill not in (bay["equipment"] or []):
            add(jid, "bay_equipment", bay_id=str(bay_id), required_skill=skill)

        if tech is None:
            add(jid, "unknown_technician", technician_id=str(tech_id))
        else:
            if skill not in (tech["skills"] or []):
                add(jid, "technician_skill", technician_id=str(tech_id), required_skill=skill)
            shift_start = _as_int(tech["shift_start"], 0)
            shift_end = _as_int(tech["shift_end"], workshop_horizon)
            if start < shift_start or end > shift_end:
                add(jid, "shift_window", technician_id=str(tech_id))

        if bay_id in unavailable_bays:
            add(jid, "bay_offline", bay_id=str(bay_id))
        if tech_id in absent_technicians:
            add(jid, "technician_absent", technician_id=str(tech_id))

    scheduled = plan[plan["status"].astype(str).str.upper() == "SCHEDULED"].copy()

    # Check resource overlaps independently for bays and technicians.
    for resource, rule in (("bay_id", "bay_overlap"), ("technician_id", "technician_overlap")):
        valid_rows = scheduled.dropna(subset=["start_min", "end_min"]).sort_values("start_min")
        for resource_id, group in valid_rows.groupby(resource, dropna=False):
            previous_end = None
            previous_job = None
            for row in group.to_dict("records"):
                start = _as_int(row["start_min"])
                end = _as_int(row["end_min"])
                if start is None or end is None:
                    continue
                if previous_end is not None and start < previous_end:
                    add(row["job_id"], rule, resource=str(resource_id), overlaps_with=str(previous_job))
                if previous_end is None or end > previous_end:
                    previous_end = end
                    previous_job = row["job_id"]

    scheduled_count = int((plan["status"].astype(str).str.upper() == "SCHEDULED").sum())
    escalated_count = int((plan["status"].astype(str).str.upper() == "ESCALATED").sum())
    decided_count = int(len(set(plan["job_id"]) & booking_ids))
    completeness = decided_count / len(booking_ids) if booking_ids else 1.0

    return {
        "valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "scheduled_count": scheduled_count,
        "escalated_count": escalated_count,
        "booking_count": int(len(bookings)),
        "decision_count": decided_count,
        "completeness_rate": round(completeness, 4),
    }
