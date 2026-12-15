"""Transparent greedy baseline for DWR-Bench comparisons.

This deliberately simple priority-first scheduler is a comparator, not a
replacement for the CP-SAT optimizer. It enforces the same hard constraints.
"""
from __future__ import annotations

import pandas as pd

_PRIORITY = {"CRITICAL": 4, "HIGH": 3, "NORMAL": 2, "LOW": 1}


def _overlaps(start, end, intervals):
    return any(start < other_end and end > other_start for other_start, other_end in intervals)


def greedy_schedule(
    bookings,
    bays,
    technicians,
    unavailable_bays=None,
    absent_technicians=None,
    workshop_horizon=600,
):
    """Schedule jobs by priority, then due time, using earliest feasible resources."""
    unavailable_bays = set(unavailable_bays or [])
    absent_technicians = set(absent_technicians or [])
    bay_map = {str(row["bay_id"]): row for row in bays.to_dict("records")}
    tech_map = {str(row["tech_id"]): row for row in technicians.to_dict("records")}
    bay_busy = {key: [] for key in bay_map}
    tech_busy = {key: [] for key in tech_map}

    jobs = bookings.to_dict("records")
    jobs.sort(key=lambda job: (
        -_PRIORITY.get(str(job.get("triage_priority", job.get("priority", "NORMAL"))).upper(), 2),
        int(job.get("due_min", workshop_horizon)),
        int(job.get("release_min", 0)),
        str(job.get("job_id", "")),
    ))

    rows = []
    for job in jobs:
        jid = str(job["job_id"])
        skill = job.get("required_skill")
        duration = int(job.get("duration_min", 0) or 0)
        release = int(job.get("release_min", 0))
        priority = str(job.get("triage_priority", job.get("priority", "NORMAL"))).upper()
        candidates = []

        for bay_id, bay in bay_map.items():
            if bay_id in unavailable_bays or skill not in (bay.get("equipment") or []):
                continue
            for tech_id, tech in tech_map.items():
                if tech_id in absent_technicians or skill not in (tech.get("skills") or []):
                    continue
                earliest = max(release, int(tech.get("shift_start", 0)))
                latest_end = min(workshop_horizon, int(tech.get("shift_end", workshop_horizon)))
                if earliest + duration > latest_end:
                    continue

                # A feasible start can only occur at release/shift start or
                # immediately after an existing interval on either resource.
                starts = {earliest}
                starts.update(end for _, end in bay_busy[bay_id] if end >= earliest)
                starts.update(end for _, end in tech_busy[tech_id] if end >= earliest)
                for start in sorted(starts):
                    end = start + duration
                    if end > latest_end:
                        continue
                    if _overlaps(start, end, bay_busy[bay_id]):
                        continue
                    if _overlaps(start, end, tech_busy[tech_id]):
                        continue
                    candidates.append((end, start, bay_id, tech_id))
                    break

        if not candidates:
            rows.append({
                "job_id": jid, "status": "ESCALATED", "bay_id": "",
                "technician_id": "", "start_min": None, "end_min": None,
                "duration_min": duration, "priority": priority,
                "reason": "Greedy baseline found no feasible resource/time assignment.",
            })
            continue

        end, start, bay_id, tech_id = min(candidates)
        bay_busy[bay_id].append((start, end))
        tech_busy[tech_id].append((start, end))
        rows.append({
            "job_id": jid, "status": "SCHEDULED", "bay_id": bay_id,
            "technician_id": tech_id, "start_min": start, "end_min": end,
            "duration_min": duration, "priority": priority,
            "reason": "Priority-first greedy earliest-feasible assignment.",
        })

    return pd.DataFrame(rows).sort_values("job_id").reset_index(drop=True) if rows else pd.DataFrame(
        columns=["job_id", "status", "bay_id", "technician_id", "start_min", "end_min", "duration_min", "priority", "reason"]
    )
