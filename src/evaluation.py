"""Benchmark metrics and simple baseline for reproducible comparisons."""
import pandas as pd

def evaluate_plan(plan, bookings):
    if plan.empty: return {"scheduled":0,"escalated":len(bookings),"moved":0,"mean_tardiness_min":None,"constraint_violations":None}
    merged=plan.merge(bookings[["job_id","due_min"]],on="job_id",how="left")
    scheduled=merged[merged.status=="SCHEDULED"]
    tardiness=(scheduled.end_min-scheduled.due_min).clip(lower=0) if len(scheduled) else pd.Series(dtype=float)
    return {"scheduled":int(len(scheduled)),"escalated":int((merged.status=="ESCALATED").sum()),
            "moved":int(len(scheduled)),"mean_tardiness_min":round(float(tardiness.mean()),2) if len(tardiness) else 0.0,
            "on_time_rate":round(float((tardiness==0).mean()),4) if len(tardiness) else 0.0}
