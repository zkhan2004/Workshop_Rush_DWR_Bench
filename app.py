from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.data_prep import generate_workshop_day
from src.agents import run_neuro_symbolic_pipeline
from src.evaluation import evaluate_plan
from src.baseline_agent import greedy_schedule


# ---------------------------------------------------------------------
# Page setup and visual system
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="Workshop Rush | Operations Centre",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAVY = "#101B2D"
PANEL = "#17263B"
PANEL_ALT = "#1D3048"
TEAL = "#35C6B0"
BLUE = "#6CA6FF"
AMBER = "#F2B45B"
RED = "#F07878"
TEXT = "#F3F6FA"
MUTED = "#A9B8CA"
GRID = "rgba(169,184,202,0.16)"
PRIORITY_COLORS = {
    "CRITICAL": RED,
    "HIGH": AMBER,
    "NORMAL": BLUE,
    "LOW": "#91A3B8",
}

st.markdown(
    f"""
    <style>
    :root {{
      color-scheme: dark;
      --primary-color: {TEAL};
      --background-color: {NAVY};
      --secondary-background-color: {PANEL};
      --text-color: {TEXT};
    }}
    [data-testid="stAppViewContainer"] {{ background: {NAVY}; }}
    [data-testid="stHeader"] {{ background: rgba(16,27,45,.94); }}
    [data-testid="stSidebar"] {{ background: #0C1728; border-right: 1px solid {GRID}; }}
    [data-testid="stSidebar"] * {{ color: {TEXT}; }}
    #MainMenu, footer {{ visibility: hidden; }}
    .block-container {{ max-width: 1600px; padding-top: 1.6rem; padding-bottom: 3rem; }}
    h1,h2,h3 {{ color: {TEXT} !important; letter-spacing: -.025em; }}
    p, label, .stMarkdown {{ color: {TEXT}; }}
    .eyebrow {{ color: {TEAL}; font-size: .74rem; font-weight: 750; letter-spacing: .16em; text-transform: uppercase; }}
    .hero {{
      padding: 1.65rem 1.9rem; border: 1px solid rgba(53,198,176,.25);
      border-radius: 18px; background: linear-gradient(115deg,#1C3550 0%,#17263B 58%,#142238 100%);
      margin-bottom: 1.25rem;
    }}
    .hero-title {{ color: {TEXT}; font-size: 2.15rem; font-weight: 780; margin: .25rem 0 .35rem; }}
    .hero-sub {{ color: {MUTED}; font-size: .96rem; margin: 0; }}
    .status-pill {{
      display: inline-block; border-radius: 999px; padding: .35rem .72rem;
      font-size: .78rem; font-weight: 700; background: rgba(53,198,176,.14);
      border: 1px solid rgba(53,198,176,.4); color: #8CE6D8;
    }}
    .metric-card {{
      background: linear-gradient(145deg,{PANEL_ALT},{PANEL});
      border: 1px solid {GRID}; border-radius: 15px; padding: 1rem 1.1rem;
      min-height: 112px;
    }}
    .metric-label {{ color: {MUTED}; font-size: .78rem; font-weight: 650; }}
    .metric-value {{ color: {TEXT}; font-size: 1.85rem; line-height: 1.35; font-weight: 760; }}
    .metric-foot {{ color: {MUTED}; font-size: .72rem; }}
    .section-kicker {{ color: {TEAL}; font-size: .72rem; font-weight: 750; letter-spacing: .12em; text-transform: uppercase; }}
    .panel-note {{ color: {MUTED}; font-size: .86rem; }}
    div[data-testid="stMetric"] {{
      background: linear-gradient(145deg,{PANEL_ALT},{PANEL});
      border: 1px solid {GRID}; border-radius: 15px; padding: .8rem 1rem;
    }}
    div[data-testid="stMetric"] label {{ color: {MUTED}; }}
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {{ color: {TEXT}; }}
    div[data-testid="stTabs"] button {{ color: {MUTED}; font-weight: 650; }}
    div[data-testid="stTabs"] button[aria-selected="true"] {{ color: {TEAL}; border-bottom-color: {TEAL}; }}
    div[data-testid="stDataFrame"] {{ border: 1px solid {GRID}; border-radius: 12px; overflow: hidden; background: {PANEL}; }}
    [data-testid="stDataFrame"] iframe {{ color-scheme: dark; }}
    [data-testid="stDataFrame"] * {{ color-scheme: dark; }}
    [data-testid="stTable"] {{ color: {TEXT}; background: {PANEL}; }}
    [data-testid="stDataFrame"] [role="grid"] {{ background: {PANEL}; color: {TEXT}; }}
    [data-testid="stDataFrame"] [role="columnheader"] {{ background: #223750; color: {TEXT}; }}
    [data-testid="stDataFrame"] [role="gridcell"] {{ background: {PANEL}; color: {TEXT}; }}
    [data-testid="stDataFrame"] [role="row"]:hover [role="gridcell"] {{ background: #263D58; color: #FFFFFF; }}
    [data-testid="stDataFrame"] canvas {{ color-scheme: dark; }}
    .stButton button[kind="primary"] {{ background: {TEAL}; color: #082126; border: 0; font-weight: 750; }}
    .stButton button {{ border-radius: 10px; }}
    hr {{ border-color: {GRID}; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def create_day(seed: int, regime: str = "Peak/Rush"):
    return generate_workshop_day(
        seed=seed,
        regime=regime,
        day_id=f"LIVE-{seed}",
    )


def minute_label(value):
    if pd.isna(value):
        return "—"
    total = 8 * 60 + int(value)
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


def style_figure(fig, height=330):
    fig.update_layout(
        template="plotly_dark",
        height=height,
        margin=dict(l=12, r=12, t=35, b=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT, family="Arial"),
        legend=dict(font=dict(color=MUTED)),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, tickfont=dict(color=MUTED))
    return fig


def metric_card(label, value, foot=""):
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-foot">{foot}</div></div>',
        unsafe_allow_html=True,
    )


def readable_plan(plan):
    if plan.empty:
        return plan
    view = plan.copy()
    view["Start"] = view["start_min"].apply(minute_label)
    view["Finish"] = view["end_min"].apply(minute_label)
    columns = [
        c for c in [
            "job_id", "job_title", "priority", "status", "bay_id",
            "technician_id", "Start", "Finish", "duration_min", "reason",
        ] if c in view.columns
    ]
    return view[columns].rename(
        columns={
            "job_id": "Booking ID",
            "job_title": "Service",
            "priority": "Priority",
            "status": "Decision",
            "bay_id": "Service bay",
            "technician_id": "Technician",
            "duration_min": "Duration (min)",
            "reason": "Scheduling note",
        }
    )


# ---------------------------------------------------------------------
# Scenario state
# ---------------------------------------------------------------------
if "seed" not in st.session_state:
    st.session_state.seed = 42
if "regime" not in st.session_state:
    st.session_state.regime = "Peak/Rush"
if "approved" not in st.session_state:
    st.session_state.approved = False
if "result" not in st.session_state:
    st.session_state.result = None
if "baseline" not in st.session_state:
    st.session_state.baseline = None
if "scenario" not in st.session_state:
    st.session_state.scenario = create_day(st.session_state.seed, st.session_state.regime)

bookings, bays, techs, scenario_meta = st.session_state.scenario

# Reset disruption selectors after a new scenario is generated, before
# Streamlit instantiates the corresponding widgets on this rerun.
if st.session_state.pop("reset_disruption_widgets", False):
    st.session_state["offline_bays"] = [scenario_meta["bay_down"]] if scenario_meta.get("bay_down") else []
    st.session_state["absent_technicians"] = [scenario_meta["absent_technician"]] if scenario_meta.get("absent_technician") else []


# ---------------------------------------------------------------------
# Header and controls
# ---------------------------------------------------------------------
st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">Operations intelligence · DWR-Bench research edition</div>
      <div class="hero-title">Workshop Rush</div>
      <p class="hero-sub">Queue Rescue · Disruption recovery and verified workshop scheduling</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="eyebrow">Control room</div>', unsafe_allow_html=True)
    st.header("Live disruption controls")
    st.caption("Choose the workshop conditions, then apply them to recalculate the schedule.")
    st.info("The demo starts with all resources available. Add an outage or absence to explore disruption recovery.")
    regime_choice = st.selectbox(
        "Workshop demand scenario",
        ["Normal", "Peak/Rush", "Cascading Outage"],
        index=["Normal", "Peak/Rush", "Cascading Outage"].index(scenario_meta["regime"]),
        help="Choose Normal, Peak/Rush or a cascading outage with a bay failure, technician absence and parts delays.",
    )
    default_offline = [scenario_meta["bay_down"]] if scenario_meta.get("bay_down") else []
    default_absent = [scenario_meta["absent_technician"]] if scenario_meta.get("absent_technician") else []
    offline = st.multiselect(
        "Service bays unavailable",
        bays.bay_id.tolist(),
        default=default_offline,
        key="offline_bays",
        help="Select one or more bays that are unavailable for this scenario.",
    )
    absent = st.multiselect(
        "Technicians absent", techs.tech_id.tolist(), default=default_absent,
        key="absent_technicians",
        help="Select technicians who cannot work during this scenario.",
    )
    st.divider()
    seed = st.number_input(
        "Scenario seed", min_value=1, max_value=999999,
        value=int(st.session_state.seed), step=1,
    )
    use_llm = st.toggle(
        "Enable LLM triage",
        value=False,
        help="Requires OPENAI_API_KEY. The language model provides triage only; CP-SAT controls assignments.",
    )
    recalculate = st.button("Recalculate schedule", type="primary", use_container_width=True)
    if st.button("Create scenario from seed", use_container_width=True):
        st.session_state.seed = int(seed)
        st.session_state.regime = regime_choice
        st.session_state.scenario = create_day(st.session_state.seed, regime_choice)
        st.session_state.reset_disruption_widgets = True
        st.session_state.result = None
        st.session_state.baseline = None
        st.session_state.approved = False
        st.session_state.pop("last_config", None)
        st.rerun()
    st.divider()
    st.caption(f"Scenario: {scenario_meta['day_id']}")
    st.caption(f"Regime: {scenario_meta['regime']}")
    st.caption(f"Target utilization: {scenario_meta['target_utilization']:.0%}")
    st.caption("Synthetic demonstration data only.")

current_config = (tuple(sorted(offline)), tuple(sorted(absent)), bool(use_llm))
config_changed = st.session_state.get("last_config") != current_config

if recalculate or st.session_state.result is None or config_changed:
    with st.spinner("Running triage, CP-SAT optimization and independent verification..."):
        try:
            st.session_state.result = run_neuro_symbolic_pipeline(
                bookings, bays, techs, offline, absent,
                use_llm=use_llm, time_limit=15,
            )
            baseline_config = current_config
            if (
                st.session_state.baseline is None
                or st.session_state.get("baseline_config") != baseline_config
            ):
                comparison_bookings = st.session_state.result["enriched_bookings"]
                greedy_plan = greedy_schedule(
                    comparison_bookings, bays, techs, offline, absent
                )
                st.session_state.baseline = {
                    "plan": greedy_plan,
                    "enriched_bookings": comparison_bookings.copy(),
                    "solver": {
                        "status": "GREEDY_BASELINE",
                        "publishable": True,
                        "method": "Priority-first earliest-feasible heuristic",
                    },
                }
                st.session_state.baseline_config = baseline_config
            st.session_state.approved = False
            st.session_state.last_config = current_config
        except Exception as exc:
            st.error(f"Scheduling could not run: {exc}")
            st.info("Check the project dependencies with: pip install -r requirements.txt")
            st.stop()

result = st.session_state.result
if result is None:
    st.stop()

plan = result["plan"].copy()
verification = result["verification"]
triage = result["triage"].copy()
solver = result["solver"]
enriched = result["enriched_bookings"].copy()
metrics = evaluate_plan(plan, enriched)
baseline = st.session_state.baseline
base_metrics = evaluate_plan(baseline["plan"], baseline["enriched_bookings"]) if baseline else {}

publishable = bool(verification.get("valid") and solver.get("publishable"))
status_color = "green" if publishable else "red"
status_text = "VERIFIED SCHEDULE" if publishable else "REVIEW REQUIRED"

if not plan.empty:
    plan = plan.merge(
        enriched[["job_id", "job_title", "due_min", "release_min"]],
        on="job_id", how="left",
    )

scheduled = plan[plan.status == "SCHEDULED"].copy() if not plan.empty else pd.DataFrame()
escalated = plan[plan.status == "ESCALATED"].copy() if not plan.empty else pd.DataFrame()
booking_count = len(bookings)
scheduled_count = len(scheduled)
escalated_count = len(escalated)
completion_rate = (scheduled_count + escalated_count) / booking_count if booking_count else 1.0
mean_tardiness = metrics.get("mean_tardiness_min")
on_time_rate = metrics.get("on_time_rate")
mean_tardiness_text = f"{float(mean_tardiness):.1f} min" if mean_tardiness is not None else "—"
on_time_rate_text = f"{float(on_time_rate):.0%}" if on_time_rate is not None else "—"

st.markdown(
    f'<span class="status-pill">{status_text}</span> '
    f'<span class="panel-note">Solver: {solver.get("status", "UNKNOWN")} · '
    f'Independent audit: {"passed" if verification.get("valid") else "failed"}</span>',
    unsafe_allow_html=True,
)
st.write("")

# KPI strip
k1, k2, k3, k4, k5 = st.columns(5)
with k1:
    metric_card("TOTAL BOOKINGS", f"{booking_count}", "Decisions required")
with k2:
    metric_card("SCHEDULED", f"{scheduled_count}", f"{scheduled_count / booking_count:.0%} of bookings" if booking_count else "—")
with k3:
    metric_card("ESCALATED", f"{escalated_count}", "Manager follow-up required")
with k4:
    metric_card("MEAN TARDINESS", mean_tardiness_text, f"On-time rate: {on_time_rate_text}")
with k5:
    metric_card("CONSTRAINT VIOLATIONS", f"{verification.get('violation_count', 0)}", "Independent verification")


# ---------------------------------------------------------------------
# Main dashboard tabs
# ---------------------------------------------------------------------
schedule_tab, insights_tab, benchmark_tab, manager_tab = st.tabs(
    ["Today's workshop", "AI & decisions", "Research & results", "Manager approval"]
)

with schedule_tab:
    left, right = st.columns([1.65, 1])
    with left:
        st.markdown('<div class="section-kicker">Resource allocation</div>', unsafe_allow_html=True)
        st.subheader("Workshop schedule")
        st.markdown('<p class="panel-note">Each bar represents a scheduled service. Hover to inspect the booking and assigned technician. The workday starts at 08:00.</p>', unsafe_allow_html=True)
        if not scheduled.empty:
            timeline = scheduled.copy()
            timeline["Start"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(timeline.start_min, unit="m")
            timeline["Finish"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(timeline.end_min, unit="m")
            fig = px.timeline(
                timeline, x_start="Start", x_end="Finish", y="bay_id",
                color="priority", hover_name="job_id",
                hover_data={"job_title": True, "technician_id": True, "duration_min": True, "Start": False, "Finish": False},
                color_discrete_map=PRIORITY_COLORS,
                category_orders={"priority": ["CRITICAL", "HIGH", "NORMAL", "LOW"]},
            )
            fig.update_yaxes(autorange="reversed", title="Service bay")
            fig.update_xaxes(tickformat="%H:%M", title="Workshop time")
            fig = style_figure(fig, 440)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No bookings can be scheduled under the selected disruption conditions.")
    with right:
        st.markdown('<div class="section-kicker">Booking outcomes</div>', unsafe_allow_html=True)
        st.subheader("Decision breakdown")
        outcome = pd.DataFrame({
            "Decision": ["Scheduled", "Escalated"],
            "Bookings": [scheduled_count, escalated_count],
        })
        fig = px.pie(
            outcome, names="Decision", values="Bookings", hole=.72,
            color="Decision",
            color_discrete_map={"Scheduled": TEAL, "Escalated": AMBER},
        )
        fig.update_traces(textposition="outside", textinfo="label+value", marker=dict(line=dict(color=NAVY, width=3)))
        fig = style_figure(fig, 300)
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        st.markdown('<div class="section-kicker">Priority profile</div>', unsafe_allow_html=True)
        if not bookings.empty:
            priority_counts = bookings["priority"].value_counts().reindex(
                ["CRITICAL", "HIGH", "NORMAL", "LOW"], fill_value=0
            ).rename_axis("Priority").reset_index(name="Bookings")
            pfig = px.bar(
                priority_counts, x="Priority", y="Bookings", color="Priority",
                color_discrete_map=PRIORITY_COLORS,
            )
            pfig = style_figure(pfig, 245)
            pfig.update_layout(showlegend=False)
            st.plotly_chart(pfig, use_container_width=True)

    st.divider()
    st.markdown('<div class="section-kicker">Booking-level detail</div>', unsafe_allow_html=True)
    st.subheader("Revised booking plan")
    plan_view = readable_plan(plan)
    if not plan_view.empty:
        st.dataframe(plan_view, use_container_width=True, hide_index=True, height=390)
    else:
        st.info("No booking decisions are available.")

    with st.expander("Disruption impact and baseline comparison"):
        st.write(
            f"Unavailable bays: {', '.join(offline) if offline else 'None'}  ·  "
            f"Absent technicians: {', '.join(absent) if absent else 'None'}"
        )
        if baseline is not None:
            comparison = pd.DataFrame([
                {"Measure": "Scheduled bookings", "Baseline": base_metrics.get("scheduled", 0), "Current": metrics.get("scheduled", 0)},
                {"Measure": "Escalated bookings", "Baseline": base_metrics.get("escalated", 0), "Current": metrics.get("escalated", 0)},
                {"Measure": "Mean tardiness (min)", "Baseline": base_metrics.get("mean_tardiness_min", 0), "Current": metrics.get("mean_tardiness_min", 0)},
            ])
            st.dataframe(comparison, use_container_width=True, hide_index=True)

    if not escalated.empty:
        st.markdown('<div class="section-kicker">Requires attention</div>', unsafe_allow_html=True)
        st.subheader("Escalated bookings")
        st.dataframe(
            readable_plan(escalated),
            use_container_width=True,
            hide_index=True,
        )

with insights_tab:
    st.markdown('<div class="section-kicker">Multi-agent decision support</div>', unsafe_allow_html=True)
    st.subheader("Agent 2 · AI triage")
    st.markdown('<p class="panel-note">Triage interprets advisor notes and customer context, proposes urgency and possible lower-priority deferrals, and passes those advisory preferences to CP-SAT. It never assigns bays, technicians or appointment times.</p>', unsafe_allow_html=True)
    if use_llm and not os.getenv("OPENAI_API_KEY"):
        st.warning("LLM triage is enabled in the controls, but OPENAI_API_KEY is not configured. This run uses the transparent rule-based fallback; no LLM decision should be reported.")
    triage_sources = triage["source"].value_counts().to_dict() if not triage.empty and "source" in triage else {}
    llm_decisions = int(triage_sources.get("openai_structured", 0))
    fallback_decisions = int(len(triage) - llm_decisions) if use_llm else 0
    t1, t2, t3 = st.columns(3)
    with t1:
        metric_card("STRUCTURED LLM DECISIONS", str(llm_decisions), "Confirmed model tool-calls")
    with t2:
        metric_card("RULE-BASED DECISIONS", str(len(triage) - llm_decisions), "Transparent triage outputs")
    with t3:
        metric_card("LLM FALLBACKS", str(fallback_decisions), "Only relevant when LLM is enabled")
    if not triage.empty:
        triage_view = triage.merge(
            bookings[["job_id", "job_title", "priority", "customer_tier", "parts_delayed"]],
            on="job_id", how="left",
        )
        triage_cols = [
            c for c in [
                "job_id", "job_title", "priority", "recommended_priority",
                "customer_tier", "parts_delayed", "compensation_tier",
                "rationale", "recovery_action", "tradeoff_rationale",
                "displacement_candidate_job_ids", "source",
            ]
            if c in triage_view.columns
        ]
        st.dataframe(
            triage_view[triage_cols].rename(columns={
                "job_id": "Booking ID", "job_title": "Service",
                "priority": "Recorded priority", "recommended_priority": "Triage priority",
                "customer_tier": "Customer tier", "parts_delayed": "Parts delay",
                "compensation_tier": "Recovery recommendation", "rationale": "Reason",
                "recovery_action": "Recovery action proposal",
                "tradeoff_rationale": "Trade-off explanation",
                "displacement_candidate_job_ids": "Possible deferred bookings",
                "source": "Triage source",
            }),
            use_container_width=True, hide_index=True, height=360,
        )

    st.divider()
    st.markdown('<div class="section-kicker">Agent 1 · Constraint optimizer</div>', unsafe_allow_html=True)
    st.subheader("Solver performance")
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        metric_card("SOLVER STATUS", str(solver.get("status", "—")), "OR-Tools CP-SAT")
    with s2:
        metric_card("TOTAL SOLVE TIME", f"{float(solver.get('total_solver_wall_time_sec', solver.get('wall_time_sec')) or 0):.3f}s", "Across all CP-SAT attempts")
    with s3:
        metric_card("REPLAN ATTEMPTS", str(solver.get("replan_attempts", 0)), "Bounded feedback loop")
    with s4:
        metric_card("FEEDBACK EXCLUSIONS", str(solver.get("verifier_feedback_exclusions", 0)), "Rejected assignments")

    history = solver.get("replan_history", [])
    if history:
        st.subheader("Replanning trace")
        history_df = pd.DataFrame(history).rename(columns={
            "attempt": "Attempt", "solver_status": "Solver status",
            "verification_valid": "Verification passed",
            "violation_count": "Violations",
            "forbidden_assignment_count": "Excluded assignments",
            "solver_wall_time_sec": "Solver wall time (s)",
        })
        st.dataframe(history_df, use_container_width=True, hide_index=True)

    st.subheader("Independent verification")
    v1, v2, v3 = st.columns(3)
    with v1:
        metric_card("VERIFICATION", "PASSED" if verification.get("valid") else "FAILED", "Independent hard-constraint audit")
    with v2:
        metric_card("DECISIONS COMPLETE", f"{verification.get('completeness_rate', 0):.0%}", f"{verification.get('decision_count', 0)} / {verification.get('booking_count', 0)} bookings")
    with v3:
        metric_card("VIOLATIONS", str(verification.get("violation_count", 0)), "Expected: zero")
    violations = verification.get("violations", [])
    if violations:
        st.error("The proposed schedule has verification findings. It must not be approved.")
        st.dataframe(pd.DataFrame(violations), use_container_width=True, hide_index=True)
    else:
        st.success("No hard-constraint violations were detected. Every booking has a recorded decision.")
    with st.expander("Technical metadata (JSON)"):
        st.json(solver)
        st.json(verification)

with benchmark_tab:
    st.markdown('<div class="section-kicker">Research workspace</div>', unsafe_allow_html=True)
    st.subheader("Dynamic Workshop Rescheduling Benchmark")
    st.caption("Explore the synthetic benchmark, inspect the scenario design and review experiment outputs. Technical run commands are kept in a collapsed guide below.")
    st.write(
        "DWR-Bench is a reproducible synthetic benchmark for dynamic workshop scheduling. "
        "It contains 2,000 generated workshop days and 67,168 booking records in the committed v1.0.0 dataset."
    )

    days_path = ROOT / "data" / "dwr_bench_days.csv"
    jobs_path = ROOT / "data" / "dwr_bench_bookings.csv"
    if days_path.exists() and jobs_path.exists():
        try:
            bench_days = pd.read_csv(days_path)
            bench_jobs = pd.read_csv(jobs_path)
            d1, d2, d3, d4 = st.columns(4)
            with d1:
                metric_card("GENERATED DAYS", f"{len(bench_days):,}", "Committed benchmark")
            with d2:
                metric_card("BOOKING RECORDS", f"{len(bench_jobs):,}", "Synthetic jobs")
            with d3:
                metric_card("REGIMES", str(bench_days["regime"].nunique()), "Normal · Peak · Outage")
            with d4:
                metric_card("DURATION VALUES", str(bench_jobs["duration_min"].nunique()), "Distinct sampled durations")

            regime_summary = (
                bench_days.groupby("regime")["realized_bay_utilization"]
                .agg(days="count", mean_utilization="mean", minimum="min", maximum="max")
                .reset_index()
            )
            rng = np.random.default_rng(20261215)
            ci_bounds = {}
            for regime_name, regime_rows in bench_days.groupby("regime"):
                values = regime_rows["realized_bay_utilization"].dropna().to_numpy(dtype=float)
                if len(values):
                    boot_means = np.array([
                        rng.choice(values, size=len(values), replace=True).mean()
                        for _ in range(1000)
                    ])
                    ci_bounds[regime_name] = (
                        float(np.quantile(boot_means, 0.025)),
                        float(np.quantile(boot_means, 0.975)),
                    )
                else:
                    ci_bounds[regime_name] = (np.nan, np.nan)
            regime_summary["mean_utilization_95_ci"] = regime_summary["regime"].map(
                lambda name: (
                    f"{ci_bounds[name][0]:.1%}–{ci_bounds[name][1]:.1%}"
                    if np.isfinite(ci_bounds[name][0]) else "—"
                )
            )
            target_bands = {
                "Normal": (0.65, 0.75),
                "Peak/Rush": (0.85, 0.95),
                "Cascading Outage": (0.85, 0.95),
            }
            regime_summary["target_band"] = regime_summary["regime"].map(
                {key: f"{low:.0%}–{high:.0%}" for key, (low, high) in target_bands.items()}
            )
            regime_summary["days_in_target_band"] = regime_summary.apply(
                lambda row: int(
                    bench_days.loc[bench_days["regime"] == row["regime"], "realized_bay_utilization"]
                    .between(*target_bands[row["regime"]]).sum()
                ),
                axis=1,
            )
            regime_summary["mean_utilization"] = regime_summary["mean_utilization"].map(lambda value: f"{value:.1%}")
            regime_summary["minimum"] = regime_summary["minimum"].map(lambda value: f"{value:.1%}")
            regime_summary["maximum"] = regime_summary["maximum"].map(lambda value: f"{value:.1%}")
            st.subheader("Observed utilization by operating regime")
            st.caption("95% bootstrap confidence intervals summarize variability across generated synthetic days; they are not real-world population confidence intervals.")
            st.dataframe(regime_summary, use_container_width=True, hide_index=True)

            util_fig = px.box(
                bench_days, x="regime", y="realized_bay_utilization", color="regime",
                points=False, title="Realized bay workload utilization",
            )
            util_fig.update_yaxes(tickformat=".0%", title="Bay utilization")
            st.plotly_chart(style_figure(util_fig, 340), use_container_width=True)

            duration_fig = px.histogram(
                bench_jobs, x="duration_min", nbins=30,
                title="Stochastic repair-duration distribution",
            )
            duration_fig.update_xaxes(title="Sampled repair duration (minutes)")
            duration_fig.update_yaxes(title="Booking records")
            st.plotly_chart(style_figure(duration_fig, 320), use_container_width=True)

            delayed = bench_jobs.copy()
            delayed["parts_delayed"] = delayed["parts_delayed"].astype(str).str.lower().isin(["true", "1"])
            delay_counts = delayed.groupby("day_id")["parts_delayed"].sum().rename("delayed_jobs")
            outage_days = bench_days[bench_days["regime"] == "Cascading Outage"]
            outage_delay_count = int(delay_counts.reindex(outage_days["day_id"]).fillna(0).sum())
            st.caption(
                f"Duration range: {bench_jobs['duration_min'].min()}–{bench_jobs['duration_min'].max()} minutes. "
                f"Cascading-outage delayed-parts records: {outage_delay_count}. "
                "All records are synthetic; these statistics describe the generator, not a real workshop population."
            )
        except Exception as exc:
            st.warning(f"Benchmark data could not be profiled: {exc}")
    else:
        st.warning("The committed DWR-Bench CSV files were not found in the data directory.")

    st.subheader("Live scenario: greedy baseline versus CP-SAT")
    compare = pd.DataFrame([
        {"Measure": "Scheduled bookings", "Greedy baseline": base_metrics.get("scheduled", 0), "CP-SAT": metrics.get("scheduled", 0)},
        {"Measure": "Escalated bookings", "Greedy baseline": base_metrics.get("escalated", 0), "CP-SAT": metrics.get("escalated", 0)},
        {"Measure": "Mean tardiness (min)", "Greedy baseline": base_metrics.get("mean_tardiness_min"), "CP-SAT": metrics.get("mean_tardiness_min")},
        {"Measure": "On-time rate", "Greedy baseline": base_metrics.get("on_time_rate"), "CP-SAT": metrics.get("on_time_rate")},
    ])
    st.dataframe(compare, use_container_width=True, hide_index=True)
    st.caption(
        "Both methods receive the same live bookings, unavailable bays and absent technicians. "
        "The greedy method is a deterministic priority-first heuristic; CP-SAT optimizes the constrained objective."
    )

    # Display persisted paired experiment results when a researcher has run them locally.
    comparison_path = ROOT / "data" / "agent_comparison_results.csv"
    summary_path = ROOT / "data" / "agent_comparison_summary.json"
    st.subheader("Paired triage experiment results")
    if comparison_path.exists():
        try:
            experiment_rows = pd.read_csv(comparison_path)
            st.caption("Results below are loaded from the last saved paired experiment. Check the requested mode and LLM fallback counts before interpreting the comparison.")
            if "triage_mode_requested" in experiment_rows.columns:
                mode_summary = experiment_rows.groupby("triage_mode_requested").agg(
                    evaluated_days=("day_id", "nunique"),
                    mean_scheduled=("scheduled", "mean"),
                    mean_escalated=("escalated", "mean"),
                    verification_pass_rate=("verification_valid", "mean"),
                    structured_llm_decisions=("triage_structured_llm_count", "sum"),
                    rule_fallback_decisions=("triage_rule_fallback_count", "sum"),
                ).reset_index()
                st.dataframe(mode_summary, use_container_width=True, hide_index=True)
                if {"triage_mode_requested", "scheduled"}.issubset(experiment_rows.columns):
                    chart = px.box(
                        experiment_rows, x="triage_mode_requested", y="scheduled",
                        color="triage_mode_requested", points="all",
                        title="Scheduled bookings by requested triage mode",
                    )
                    st.plotly_chart(style_figure(chart, 320), use_container_width=True)
            if summary_path.exists():
                import json
                with open(summary_path, "r", encoding="utf-8") as summary_file:
                    experiment_summary = json.load(summary_file)
                with st.expander("Paired differences and experiment metadata"):
                    st.json(experiment_summary.get("paired_llm_minus_rules", {}))
                    st.json(experiment_summary.get("mode_summary", {}))
            st.download_button(
                "Download paired experiment results (CSV)",
                data=experiment_rows.to_csv(index=False).encode("utf-8"),
                file_name="agent_comparison_results.csv",
                mime="text/csv",
            )
        except Exception as exc:
            st.warning(f"Saved paired experiment results could not be displayed: {exc}")
    else:
        st.info("No paired triage experiment has been run yet. Use the collapsed researcher run guide below; the results will appear here automatically when the CSV is saved in the data folder.")

    st.subheader("What the benchmark measures")
    metric_cols = st.columns(3)
    with metric_cols[0]:
        st.markdown("**Operational outcomes**")
        st.write("Scheduled and escalated jobs, on-time rate, mean tardiness and resource utilisation.")
    with metric_cols[1]:
        st.markdown("**Solver performance**")
        st.write("CP-SAT status, solve time, bounded replanning attempts and comparison with the greedy baseline.")
    with metric_cols[2]:
        st.markdown("**Reliability**")
        st.write("Independent constraint checks, verification pass rate and unresolved review cases.")

    st.subheader("Research workflow")
    flow_cols = st.columns(4)
    workflow = [
        ("1 · Generate", "Create the seeded synthetic benchmark."),
        ("2 · Profile", "Check data quality and utilisation targets."),
        ("3 · Evaluate", "Run paired solver and triage experiments."),
        ("4 · Report", "Compare outcomes with uncertainty intervals."),
    ]
    for column, (heading, description) in zip(flow_cols, workflow):
        with column:
            st.markdown(f"**{heading}**")
            st.caption(description)

    with st.expander("Technical run guide · commands for researchers", expanded=False):
        st.write("Run these commands from the repository root. Dataset generation and solver evaluation are separate steps.")
        st.markdown("**1. Generate the 2,000-day synthetic dataset**")
        st.code("python -m src.data_prep", language="bash")
        st.markdown("**2. Analyse dataset integrity and statistical profiles**")
        st.code("python scripts/analyze_benchmark.py", language="bash")
        st.markdown("**3. Run a reproducible 30-day CP-SAT and greedy comparison**")
        st.code("python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5", language="bash")
        st.markdown("**4. Run paired rule-based versus LLM triage experiments**")
        st.code("python scripts/run_agent_comparison.py --days 2000 --evaluate-days 3 --seed 20261214 --time-limit 5 --triage-modes both", language="bash")
        st.markdown("**5. Check generator sensitivity across three independent seeds**")
        st.code("python scripts/run_sensitivity.py --seeds 20261214,20261215,20261216 --days-per-seed 2000", language="bash")
        st.warning("The paired LLM experiment makes an API request for each booking and each feedback-driven re-triage. Start with 3 days, confirm API usage, then increase the sample. It requires OPENAI_API_KEY. A requested LLM run that falls back to rules is explicitly counted in the output.")
        st.caption("The 2,000-day dataset is not the same as 2,000 solver-evaluated days. Always report generated days, attempted days, completed days, solver calls, solver statuses and the per-call time limit separately.")
    with st.expander("Statistical interpretation and limitations"):
        st.write(
            "The generator uses log-normal repair-duration sampling and fixed, documented scenario assumptions. "
            "Bootstrap confidence intervals quantify variation across generated days; they do not establish "
            "external validity against real workshop operations. Domain calibration and real-world validation "
            "remain future research requirements."
        )

with manager_tab:
    st.markdown('<div class="section-kicker">Human-in-the-loop governance</div>', unsafe_allow_html=True)
    st.subheader("Manager review and export")
    st.write("Review the proposed schedule and unresolved bookings before approving this version.")
    if not publishable:
        st.error("Approval is disabled because the solver result is not publishable or independent verification did not pass.")
    else:
        st.success("The current schedule is eligible for manager review.")
        if not escalated.empty:
            st.warning(f"{len(escalated)} booking(s) require a manager decision or customer recovery plan.")
            st.dataframe(readable_plan(escalated), use_container_width=True, hide_index=True)
        st.session_state.approved = st.checkbox(
            "I have reviewed this schedule and approve this version.",
            value=st.session_state.approved,
        )
        if st.session_state.approved:
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine="openpyxl") as writer:
                plan.to_excel(writer, index=False, sheet_name="Verified Schedule")
                triage.to_excel(writer, index=False, sheet_name="Agent Triage")
                pd.DataFrame(verification.get("violations", [])).to_excel(writer, index=False, sheet_name="Verification")
                enriched.to_excel(writer, index=False, sheet_name="Bookings")
                if baseline is not None and not baseline["plan"].empty:
                    baseline["plan"].to_excel(writer, index=False, sheet_name="Baseline Schedule")
            st.download_button(
                "Download approved schedule (Excel)",
                data=output.getvalue(),
                file_name="workshop_rush_approved_schedule.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
            )
            st.caption("Approval is recorded in this demo session. No customer messages are sent.")

st.divider()
st.caption(
    "Workshop Rush · DWR-Bench research prototype · Synthetic data only · "
    "LLM triage is advisory; CP-SAT scheduling and independent verification govern schedule validity."
)
