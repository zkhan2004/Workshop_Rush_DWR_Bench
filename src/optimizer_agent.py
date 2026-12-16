
"""Agent 1: CP-SAT neuro-symbolic scheduling optimizer.

Supports optional job assignments, priority-weighted escalation,
hard resource constraints and independent schedule verification.
"""

from __future__ import annotations

import pandas as pd


PRIORITY_WEIGHT = {
    "CRITICAL": 1000,
    "HIGH": 100,
    "NORMAL": 10,
    "LOW": 1
}


def solve_schedule(
    bookings,
    bays,
    technicians,
    unavailable_bays=None,
    absent_technicians=None,
    time_limit=10,
    forbidden_assignments=None
):
    try:
        from ortools.sat.python import cp_model
    except ImportError as exc:
        raise RuntimeError(
            "OR-Tools is required. Install with: pip install ortools"
        ) from exc

    unavailable_bays = set(unavailable_bays or [])
    absent_technicians = set(absent_technicians or [])
    forbidden_assignments = set(forbidden_assignments or [])

    model = cp_model.CpModel()
    horizon = 600

    bay_records = bays.to_dict("records")
    tech_records = technicians.to_dict("records")

    bay_intervals = {
        b["bay_id"]: [] for b in bay_records
    }

    tech_intervals = {
        t["tech_id"]: [] for t in tech_records
    }

    choices = {}
    scheduled_vars = {}
    end_vars = {}
    objective = []

    # Create optional assignments for every booking.
    for row in bookings.to_dict("records"):

        jid = str(row["job_id"])
        duration = int(row["duration_min"])

        if duration <= 0 or duration > horizon:
            raise ValueError(
                f"Invalid duration for job {jid}: {duration}"
            )

        release = int(row.get("release_min", 0))
        due = int(row.get("due_min", horizon))

        skill = str(row["required_skill"])

        priority = str(
            row.get(
                "triage_priority",
                row.get("priority", "NORMAL")
            )
        ).upper()

        weight = PRIORITY_WEIGHT.get(priority, 10)
        # Agent 2's portfolio negotiation is advisory: proposed lower-priority
        # candidates receive a modestly reduced deferral penalty. Hard resource,
        # skill, shift and non-overlap constraints remain unchanged.
        if bool(row.get("negotiation_defer_candidate", False)):
            weight = max(1, weight // 2)

        compatible_bays = [
            b for b in bay_records
            if skill in b["equipment"]
            and b["bay_id"] not in unavailable_bays
        ]

        compatible_techs = [
            t for t in tech_records
            if skill in t["skills"]
            and t["tech_id"] not in absent_technicians
        ]

        local_choices = []

        # Generate compatible bay-technician combinations.
        for bay in compatible_bays:

            for tech in compatible_techs:
                if (jid, bay['bay_id'], tech['tech_id']) in forbidden_assignments:
                    continue

                lo = max(
                    release,
                    int(tech["shift_start"])
                )

                hi = min(
                    horizon - duration,
                    int(tech["shift_end"]) - duration
                )

                if hi < lo:
                    continue

                suffix = (
                    f"{jid}_{bay['bay_id']}_{tech['tech_id']}"
                )

                present = model.NewBoolVar(
                    "present_" + suffix
                )

                start = model.NewIntVar(
                    lo, hi, "start_" + suffix
                )

                end = model.NewIntVar(
                    lo + duration,
                    hi + duration,
                    "end_" + suffix
                )

                interval = model.NewOptionalIntervalVar(
                    start,
                    duration,
                    end,
                    present,
                    "interval_" + suffix
                )

                bay_intervals[bay["bay_id"]].append(
                    interval
                )

                tech_intervals[tech["tech_id"]].append(
                    interval
                )

                local_choices.append(
                    (
                        present,
                        start,
                        end,
                        bay["bay_id"],
                        tech["tech_id"]
                    )
                )

        choices[jid] = local_choices

        # A job can be scheduled at most once,
        # or escalated when it cannot be accommodated.
        scheduled = model.NewBoolVar(
            "scheduled_" + jid
        )

        scheduled_vars[jid] = scheduled

        presences = [
            choice[0] for choice in local_choices
        ]

        model.Add(
            sum(presences) == scheduled
        )

        # Job-level start and end variables.
        job_start = model.NewIntVar(
            0, horizon, "job_start_" + jid
        )

        job_end = model.NewIntVar(
            0, horizon, "job_end_" + jid
        )

        for present, start, end, _, _ in local_choices:

            model.Add(
                job_start == start
            ).OnlyEnforceIf(present)

            model.Add(
                job_end == end
            ).OnlyEnforceIf(present)

        # Unscheduled jobs have no active time interval.
        model.Add(
            job_start == 0
        ).OnlyEnforceIf(scheduled.Not())

        model.Add(
            job_end == 0
        ).OnlyEnforceIf(scheduled.Not())

        end_vars[jid] = job_end

        # Tardiness is only relevant for scheduled jobs.
        late = model.NewIntVar(
            0, horizon, "tardiness_" + jid
        )

        model.Add(
            late >= job_end - due
        ).OnlyEnforceIf(scheduled)

        model.Add(
            late == 0
        ).OnlyEnforceIf(scheduled.Not())

        # Strongly penalise escalation, weighted by priority.
        escalation_penalty = 1_000_000 * weight

        objective.append(
            escalation_penalty * (1 - scheduled)
        )

        # Minimise weighted tardiness.
        objective.append(
            weight * late
        )

    # Prevent overlapping jobs in each bay.
    for intervals in bay_intervals.values():

        if len(intervals) > 1:
            model.AddNoOverlap(intervals)

    # Prevent technicians from working on overlapping jobs.
    for intervals in tech_intervals.values():

        if len(intervals) > 1:
            model.AddNoOverlap(intervals)

    # Minimise overall schedule completion time.
    makespan = model.NewIntVar(
        0, horizon, "makespan"
    )

    if end_vars:
        model.AddMaxEquality(
            makespan,
            list(end_vars.values())
        )

        objective.append(makespan)

    # Optimisation objective:
    # 1. Avoid unnecessary escalations.
    # 2. Give greater importance to high-priority jobs.
    # 3. Reduce tardiness.
    # 4. Reduce overall makespan.

    if objective:
        model.Minimize(sum(objective))

    # Run CP-SAT.
    solver = cp_model.CpSolver()

    solver.parameters.max_time_in_seconds = float(
        time_limit
    )

    solver.parameters.num_search_workers = 8
    solver.parameters.random_seed = 0

    status = solver.Solve(model)
    status_name = solver.StatusName(status)

    # Do not present an unproven solution as a valid schedule.
    if status not in (
        cp_model.OPTIMAL,
        cp_model.FEASIBLE
    ):

        return pd.DataFrame(), {
            "status": status_name,
            "objective": None,
            "solver": "OR-Tools CP-SAT",
            "wall_time_sec": solver.WallTime(),
            "publishable": False
        }

    # Extract the selected schedule.
    rows = []

    for row in bookings.to_dict("records"):

        jid = str(row["job_id"])

        priority = row.get(
            "triage_priority",
            row.get("priority", "NORMAL")
        )

        selected = next(
            (
                choice
                for choice in choices[jid]
                if solver.Value(choice[0]) == 1
            ),
            None
        )

        if selected is None:

            has_candidates = bool(choices[jid])

            reason = (
                "Job was not selected by the optimiser "
                "under competing scheduling priorities."
                if has_candidates
                else
                "No compatible available bay, technician "
                "or shift combination."
            )

            rows.append({
                "job_id": jid,
                "status": "ESCALATED",
                "bay_id": "",
                "technician_id": "",
                "start_min": None,
                "end_min": None,
                "duration_min": int(row["duration_min"]),
                "priority": priority,
                "reason": reason
            })

            continue

        _, start, end, bay_id, tech_id = selected

        start_value = solver.Value(start)
        end_value = solver.Value(end)

        rows.append({
            "job_id": jid,
            "status": "SCHEDULED",
            "bay_id": bay_id,
            "technician_id": tech_id,
            "start_min": start_value,
            "end_min": end_value,
            "duration_min": end_value - start_value,
            "priority": priority,
            "reason": (
                "Assigned by CP-SAT under equipment, "
                "skill, shift and non-overlap constraints."
            )
        })

    plan = pd.DataFrame(rows)

    return plan, {
        "status": status_name,
        "objective": solver.ObjectiveValue(),
        "solver": "OR-Tools CP-SAT",
        "wall_time_sec": solver.WallTime(),
        "publishable": True
    }
