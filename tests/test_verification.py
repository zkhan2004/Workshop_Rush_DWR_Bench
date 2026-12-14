import pandas as pd
from src.verification import verify_schedule

def test_empty_plan_is_valid():
    bookings=pd.DataFrame([{"job_id":"J1","required_skill":"general","release_min":0}])
    bays=pd.DataFrame([{"bay_id":"B1","equipment":["general"]}])
    techs=pd.DataFrame([{"tech_id":"T1","skills":["general"],"shift_start":0,"shift_end":600}])
    plan=pd.DataFrame(columns=["job_id","status","bay_id","technician_id","start_min","end_min"])
    assert verify_schedule(plan,bookings,bays,techs)["valid"]

def test_verifier_flags_incompatible_bay():
    bookings=pd.DataFrame([{"job_id":"J1","required_skill":"ev_high_voltage","release_min":0}])
    bays=pd.DataFrame([{"bay_id":"B1","equipment":["general"]}])
    techs=pd.DataFrame([{"tech_id":"T1","skills":["ev_high_voltage"],"shift_start":0,"shift_end":600}])
    plan=pd.DataFrame([{"job_id":"J1","status":"SCHEDULED","bay_id":"B1","technician_id":"T1","start_min":0,"end_min":60}])
    result=verify_schedule(plan,bookings,bays,techs)
    assert not result["valid"]
    assert any(v["rule"]=="bay_equipment" for v in result["violations"])
