"""Closed-loop neuro-symbolic orchestration."""
from .triage_agent import triage_bookings
from .optimizer_agent import solve_schedule
from .verification import verify_schedule

def run_neuro_symbolic_pipeline(bookings,bays,technicians,unavailable_bays=None,absent_technicians=None,use_llm=True,time_limit=10):
    triage=triage_bookings(bookings,use_llm=use_llm)
    enriched=bookings.merge(triage[["job_id","recommended_priority","compensation_tier","rationale","source"]],on="job_id",how="left")
    enriched=enriched.rename(columns={"recommended_priority":"triage_priority"})
    plan,solver_meta=solve_schedule(enriched,bays,technicians,unavailable_bays,absent_technicians,time_limit)
    verification=verify_schedule(plan,enriched,bays,technicians,unavailable_bays,absent_technicians)
    # Fail closed: an invalid plan is not approved or exported.
    solver_feasible=solver_meta.get("status") in ("OPTIMAL","FEASIBLE")
    if not verification["valid"] or not solver_feasible:
        solver_meta["publishable"]=False
        if not plan.empty: plan["status"]="REVIEW_REQUIRED"
    else: solver_meta["publishable"]=True
    return {"triage":triage,"enriched_bookings":enriched,"plan":plan,"solver":solver_meta,"verification":verification}
