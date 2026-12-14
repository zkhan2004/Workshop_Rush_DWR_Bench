from __future__ import annotations
import io, os, sys
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from src.data_prep import generate_workshop_day
from src.agents import run_neuro_symbolic_pipeline
from src.evaluation import evaluate_plan

st.set_page_config(page_title="Workshop Rush | Queue Rescue",page_icon="⚙️",layout="wide",initial_sidebar_state="expanded")
st.markdown("""<style>
:root{color-scheme:dark;--primary-color:#38BDF8;--bg-color:#0F172A;--card-bg:#1E293B;--text-main:#F8FAFC;--text-muted:#94A3B8}
#MainMenu,footer{visibility:hidden}.block-container{padding-top:2rem;padding-bottom:3rem;max-width:1550px}
.hero{padding:2rem 2.4rem;border:1px solid rgba(56,189,248,.25);border-radius:14px;background:linear-gradient(145deg,#1E293B,#0F172A);margin-bottom:1.4rem}
.hero h1{margin:0 0 .4rem;color:#F8FAFC;font-size:2.35rem}.hero p{margin:0;color:#94A3B8;font-size:1rem}
div[data-testid="stMetric"]{background:#1E293B;border:1px solid rgba(255,255,255,.06);border-radius:10px;padding:1rem}
div[data-testid="stMetric"] label{color:#94A3B8}.section-note{color:#94A3B8;font-size:.92rem}
</style>""",unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def create_day(seed):
    return generate_workshop_day(seed=seed,regime="Peak/Rush",day_id=f"LIVE-{seed}",booking_count=26)

if "seed" not in st.session_state: st.session_state.seed=42
if "approved" not in st.session_state: st.session_state.approved=False
if "result" not in st.session_state: st.session_state.result=None
if "baseline" not in st.session_state: st.session_state.baseline=None
if "scenario" not in st.session_state: st.session_state.scenario=create_day(st.session_state.seed)
bookings,bays,techs,meta=st.session_state.scenario
st.markdown('<div class="hero"><h1>Workshop Rush: Queue Rescue</h1><p>Neuro-symbolic disruption recovery for service-centre operations · DWR-Bench research edition</p></div>',unsafe_allow_html=True)

with st.sidebar:
    st.header("Live Disruption Controls")
    st.caption("Simulate operational failures and re-run the verified scheduling pipeline.")
    offline=st.multiselect("Service bays out of action",bays.bay_id.tolist(),default=["BAY-03"])
    absent=st.multiselect("Technicians absent",techs.tech_id.tolist(),default=[])
    st.divider()
    seed=st.number_input("Scenario seed",min_value=1,max_value=999999,value=int(st.session_state.seed),step=1)
    use_llm=st.toggle("Use LLM triage (requires OPENAI_API_KEY)",value=False,help="The LLM only returns structured triage and explanations. CP-SAT controls all assignments and times.")
    run=st.button("Recalculate verified schedule",type="primary",use_container_width=True)
    if st.button("Generate new workshop day",use_container_width=True):
        st.session_state.seed=int(seed)+1; st.session_state.scenario=create_day(st.session_state.seed)
        st.session_state.result=None; st.session_state.baseline=None; st.session_state.approved=False; st.rerun()

current_config=(tuple(sorted(offline)),tuple(sorted(absent)),bool(use_llm))
config_changed=st.session_state.get("last_config") != current_config
if run or st.session_state.result is None or config_changed:
    with st.spinner("Agent 2 is triaging jobs; Agent 1 is optimizing; independent verifier is checking the plan..."):
        try:
            if st.session_state.baseline is None:
                st.session_state.baseline=run_neuro_symbolic_pipeline(bookings,bays,techs,[],[],use_llm=False,time_limit=15)
            st.session_state.result=run_neuro_symbolic_pipeline(bookings,bays,techs,offline,absent,use_llm=use_llm,time_limit=15)
            st.session_state.approved=False
            st.session_state.last_config=current_config
        except Exception as e:
            st.error(f"Scheduling could not run: {e}")
            st.info("Install project dependencies with: pip install -r requirements.txt")
            st.stop()
result=st.session_state.result
if result is None: st.stop()
plan=result["plan"]; verification=result["verification"]; triage=result["triage"]
metrics=evaluate_plan(plan,result["enriched_bookings"])
baseline=st.session_state.baseline
base_metrics=evaluate_plan(baseline["plan"],baseline["enriched_bookings"]) if baseline else {}
if baseline and not baseline["plan"].empty and not plan.empty:
    compare=baseline["plan"].merge(plan,on="job_id",suffixes=("_base","_new"))
    moved=compare[(compare.status_base!="SCHEDULED") | (compare.status_new!="SCHEDULED") | (compare.bay_id_base!=compare.bay_id_new) | (compare.technician_id_base!=compare.technician_id_new) | (compare.start_min_base!=compare.start_min_new)]
else: moved=pd.DataFrame()

c1,c2,c3,c4,c5=st.columns(5)
c1.metric("Bookings",len(bookings)); c2.metric("Scheduled",metrics["scheduled"],delta=(metrics["scheduled"]-base_metrics.get("scheduled",0)) if base_metrics else None); c3.metric("Escalated",metrics["escalated"],delta=(metrics["escalated"]-base_metrics.get("escalated",0)) if base_metrics else None)
c4.metric("Mean tardiness",f"{metrics['mean_tardiness_min'] or 0:.1f} min",delta=(round((metrics['mean_tardiness_min'] or 0)-(base_metrics.get('mean_tardiness_min') or 0),1) if base_metrics else None)); c5.metric("Constraint violations",verification["violation_count"])
if verification["valid"] and result["solver"].get("publishable"):
    st.success(f"Independent verification passed — {verification['scheduled_count']} scheduled, {verification['escalated_count']} escalated. Solver: {result['solver']['status']}.")
else: st.error("Verification failed. This schedule is not eligible for manager approval or export.")

schedule_tab,triage_tab,benchmark_tab,manager_tab=st.tabs(["Live Schedule","AI Triage & Agent Trace","Benchmark & Method","Manager Review & Export"])
with schedule_tab:
    st.markdown("<p class='section-note'>Timeline is calculated from the current disruption controls. Time zero represents 08:00.</p>",unsafe_allow_html=True)
    view=plan[plan.status=="SCHEDULED"].copy() if not plan.empty else pd.DataFrame()
    if len(view):
        view["Start"]=pd.to_datetime("2026-01-01")+pd.to_timedelta(view.start_min,unit="m")
        view["Finish"]=pd.to_datetime("2026-01-01")+pd.to_timedelta(view.end_min,unit="m")
        fig=px.timeline(view,x_start="Start",x_end="Finish",y="bay_id",color="priority",hover_data=["job_id","technician_id","duration_min"],color_discrete_map={"CRITICAL":"#EF4444","HIGH":"#F97316","NORMAL":"#38BDF8","LOW":"#94A3B8"})
        fig.update_yaxes(autorange="reversed",title="Service bay"); fig.update_xaxes(tickformat="%H:%M",title="Workshop time")
        fig.update_layout(template="plotly_dark",height=470,margin=dict(l=10,r=10,t=25,b=10),paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(15,23,42,.7)")
        st.plotly_chart(fig,use_container_width=True)
    else: st.info("No jobs could be scheduled under the current constraints.")
    st.subheader("Revised booking plan")
    st.dataframe(plan,use_container_width=True,hide_index=True)
    st.subheader("Moved bookings")
    if len(moved): st.dataframe(moved[["job_id","bay_id_base","bay_id_new","technician_id_base","technician_id_new","start_min_base","start_min_new","status_base","status_new"]],use_container_width=True,hide_index=True)
    else: st.caption("No booking changes relative to the no-disruption baseline.")
    st.subheader("KPI comparison: baseline vs current disruption")
    comparison=pd.DataFrame([{"Metric":"Scheduled bookings","Baseline":base_metrics.get("scheduled"),"Current":metrics.get("scheduled")},{"Metric":"Escalated bookings","Baseline":base_metrics.get("escalated"),"Current":metrics.get("escalated")},{"Metric":"Mean tardiness (min)","Baseline":base_metrics.get("mean_tardiness_min"),"Current":metrics.get("mean_tardiness_min")}])
    st.dataframe(comparison,use_container_width=True,hide_index=True)
    st.subheader("Disruption impact")
    st.write(f"Unavailable bays: {', '.join(offline) if offline else 'None'} · Absent technicians: {', '.join(absent) if absent else 'None'}")
with triage_tab:
    st.write("Agent 2 interprets service-advisor notes and customer context. It cannot assign resources or change the timetable.")
    st.dataframe(triage,use_container_width=True,hide_index=True)
    st.subheader("Agent 1 solver metadata"); st.json(result["solver"])
    st.subheader("Independent verification"); st.json(verification)
with benchmark_tab:
    st.subheader("DWR-Bench design")
    st.write("The included generator creates 2,000 reproducible synthetic workshop days across Normal, Peak/Rush and Cascading Outage regimes. Durations are sampled from a log-normal distribution rather than fixed 15-minute multiples.")
    st.write("Normal target bay utilization: 65–75%. Peak/Rush and Cascading Outage target: 85–95%. Cascading Outage combines a bay outage, technician absence and parts delays.")
    st.caption("Utilization is workload minutes divided by available bay-minutes. Realized utilization is recorded per day and should be checked against target bands when reporting results.")
    st.code("python -m src.data_prep\npython scripts/run_benchmark.py --days 60 --seed 20261214",language="bash")
    st.write("Solver: Google OR-Tools CP-SAT. Verification: independent hard-constraint audit. LLM triage is optional and API-key gated.")
with manager_tab:
    st.subheader("Manager approval")
    st.write("Review escalations, customer recovery recommendations and the verified schedule before approval.")
    if len(triage):
        escalated_ids=set(plan.loc[plan.status=="ESCALATED","job_id"].tolist()) if not plan.empty else set()
        st.dataframe(triage[triage.job_id.isin(escalated_ids)] if escalated_ids else triage.head(0),use_container_width=True,hide_index=True)
    if not verification["valid"]: st.warning("Approval disabled because verification did not pass.")
    else:
        st.session_state.approved=st.checkbox("I have reviewed the proposed schedule and approve this version.",value=st.session_state.approved)
        if st.session_state.approved:
            output=io.BytesIO()
            with pd.ExcelWriter(output,engine="openpyxl") as writer:
                plan.to_excel(writer,index=False,sheet_name="Verified Schedule")
                if baseline and not baseline["plan"].empty: baseline["plan"].to_excel(writer,index=False,sheet_name="Baseline Schedule")
                triage.to_excel(writer,index=False,sheet_name="Agent Triage")
                pd.DataFrame(verification["violations"]).to_excel(writer,index=False,sheet_name="Verification")
                result["enriched_bookings"].to_excel(writer,index=False,sheet_name="Bookings")
            st.download_button("Export approved schedule to Excel",data=output.getvalue(),file_name="workshop_rush_approved_schedule.xlsx",mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",type="primary")
            st.caption("Approval is a local demo state; no external customer notifications are sent.")

st.divider(); st.caption("Workshop Rush · DWR-Bench research prototype · Synthetic data only · LLM output is advisory; CP-SAT and independent verification govern schedule validity.")
