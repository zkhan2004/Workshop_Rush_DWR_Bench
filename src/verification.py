
import pandas as pd


def verify_schedule(
    plan,
    bookings,
    bays,
    technicians,
    unavailable_bays=None,
    absent_technicians=None
):
    unavailable_bays = set(unavailable_bays or [])
    absent_technicians = set(absent_technicians or [])

    jobs = bookings.set_index("job_id").to_dict("index")
    baymap = bays.set_index("bay_id").to_dict("index")
    techmap = technicians.set_index("tech_id").to_dict("index")

    violations = []

    # Handle empty plans safely.
    if plan.empty:
        return {
            "valid": True,
            "violation_count": 0,
            "violations": [],
            "scheduled_count": 0,
            "escalated_count": 0
        }

    # Identify scheduled jobs.
    scheduled = plan[
        plan["status"] == "SCHEDULED"
    ].copy()

    # Check duplicate assignments.
    duplicates = plan.loc[
        plan["job_id"].duplicated(),
        "job_id"
    ].tolist()

    for jid in duplicates:
        violations.append({
            "job_id": jid,
            "rule": "duplicate_job_assignment"
        })

    # Check missing job decisions.
    missing = set(bookings["job_id"]) - set(plan["job_id"])

    for jid in sorted(missing):
        violations.append({
            "job_id": jid,
            "rule": "missing_job_decision"
        })

    # Check unknown jobs.
    unknown = set(plan["job_id"]) - set(bookings["job_id"])

    for jid in sorted(unknown):
        violations.append({
            "job_id": jid,
            "rule": "unknown_job"
        })

    # Validate individual scheduled assignments.
    for r in scheduled.to_dict("records"):

        jid = r["job_id"]

        # Avoid errors for unknown job IDs.
        if jid not in jobs:
            continue

        j = jobs[jid]

        bay_id = r["bay_id"]
        tech_id = r["technician_id"]

        b = baymap.get(bay_id)
        t = techmap.get(tech_id)

        # Bay equipment compatibility.
        if not b or j["required_skill"] not in b["equipment"]:
            violations.append({
                "job_id": jid,
                "rule": "bay_equipment"
            })

        # Technician skill compatibility.
        if not t or j["required_skill"] not in t["skills"]:
            violations.append({
                "job_id": jid,
                "rule": "technician_skill"
            })

        # Bay availability.
        if bay_id in unavailable_bays:
            violations.append({
                "job_id": jid,
                "rule": "bay_offline"
            })

        # Technician availability.
        if tech_id in absent_technicians:
            violations.append({
                "job_id": jid,
                "rule": "technician_absent"
            })

        # Technician shift constraints.
        if t and (
            r["start_min"] < t["shift_start"]
            or r["end_min"] > t["shift_end"]
        ):
            violations.append({
                "job_id": jid,
                "rule": "shift_window"
            })

        # Workshop operating window and job release.
        if (
            r["start_min"] < j.get("release_min", 0)
            or r["end_min"] > 600
        ):
            violations.append({
                "job_id": jid,
                "rule": "workshop_window_or_release"
            })

    # Check resource overlaps.
    for resource, rule in [
        ("bay_id", "bay_overlap"),
        ("technician_id", "technician_overlap")
    ]:

        for rid, group in scheduled.sort_values(
            "start_min"
        ).groupby(resource):

            previous_end = None

            for r in group.to_dict("records"):

                if (
                    previous_end is not None
                    and r["start_min"] < previous_end
                ):
                    violations.append({
                        "job_id": r["job_id"],
                        "rule": rule,
                        "resource": rid
                    })

                previous_end = max(
                    previous_end or r["end_min"],
                    r["end_min"]
                )

    return {
        "valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "scheduled_count": int(len(scheduled)),
        "escalated_count": int(
            (plan["status"] == "ESCALATED").sum()
        )
    }
