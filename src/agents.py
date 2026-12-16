"""Closed-loop orchestration with independent verification and bounded replanning."""
from __future__ import annotations

from .triage_agent import triage_bookings
from .optimizer_agent import solve_schedule
from .verification import verify_schedule


def _assignment_feedback(plan, verification):
    """Translate verifier findings into job-specific resource exclusions."""
    invalid_jobs = {
        str(item["job_id"])
        for item in verification.get("violations", [])
        if item.get("job_id") not in (None, "__DATA__")
    }
    if not invalid_jobs or plan.empty:
        return set()

    feedback = set()
    for row in plan.to_dict("records"):
        jid = str(row.get("job_id"))
        if jid in invalid_jobs and row.get("status") == "SCHEDULED":
            bay_id = row.get("bay_id")
            tech_id = row.get("technician_id")
            if bay_id and tech_id:
                feedback.add((jid, bay_id, tech_id))
    return feedback


def _attach_triage_recommendations(bookings, triage):
    """Merge advisory triage outputs and expose proposed deferrals to CP-SAT."""
    columns = [
        "job_id", "recommended_priority", "compensation_tier", "rationale",
        "recovery_action", "tradeoff_rationale",
        "displacement_candidate_job_ids", "source",
    ]
    enriched = bookings.merge(triage[columns], on="job_id", how="left")
    enriched = enriched.rename(columns={"recommended_priority": "triage_priority"})
    candidate_ids = set()
    for value in enriched["displacement_candidate_job_ids"].tolist():
        if isinstance(value, (list, tuple, set)):
            candidate_ids.update(str(item) for item in value)
    enriched["negotiation_defer_candidate"] = enriched["job_id"].astype(str).isin(candidate_ids)
    return enriched


def run_neuro_symbolic_pipeline(
    bookings,
    bays,
    technicians,
    unavailable_bays=None,
    absent_technicians=None,
    use_llm=True,
    time_limit=10,
    max_replans=3,
):
    triage = triage_bookings(bookings, use_llm=use_llm)
    enriched = _attach_triage_recommendations(bookings, triage)

    forbidden_assignments = set()
    replan_history = []
    plan = None
    solver_meta = {}
    verification = {}

    for attempt in range(max(0, int(max_replans)) + 1):
        plan, solver_meta = solve_schedule(
            enriched,
            bays,
            technicians,
            unavailable_bays,
            absent_technicians,
            time_limit,
            forbidden_assignments=forbidden_assignments,
        )
        verification = verify_schedule(
            plan,
            enriched,
            bays,
            technicians,
            unavailable_bays,
            absent_technicians,
        )

        solver_feasible = solver_meta.get("status") in ("OPTIMAL", "FEASIBLE")
        replan_history.append({
            "attempt": attempt + 1,
            "solver_status": solver_meta.get("status"),
            "solver_wall_time_sec": float(solver_meta.get("wall_time_sec") or 0.0),
            "verification_valid": verification["valid"],
            "violation_count": verification["violation_count"],
            "forbidden_assignment_count": len(forbidden_assignments),
        })

        if verification["valid"] and solver_feasible:
            break
        if not solver_feasible or attempt >= max_replans:
            break

        new_feedback = _assignment_feedback(plan, verification) - forbidden_assignments
        if not new_feedback:
            break
        forbidden_assignments.update(new_feedback)

        # Feed the independent verifier's structured findings back to Agent 2.
        # The triage agent may revise urgency/recovery proposals, but it still
        # cannot edit assignments or times; CP-SAT must solve the revised input.
        triage = triage_bookings(
            bookings,
            use_llm=use_llm,
            verifier_feedback=verification.get("violations", []),
        )
        enriched = _attach_triage_recommendations(bookings, triage)

    solver_feasible = solver_meta.get("status") in ("OPTIMAL", "FEASIBLE")
    publishable = bool(verification["valid"] and solver_feasible)
    solver_meta["publishable"] = publishable
    solver_meta["replan_attempts"] = len(replan_history)
    solver_meta["replan_history"] = replan_history
    solver_meta["verifier_feedback_exclusions"] = len(forbidden_assignments)
    solver_meta["negotiation_defer_candidate_count"] = int(enriched["negotiation_defer_candidate"].sum())
    solver_meta["total_solver_wall_time_sec"] = round(
        sum(item["solver_wall_time_sec"] for item in replan_history), 6
    )

    if not publishable and not plan.empty:
        plan = plan.copy()
        plan["status"] = "REVIEW_REQUIRED"

    return {
        "triage": triage,
        "enriched_bookings": enriched,
        "plan": plan,
        "solver": solver_meta,
        "verification": verification,
    }
