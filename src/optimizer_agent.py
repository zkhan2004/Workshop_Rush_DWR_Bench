"""Agent 1: CP-SAT symbolic optimizer with optional intervals and hard constraints."""
from __future__ import annotations
import pandas as pd

PRIORITY_WEIGHT={"CRITICAL":1000,"HIGH":100,"NORMAL":10,"LOW":1}

def solve_schedule(bookings, bays, technicians, unavailable_bays=None, absent_technicians=None, time_limit=10):
    try:
        from ortools.sat.python import cp_model
    except ImportError as exc:
        raise RuntimeError("OR-Tools is required. Install with: pip install ortools") from exc
    unavailable_bays=set(unavailable_bays or []); absent_technicians=set(absent_technicians or [])
    model=cp_model.CpModel(); horizon=600
    bay_records=bays.to_dict("records"); tech_records=technicians.to_dict("records")
    bay_intervals={b["bay_id"]:[] for b in bay_records}; tech_intervals={t["tech_id"]:[] for t in tech_records}
    assignments={}; start_vars={}; end_vars={}; tardiness_vars={}; choices={}
    for row in bookings.to_dict("records"):
        jid=str(row["job_id"]); duration=int(row["duration_min"]); release=int(row.get("release_min",0)); due=int(row.get("due_min",horizon))
        skill=str(row["required_skill"]); compatible_bays=[b for b in bay_records if skill in b["equipment"] and b["bay_id"] not in unavailable_bays]
        compatible_techs=[t for t in tech_records if skill in t["skills"] and t["tech_id"] not in absent_technicians]
        starts=[]; ends=[]; presences=[]; local=[]
        for bay in compatible_bays:
            for tech in compatible_techs:
                lo=max(release,int(tech["shift_start"])); hi=min(horizon-duration,int(tech["shift_end"])-duration)
                if hi < lo: continue
                suffix=f"{jid}_{bay['bay_id']}_{tech['tech_id']}"
                present=model.NewBoolVar("p_"+suffix); start=model.NewIntVar(lo,hi,"s_"+suffix); end=model.NewIntVar(lo+duration,hi+duration,"e_"+suffix)
                interval=model.NewOptionalIntervalVar(start,duration,end,present,"i_"+suffix)
                bay_intervals[bay["bay_id"]].append(interval); tech_intervals[tech["tech_id"]].append(interval)
                starts.append(start); ends.append(end); presences.append(present); local.append((present,start,end,bay["bay_id"],tech["tech_id"]))
        if not presences:
            assignments[jid]=None; continue
        model.AddExactlyOne(presences)
        start_job=model.NewIntVar(0,horizon,"job_start_"+jid); end_job=model.NewIntVar(0,horizon,"job_end_"+jid)
        for present,start,end,_,_ in local:
            model.Add(start_job==start).OnlyEnforceIf(present)
            model.Add(end_job==end).OnlyEnforceIf(present)
        late=model.NewIntVar(0,horizon,"late_"+jid); model.Add(late>=end_job-due)
        priority=str(row.get("triage_priority",row.get("priority","NORMAL"))).upper()
        tardiness_vars[jid]=(late,PRIORITY_WEIGHT.get(priority,10))
        start_vars[jid]=start_job; end_vars[jid]=end_job; choices[jid]=local
    for intervals in bay_intervals.values():
        if len(intervals)>1: model.AddNoOverlap(intervals)
    for intervals in tech_intervals.values():
        if len(intervals)>1: model.AddNoOverlap(intervals)
    objective=[]
    for jid,(late,weight) in tardiness_vars.items(): objective.append(late*weight)
    # A small makespan term favours compact schedules without outweighing priority lateness.
    makespan=model.NewIntVar(0,horizon,"makespan")
    if end_vars: model.AddMaxEquality(makespan,list(end_vars.values())); objective.append(makespan)
    if objective: model.Minimize(sum(objective))
    solver=cp_model.CpSolver(); solver.parameters.max_time_in_seconds=float(time_limit); solver.parameters.num_search_workers=8
    status=solver.Solve(model)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        return pd.DataFrame(), {"status":solver.StatusName(status),"objective":None,"solver":"OR-Tools CP-SAT"}
    rows=[]
    for row in bookings.to_dict("records"):
        jid=str(row["job_id"])
        if jid not in choices:
            rows.append({"job_id":jid,"status":"ESCALATED","bay_id":"","technician_id":"","start_min":None,"end_min":None,"duration_min":int(row["duration_min"]),"priority":row.get("triage_priority",row.get("priority","NORMAL")),"reason":"No compatible available bay/technician/shift combination."})
            continue
        selected=next((x for x in choices[jid] if solver.Value(x[0])==1),None)
        if selected is None: continue
        _,s,e,b,t=selected; st=solver.Value(s); en=solver.Value(e)
        rows.append({"job_id":jid,"status":"SCHEDULED","bay_id":b,"technician_id":t,"start_min":st,"end_min":en,"duration_min":en-st,"priority":row.get("triage_priority",row.get("priority","NORMAL")),"reason":"Assigned by CP-SAT under equipment, skill, shift and non-overlap constraints."})
    plan=pd.DataFrame(rows)
    return plan,{"status":solver.StatusName(status),"objective":solver.ObjectiveValue() if objective else 0,"solver":"OR-Tools CP-SAT","wall_time_sec":solver.WallTime()}
