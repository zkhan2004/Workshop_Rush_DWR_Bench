
"""Independent post-solve verifier: never trusts the optimizer or LLM blindly."""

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

    # Identify scheduled jobs safely, including when the plan is empty.
    scheduled = (
        plan[plan.status == "SCHEDULED"].copy()
        if not plan.empty
        else pd.DataFrame()
    )

    # Check duplicate, missing and unknown job assignments.
    if not plan.empty:
        duplicates = plan.job_id[plan.job_id.duplicated()].tolist()

        for jid in duplicates:
            violations.append({
                "job_id": jid,
                "rule": "duplicate_job_assignment"
            })

        missing = set(bookings.job_id) - set(plan.job_id)

        for jid in sorted(missing):
            violations.append({
                "job_id": jid,
                "rule": "missing_job_decision"
            })

        unknown = set(plan.job_id) - set(bookings.job_id)

        for jid in sorted(unknown):
            violations.append({
                "job_id": jid,
                "rule": "unknown_job"
            })

    else:
        for jid in bookings.job_id.tolist():
            violations.append({
                "job_id": jid,
                "rule": "missing_job_decision"
            })

    # Check individual scheduling constraints.
    for r in scheduled.to_dict("records"):

        jid = r["job_id"]
        j = jobs[jid]

        b = baymap.get(r["bay_id"])
        t = techmap.get(r["technician_id"])

        if not b or j["required_skill"] not in b["equipment"]:
            violations.append({
                "job_id": jid,
                "rule": "bay_equipment"
            })

        if not t or j["required_skill"] not in t["skills"]:
            violations.append({
                "job_id": jid,
                "rule": "technician_skill"
            })

        if r["bay_id"] in unavailable_bays:
            violations.append({
                "job_id": jid,
                "rule": "bay_offline"
            })

        if r["technician_id"] in absent_technicians:
            violations.append({
                "job_id": jid,
                "rule": "technician_absent"
            })

        if t and (
            r["start_min"] < t["shift_start"]
            or r["end_min"] > t["shift_end"]
        ):
            violations.append({
                "job_id": jid,
                "rule": "shift_window"
            })

        if (
            r["start_min"] < j.get("release_min", 0)
            or r["end_min"] > 600
        ):
            violations.append({
                "job_id": jid,
                "rule": "workshop_window_or_release"
            })

    # Check bay and technician overlaps.
    # The empty-plan guard prevents KeyError when no jobs are scheduled.
    if not scheduled.empty:

        for resource, col in [
            ("bay_id", "bay_overlap"),
            ("technician_id", "technician_overlap")
        ]:

            for rid, g in scheduled.sort_values("start_min").groupby(resource):

                prev = None

                for r in g.to_dict("records"):

                    if prev and r["start_min"] < prev["end_min"]:
                        violations.append({
                            "job_id": r["job_id"],
                            "rule": col,
                            "resource": rid
                        })

                    if prev is None or r["end_min"] > prev["end_min"]:
                        prev = r

    # Return independent verification results.
    return {
        "valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "scheduled_count": int(len(scheduled)),
        "escalated_count": (
            int((plan.status == "ESCALATED").sum())
            if not plan.empty
            else 0
        )
    }
