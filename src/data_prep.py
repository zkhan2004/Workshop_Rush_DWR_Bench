"""Reproducible stochastic workshop simulator and DWR-Bench generator."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

REGIMES = ("Normal", "Peak/Rush", "Cascading Outage")
BAYS = [
    {"bay_id":"BAY-01","name":"General Service Bay 1","equipment":["general","diagnostics"]},
    {"bay_id":"BAY-02","name":"Brake & General Bay 2","equipment":["general","brakes_suspension"]},
    {"bay_id":"BAY-03","name":"EV High-Voltage Bay A","equipment":["ev_high_voltage","general","diagnostics"]},
    {"bay_id":"BAY-04","name":"Heavy-Vehicle Hydraulic Lift","equipment":["heavy_lift","brakes_suspension","general"]},
    {"bay_id":"BAY-05","name":"Laser Alignment Bay","equipment":["alignment","general"]},
    {"bay_id":"BAY-06","name":"EV High-Voltage Bay B","equipment":["ev_high_voltage","general","brakes_suspension"]},
]
TECHNICIANS = [
    {"tech_id":"TECH-01","name":"Tariq Al-Mansoor","skills":["general","diagnostics","brakes_suspension"],"shift_start":0,"shift_end":510},
    {"tech_id":"TECH-02","name":"Hannah Lindholm","skills":["ev_high_voltage","diagnostics","general"],"shift_start":0,"shift_end":570},
    {"tech_id":"TECH-03","name":"Devon Brooks","skills":["heavy_lift","brakes_suspension","general"],"shift_start":0,"shift_end":600},
    {"tech_id":"TECH-04","name":"Priya Nair","skills":["alignment","brakes_suspension","general"],"shift_start":60,"shift_end":600},
    {"tech_id":"TECH-05","name":"Mateo Silva","skills":["ev_high_voltage","brakes_suspension","general"],"shift_start":120,"shift_end":600},
    {"tech_id":"TECH-06","name":"Nadia Haddad","skills":["general","diagnostics","alignment"],"shift_start":30,"shift_end":540},
]
JOB_CATALOG = [
    ("EV Battery Thermal Check","ev_high_voltage",65,0.30),
    ("High-Voltage Inverter Service","ev_high_voltage",100,0.32),
    ("Heavy Van Hydraulic Inspection","heavy_lift",95,0.28),
    ("Fleet Pickup Chassis Service","heavy_lift",125,0.30),
    ("4-Wheel Laser Alignment","alignment",65,0.25),
    ("Brake Pad & Rotor Replacement","brakes_suspension",75,0.25),
    ("Suspension Strut Overhaul","brakes_suspension",95,0.30),
    ("ECU & Engine Diagnostics","diagnostics",65,0.25),
    ("Scheduled Interim Maintenance","general",60,0.25),
]
PRIORITIES = ["CRITICAL","HIGH","NORMAL","LOW"]
PRIORITY_PROBS = [0.10,0.25,0.45,0.20]


def _duration(rng, mean, sigma):
    # Log-normal durations are positive, right-skewed, and not snapped to 15-minute slots.
    mu = np.log(mean) - (sigma**2)/2
    return int(np.clip(round(rng.lognormal(mu, sigma)), 25, 240))


def _ensure_cascading_parts_delay(rows, parts_delayed, rng):
    """Guarantee at least one parts-delay dependency in every cascading outage day.

    This mutates the selected booking row so the release time reflects the
    dependency. The caller records the final count from the booking flags.
    """
    if not rows or parts_delayed:
        return rows
    selected = int(rng.integers(0, len(rows)))
    row = rows[selected]
    row["parts_delayed"] = True
    row["release_min"] = max(int(row.get("release_min", 0)), int(rng.integers(120, 301)))
    note = str(row.get("advisor_notes", ""))
    if "PARTS DELAY:" not in note:
        row["advisor_notes"] = note + " PARTS DELAY: replacement component pending."
    return rows


def generate_workshop_day(seed=42, regime="Normal", day_id="DAY-0001", booking_count=None):
    if regime not in REGIMES:
        raise ValueError(f"regime must be one of {REGIMES}")

    rng = np.random.default_rng(seed)
    bays = pd.DataFrame(BAYS).copy()
    techs = pd.DataFrame(TECHNICIANS).copy()
    bays["equipment"] = bays.equipment.apply(list)
    techs["skills"] = techs.skills.apply(list)

    if regime == "Normal":
        utilization_target = float(rng.uniform(.65,.75))
    else:
        utilization_target = float(rng.uniform(.85,.95))

    bay_down = []
    absent_tech = None
    parts_delayed = []

    if regime == "Cascading Outage":
        bay_down = [str(rng.choice([b["bay_id"] for b in BAYS]))]
        absent_tech = str(rng.choice([t["tech_id"] for t in TECHNICIANS]))

    active_bays = len(BAYS) - len(bay_down)
    mean_duration = float(np.mean([x[2] * np.exp((0.25**2)/2) for x in JOB_CATALOG]))
    n = booking_count or int(round(utilization_target * active_bays * 600 / mean_duration))
    n = max(12, min(55, n))

    low_band, high_band = ((.65,.75) if regime == "Normal" else (.85,.95))
    job_specs = []
    for _ in range(n):
        cat = JOB_CATALOG[int(rng.integers(0,len(JOB_CATALOG)))]
        job_specs.append((cat, _duration(rng,cat[2],cat[3])))

    if booking_count is None:
        # Adjust job count until realized workload falls in the requested band.
        # Individual stochastic durations are not rounded or rescaled.
        for _ in range(100):
            utilization = sum(duration for _,duration in job_specs) / (active_bays * 600)
            if low_band <= utilization <= high_band:
                break
            if utilization < low_band and len(job_specs) < 55:
                cat = JOB_CATALOG[int(rng.integers(0,len(JOB_CATALOG)))]
                job_specs.append((cat,_duration(rng,cat[2],cat[3])))
            elif utilization > high_band and len(job_specs) > 12:
                job_specs.pop()
            else:
                break
        n = len(job_specs)

    # Preserve the original seeded random stream used by the committed v1.0.0
    # benchmark records. These draws are not used for metadata: the exact delay
    # count is now calculated from the booking-level parts_delayed flags below.
    if regime == "Cascading Outage":
        for _ in range(n):
            rng.random()

    rows = []
    for i in range(1,n+1):
        (title, skill, mean, sigma), dur = job_specs[i-1]
        priority = str(rng.choice(PRIORITIES,p=PRIORITY_PROBS))
        target = int(rng.integers(0, max(1,600-min(dur,300))))
        due = min(600, target + int(rng.integers(90,241)))
        parts_delayed_flag = regime == "Cascading Outage" and rng.random() < .16
        if parts_delayed_flag:
            target = max(target, int(rng.integers(120,301)))

        notes = str(rng.choice([
            "Customer reports intermittent warning light.",
            "Vehicle required for an early-morning work shift.",
            "High-voltage battery warning; vehicle cannot be driven.",
            "Fleet vehicle supporting a time-sensitive delivery.",
            "Customer can collect later today.",
            "Part has not arrived; supplier ETA pending.",
            "Brake noise reported during normal driving.",
        ]))

        jid = f"JOB-{i:03d}"
        if parts_delayed_flag:
            parts_delayed.append(jid)
            notes += " PARTS DELAY: replacement component pending."

        rows.append({
            "job_id":jid,"day_id":day_id,"job_title":title,"required_skill":skill,
            "required_equipment":skill,"duration_min":dur,"priority":priority,
            "release_min":target,"due_min":due,"advisor_notes":notes,
            "customer_tier":str(rng.choice(["standard","loyalty","fleet"],p=[.65,.2,.15])),
            "parts_delayed":parts_delayed_flag,
        })

    if regime == "Cascading Outage":
        rows = _ensure_cascading_parts_delay(rows, parts_delayed, rng)
        parts_delayed = [
            row["job_id"] for row in rows if bool(row.get("parts_delayed", False))
        ]

    bookings = pd.DataFrame(rows)
    realized_utilization = float(bookings.duration_min.sum() / (active_bays * 600))
    scenario = {
        "day_id":day_id,"regime":regime,"booking_count":n,
        "target_utilization":utilization_target,
        "realized_bay_utilization":realized_utilization,
        "bay_down":bay_down[0] if bay_down else "",
        "absent_technician":absent_tech or "",
        "parts_delay_count":len(parts_delayed),
        "seed":seed,
    }
    return bookings,bays,techs,scenario


def generate_benchmark(output_dir="data", n_days=2000, seed=20261214, bookings_per_day=None):
    if n_days < 1:
        raise ValueError("n_days must be at least 1")

    out = Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    rng = np.random.default_rng(seed)
    days = []
    all_jobs = []

    # Balanced suite: one third per regime (as equal as possible), randomized reproducibly.
    regimes = np.array([REGIMES[i%3] for i in range(n_days)])
    rng.shuffle(regimes)
    seeds = rng.integers(0,2**31-1,size=n_days)

    for idx,(regime,day_seed) in enumerate(zip(regimes,seeds),1):
        did = f"DWR-{idx:04d}"
        jobs,_,_,meta = generate_workshop_day(int(day_seed),str(regime),did,bookings_per_day)
        days.append(meta)
        all_jobs.append(jobs)

    days_df = pd.DataFrame(days)
    jobs_df = pd.concat(all_jobs,ignore_index=True)
    days_df.to_csv(out/"dwr_bench_days.csv",index=False)
    jobs_df.to_csv(out/"dwr_bench_bookings.csv",index=False)

    manifest = {
        "benchmark":"Dynamic Workshop Rescheduling Benchmark (DWR-Bench)",
        "version":"1.0.0",
        "seed":seed,
        "days":n_days,
        "regimes":{k:int((days_df.regime==k).sum()) for k in REGIMES},
        "booking_records":len(jobs_df),
        "duration_model":"log-normal; clipped to 25–240 minutes",
        "data_status":"fully synthetic; no real customer or workshop records",
    }
    import json
    (out/"dwr_bench_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return days_df,jobs_df,manifest


if __name__ == "__main__":
    d,j,m = generate_benchmark("data",2000,20261214)
    print(m)
