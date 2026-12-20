# Workshop Rush: Research Upgrade Handover

**Project:** Workshop Rush — Constraint-Aware Disruption Recovery and Live Replanning  
**Research extension:** Dynamic Workshop Rescheduling Benchmark (DWR-Bench) and a verifiable neuro-symbolic multi-agent architecture  
**Prepared for:** Professor Siddhaling  
**Project team:** Zuha Khan and Sana Fathima  
**Repository:** https://github.com/zkhan2004/Workshop_Rush_DWR_Bench  
**Current branch:** `research-upgrade` (the professor-submission changes were merged from `professor-submission-upgrade`)

## 1. Purpose of this handover

This handover maps the current research-upgrade implementation to the feedback provided on the hackathon project. It distinguishes implemented software from experiments that still require execution. The benchmark is synthetic; no real workshop or customer records are represented.

## 2. Response to the review comments

| Review requirement | Implementation in the repository |
|---|---|
| Move beyond a static single-agent rule engine | The original greedy scheduler is retained as a baseline. The upgraded pipeline separates triage, constraint optimization and independent verification. |
| Expand the small demonstration dataset | DWR-Bench generator creates 2,000 reproducible synthetic workshop days by default, with a recorded seed and manifest. |
| Include Normal, Peak/Rush and Cascading Outage regimes | The generator creates a balanced set of the three regimes. Normal targets 65–75% bay utilization; Peak/Rush and Cascading Outage target 85–95%. |
| Model stochastic repair durations | Repair durations are sampled from a clipped log-normal distribution (25–240 minutes), rather than fixed 15-minute multiples. |
| Use formal constraint optimization | Agent 1 uses Google OR-Tools CP-SAT to assign compatible bays and technicians while enforcing resource non-overlap, release times, shift windows and workshop horizon. |
| Add LLM-supported triage and negotiation | Agent 2 accepts unstructured advisor notes and returns structured urgency, recovery, compensation and trade-off recommendations. A transparent rules fallback is available. |
| Prevent an LLM from editing the timetable directly | Agent 2 cannot assign bays, technicians or start/end times. CP-SAT remains the scheduling authority. |
| Add closed-loop verification | An independent verifier checks the proposed schedule. Failed assignments can be excluded and the optimizer can be called again within a bounded replanning loop. |
| Preserve a baseline for comparison | The original greedy scheduler is retained for paired comparisons against the upgraded pipeline. |

## 3. Architecture

1. **Agent 2 — Triage and recovery negotiation:** interprets advisor notes and booking context; returns structured recommendations. Recommendations are advisory.
2. **Agent 1 — Symbolic scheduling optimizer:** CP-SAT selects feasible job, bay and technician assignments, minimizing priority-weighted escalation, tardiness and makespan.
3. **Independent verifier:** audits completeness, compatibility, release/shift/horizon constraints, resource availability and overlapping intervals.
4. **Closed-loop controller:** if verification fails, it sends structured findings back into the pipeline and excludes rejected job/resource combinations before bounded replanning. Only a verified feasible plan is marked publishable.

The LLM is not trusted to enforce operational constraints. Hard constraints are encoded in CP-SAT and checked independently after solving.

## 4. Benchmark design

The default benchmark contains 2,000 synthetic days, balanced across the three workload regimes. The committed manifest records the generation seed, regime counts, booking-record count, duration model and synthetic-data status.

For Cascading Outage, each day includes:
- at least one unavailable service bay;
- at least one absent technician; and
- at least one booking with a parts-delay dependency.

The generator now enforces the third condition even in the event that no booking receives a parts delay from the initial stochastic draw. The benchmark analyzer checks all three conditions rather than relying only on the regime label.

## 5. Reproducibility and execution

Create a clean Python environment, install the project dependencies, then run:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python scripts/analyze_benchmark.py
```

Run a stratified CP-SAT comparison on 300 of the 2,000 generated days:

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 300 --seed 20261214 --time-limit 5 --output data/research_run
```

Run the generator sensitivity analysis across independent seeds:

```bash
python scripts/run_sensitivity.py --seeds 20261214,20261215,20261216 --days-per-seed 2000 --output data/research_sensitivity
```

Run a small no-API triage comparison first:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes rules --output data/research_rules
```

The optional LLM condition requires an `OPENAI_API_KEY` and may incur API costs because the current implementation can make a triage call per booking and may call triage again after verifier feedback. Run it only after checking API access and budget:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes both --output data/research_llm
```

## 6. What must be reported from the experiments

Do not treat 2,000 generated days as 2,000 solver-evaluated days unless the experiment actually evaluates all 2,000. For every run, report separately:

- generated days, evaluated days, seed and regime distribution;
- solver calls, per-call time limit, per-attempt statuses and total solver time;
- scheduled, escalated and review-required jobs;
- mean tardiness and on-time rate;
- independent verifier pass rate and violation count;
- greedy-versus-CP-SAT results on identical scenarios;
- LLM structured-decision count, fallback count and fallback rate, if the LLM condition is run;
- bootstrap method, resampling unit, sample size and confidence interval.

Use the output CSV and JSON files from the scripts as the source of reported numbers. Record the exact command, software versions, date and model identifier for each experiment. Do not copy example values or substitute expected values for measured results.

## 7. Limitations and research integrity

- DWR-Bench is a proposed synthetic benchmark, not an industry dataset.
- Workload, repair-duration and disruption parameters are assumptions that need calibration or review by workshop-domain experts.
- Synthetic-data confidence intervals describe variation in generated scenarios; they do not establish real-world population validity.
- A passing unit test demonstrates tested software behaviour, not operational effectiveness.
- A requested LLM run with zero structured LLM decisions is a fallback run, not a successful LLM evaluation.
- No performance improvement should be claimed until paired experiments have been executed and analyzed.
- Real operational deployment would require appropriate privacy, security, human-approval and safety reviews.

## 8. Repository entry points

- `src/data_prep.py` — stochastic scenario and benchmark generation.
- `src/triage_agent.py` — structured LLM triage and deterministic fallback.
- `src/optimizer_agent.py` — CP-SAT scheduling model.
- `src/verification.py` — independent hard-constraint verifier.
- `src/agents.py` — orchestration and bounded replanning.
- `src/baseline_agent.py` — original greedy comparator.
- `scripts/run_benchmark.py` — benchmark generation and CP-SAT evaluation.
- `scripts/run_agent_comparison.py` — paired triage-mode comparison.
- `scripts/run_sensitivity.py` — multi-seed generator sensitivity.
- `scripts/analyze_benchmark.py` — benchmark integrity and statistical profile.
- `docs/RESEARCH_VALIDATION.md` — benchmark interpretation and validation guidance.
- `docs/EXPERIMENT_PROTOCOL.md` — reproducible experiment settings and reporting protocol.
- `.github/workflows/research-experiments.yml` — automated research run; after the PR is merged into the default branch, start it from GitHub Actions using **Run workflow** and download the `workshop-rush-research-results` artifact.

## 9. Current completion status

The architecture, benchmark generator, independent verification loop, baseline comparator and experiment runners are present in the repository. A regression test and benchmark-integrity checks have been added for the simultaneous cascading-outage conditions.

**The full experimental runs and their measured results remain to be generated and reviewed before quantitative conclusions or a final conference manuscript are submitted.** The repository now includes a GitHub Actions workflow for the initial 30-day CP-SAT/greedy evaluation, three-seed generator sensitivity analysis and rules-based triage comparison. It must be manually started after the pull request is merged into the default branch; the generated outputs are retained as a downloadable Actions artifact. Optional LLM experiments are deliberately excluded from the automated run because they require a configured API key and may incur charges. This handover is therefore a technical progress package for academic feedback, not a claim that the final empirical study is complete.
