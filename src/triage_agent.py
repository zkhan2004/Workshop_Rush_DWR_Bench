"""Agent 2: structured triage, negotiation and explanation. Never edits schedules."""
from __future__ import annotations
import json, os, re

PRIORITY_SCORE={"LOW":1,"NORMAL":2,"HIGH":3,"CRITICAL":4}

def _rule_triage(job):
    notes=str(job.get("advisor_notes", "")).lower()
    priority=str(job.get("priority","NORMAL")).upper()
    reasons=[]
    if any(k in notes for k in ["high-voltage battery","cannot be driven","safety critical","brake failure"]):
        priority="CRITICAL"; reasons.append("Safety or immobilisation language detected in advisor notes.")
    elif any(k in notes for k in ["early-morning work shift","time-sensitive delivery","fleet vehicle"]):
        priority=max([priority,"HIGH"],key=lambda p:PRIORITY_SCORE.get(p,2)); reasons.append("Time-sensitive customer or fleet context detected.")
    if job.get("parts_delayed",False) or "parts delay" in notes:
        reasons.append("Parts availability is a dependency; avoid promising completion before confirmation.")
    tier=str(job.get("customer_tier","standard")).lower()
    compensation="No automatic compensation"
    if priority=="CRITICAL": compensation="Manager review: priority recovery and tailored mobility support"
    elif priority=="HIGH": compensation="Consider collection flexibility or a modest service credit"
    elif tier=="loyalty": compensation="Consider loyalty recovery gesture if delay is material"
    if not reasons: reasons.append("No additional urgency signal found; retain the recorded booking priority.")
    return {"job_id":str(job.get("job_id","")),"recommended_priority":priority,
            "compensation_tier":compensation,"rationale":" ".join(reasons),"source":"transparent_rules"}

def triage_job(job, use_llm=True):
    """Use OpenAI structured JSON when configured; otherwise return auditable rule triage."""
    if use_llm and os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI
            client=OpenAI()
            payload={k:job.get(k) for k in ["job_id","priority","advisor_notes","customer_tier","parts_delayed"]}
            tool_schema={"type":"function","function":{"name":"submit_triage_decision",
                "description":"Return a structured workshop urgency and customer recovery recommendation. This tool cannot schedule or assign resources.",
                "parameters":{"type":"object","properties":{
                    "recommended_priority":{"type":"string","enum":["CRITICAL","HIGH","NORMAL","LOW"]},
                    "compensation_tier":{"type":"string"},"rationale":{"type":"string"}},
                    "required":["recommended_priority","compensation_tier","rationale"],"additionalProperties":False}}}
            response=client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL","gpt-4o-mini"),temperature=0,
                tools=[tool_schema],tool_choice={"type":"function","function":{"name":"submit_triage_decision"}},
                messages=[{"role":"system","content":("You are a workshop service triage assistant. Interpret advisor notes and customer context conservatively. "
                    "Use the submit_triage_decision function to return urgency, a compensation tier and a transparent rationale. "
                    "Do not assign bays, technicians, start times or alter schedules. Never override safety or parts constraints.")},
                    {"role":"user","content":json.dumps(payload)}])
            message=response.choices[0].message
            if not message.tool_calls: raise ValueError("The model did not return the required triage tool call")
            data=json.loads(message.tool_calls[0].function.arguments)
            if data.get("recommended_priority") not in PRIORITY_SCORE: raise ValueError("Invalid priority")
            data.update({"job_id":str(job.get("job_id","")),"source":"openai_structured"})
            return data
        except Exception as exc:
            fallback=_rule_triage(job); fallback["llm_fallback_reason"]=str(exc)[:240]; return fallback
    return _rule_triage(job)

def triage_bookings(bookings, use_llm=True):
    import pandas as pd
    records=[triage_job(row,use_llm) for row in bookings.to_dict("records")]
    return pd.DataFrame(records)
