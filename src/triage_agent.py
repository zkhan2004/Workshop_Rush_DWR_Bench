"""Agent 2: portfolio-aware structured triage and recovery negotiation.

The agent proposes priorities and customer recovery actions. It never assigns
bays, technicians or timestamps; CP-SAT remains the only scheduling authority.
"""
from __future__ import annotations

import json
import os

PRIORITY_SCORE = {"LOW": 1, "NORMAL": 2, "HIGH": 3, "CRITICAL": 4}


def _rule_triage(job, portfolio_context=None):
    notes = str(job.get("advisor_notes", "")).lower()
    priority = str(job.get("priority", "NORMAL")).upper()
    reasons = []
    if any(term in notes for term in [
        "high-voltage battery", "cannot be driven", "safety critical", "brake failure"
    ]):
        priority = "CRITICAL"
        reasons.append("Safety or vehicle-immobilisation language detected in advisor notes.")
    elif any(term in notes for term in [
        "early-morning work shift", "time-sensitive delivery", "fleet vehicle"
    ]):
        if PRIORITY_SCORE.get(priority, 2) < PRIORITY_SCORE["HIGH"]:
            priority = "HIGH"
        reasons.append("Time-sensitive customer or fleet context detected.")

    if bool(job.get("parts_delayed", False)) or "parts delay" in notes:
        reasons.append("Parts availability is a dependency; completion must not be promised before confirmation.")
    if not reasons:
        reasons.append("No additional urgency signal found; retain the recorded booking priority.")

    tier = str(job.get("customer_tier", "standard")).lower()
    compensation = "No automatic compensation"
    if priority == "CRITICAL":
        compensation = "Manager review: priority recovery and tailored mobility support"
    elif priority == "HIGH":
        compensation = "Consider collection flexibility or a modest service credit"
    elif tier == "loyalty":
        compensation = "Consider a loyalty recovery gesture if delay is material"

    context = portfolio_context or {}
    candidates = context.get("lower_priority_candidates", [])
    verifier_feedback = context.get("verifier_feedback", [])
    if verifier_feedback:
        reasons.append(
            f"Verifier feedback received for {len(verifier_feedback)} finding(s); "
            "the revised proposal must be checked again by the symbolic optimizer."
        )
    if priority in ("CRITICAL", "HIGH") and candidates:
        recovery = "Ask CP-SAT to protect this urgent job; consider deferring lower-priority jobs if required."
        tradeoff = (
            "Potential displacement is advisory only. The optimizer must evaluate due-time impact, "
            "resource feasibility and weighted tardiness before accepting any schedule."
        )
        candidate_ids = [str(item["job_id"]) for item in candidates]
    else:
        recovery = "Retain the current booking order unless the constraint optimizer identifies a better feasible plan."
        tradeoff = "No explicit lower-priority displacement candidate was identified."
        candidate_ids = []

    return {
        "job_id": str(job.get("job_id", "")),
        "recommended_priority": priority,
        "compensation_tier": compensation,
        "rationale": " ".join(reasons),
        "recovery_action": recovery,
        "tradeoff_rationale": tradeoff,
        "displacement_candidate_job_ids": candidate_ids,
        "source": "transparent_rules",
    }


def triage_job(job, use_llm=True, portfolio_context=None):
    """Use structured tool-calling when configured; otherwise use auditable rules."""
    if use_llm and os.getenv("OPENAI_API_KEY"):
        try:
            from openai import OpenAI

            client = OpenAI()
            payload = {
                "booking": {
                    key: job.get(key)
                    for key in [
                        "job_id", "priority", "advisor_notes",
                        "customer_tier", "parts_delayed", "due_min",
                        "release_min", "duration_min", "required_skill",
                    ]
                },
                "portfolio_context": portfolio_context or {},
            }
            tool_schema = {
                "type": "function",
                "function": {
                    "name": "submit_triage_decision",
                    "description": (
                        "Return a structured urgency and recovery proposal. "
                        "Displacement candidates must be selected only from the supplied candidate IDs. "
                        "This tool cannot assign resources or modify a schedule."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "recommended_priority": {
                                "type": "string",
                                "enum": ["CRITICAL", "HIGH", "NORMAL", "LOW"],
                            },
                            "compensation_tier": {"type": "string"},
                            "rationale": {"type": "string"},
                            "recovery_action": {"type": "string"},
                            "tradeoff_rationale": {"type": "string"},
                            "displacement_candidate_job_ids": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": [
                            "recommended_priority", "compensation_tier", "rationale",
                            "recovery_action", "tradeoff_rationale",
                            "displacement_candidate_job_ids",
                        ],
                        "additionalProperties": False,
                    },
                },
            }
            response = client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0,
                tools=[tool_schema],
                tool_choice={"type": "function", "function": {"name": "submit_triage_decision"}},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a workshop triage and recovery-negotiation assistant. "
                            "Interpret advisor notes, customer context and the supplied booking portfolio. "
                            "Recommend urgency and customer recovery. For a critical repair, you may identify "
                            "lower-priority jobs as possible displacement candidates, but only from the supplied "
                            "candidate IDs. Explain trade-offs transparently. Never assign bays, technicians, "
                            "start times or alter schedules. Never override safety, shift, equipment or parts constraints. "
                            "The CP-SAT optimizer decides whether any proposed trade-off is feasible. "
                            "If verifier findings are supplied, address them in the recovery action and rationale "
                            "without attempting to edit the schedule."
                        ),
                    },
                    {"role": "user", "content": json.dumps(payload)},
                ],
            )
            message = response.choices[0].message
            if not message.tool_calls:
                raise ValueError("The model did not return the required triage tool call")
            data = json.loads(message.tool_calls[0].function.arguments)
            if data.get("recommended_priority") not in PRIORITY_SCORE:
                raise ValueError("Invalid priority")
            allowed = {
                str(item["job_id"])
                for item in (portfolio_context or {}).get("lower_priority_candidates", [])
            }
            proposed = data.get("displacement_candidate_job_ids", [])
            if not isinstance(proposed, list) or not set(map(str, proposed)).issubset(allowed):
                raise ValueError("The model returned an unknown displacement candidate")
            data["displacement_candidate_job_ids"] = list(map(str, proposed))
            data.update({
                "job_id": str(job.get("job_id", "")),
                "source": "openai_structured",
            })
            return data
        except Exception as exc:
            fallback = _rule_triage(job, portfolio_context)
            fallback["llm_fallback_reason"] = str(exc)[:240]
            return fallback
    return _rule_triage(job, portfolio_context)


def triage_bookings(bookings, use_llm=True, verifier_feedback=None):
    """Triage each booking with portfolio context and optional verifier feedback."""
    import pandas as pd

    rows = bookings.to_dict("records")
    records = []
    for job in rows:
        current_priority = str(job.get("priority", "NORMAL")).upper()
        current_score = PRIORITY_SCORE.get(current_priority, 2)
        candidates = []
        for other in rows:
            if str(other.get("job_id")) == str(job.get("job_id")):
                continue
            other_priority = str(other.get("priority", "NORMAL")).upper()
            if PRIORITY_SCORE.get(other_priority, 2) < current_score:
                slack = (
                    int(other.get("due_min", 600))
                    - int(other.get("release_min", 0))
                    - int(other.get("duration_min", 0))
                )
                candidates.append({
                    "job_id": str(other.get("job_id")),
                    "priority": other_priority,
                    "due_slack_min": slack,
                })
        candidates.sort(key=lambda item: (-item["due_slack_min"], item["job_id"]))
        context = {
            "portfolio_booking_count": len(rows),
            "lower_priority_candidates": candidates[:5],
            "verifier_feedback": verifier_feedback or [],
        }
        records.append(triage_job(job, use_llm=use_llm, portfolio_context=context))
    return pd.DataFrame(records)
