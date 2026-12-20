# Workshop Rush: Queue Rescue — Neuro-Symbolic DWR-Bench Edition

[Open the Google Colab notebook](https://colab.research.google.com/github/zkhan2004/Workshop_Rush_DWR_Bench/blob/research-upgrade/Workshop_Rush_Colab.ipynb)

A research-oriented upgrade of the original Workshop Rush hackathon application. The Streamlit dashboard supports disruption controls and live replanning, while a CP-SAT optimization agent, triage agent and independent verifier provide an auditable scheduling workflow.

> **Data notice:** DWR-Bench contains fully synthetic workshop scenarios. It does not contain real customer, vehicle or workshop records.

## What is included

- **Streamlit dashboard:** bay-outage and technician-absence controls, live replanning, schedule timeline, KPI summary, booking-level detail, manager review and Excel export.
- **Agent 1 — Constraint and Optimization Agent:** Google OR-Tools CP-SAT assigns jobs to compatible bays and qualified technicians while enforcing equipment compatibility, technician skills, shift windows, release times, workshop closing time and bay/technician non-overlap.
- **Agent 2 — Triage and Explanation Agent:** recommends urgency, compensation tier, recovery action and possible lower-priority displacement candidates using booking notes and portfolio context. Proposed candidate IDs are explicitly passed to CP-SAT as a modest deferral preference; they never override hard constraints. Structured verifier findings can be fed back into triage during replanning. Optional OpenAI structured tool-calling is available when `OPENAI_API_KEY` is configured; a deterministic rule-based fallback is provided.
- **Independent verification:** a separate verifier checks schedule assignments against hard constraints. A schedule is publishable only when the solver returns `OPTIMAL` or `FEASIBLE` and the independent verifier passes.
- **DWR-Bench generator:** creates a reproducible synthetic dataset across Normal, Peak/Rush and Cascading Outage regimes.
- **Greedy baseline:** a separate priority-first, earliest-feasible heuristic that respects the same resource and time constraints, for comparison with CP-SAT under identical live disruptions.
- **Statistical profile:** a reproducible analysis script reports regime utilization, bootstrap 95% confidence intervals, duration coverage and integrity checks, while clearly distinguishing synthetic variability from real-world validity.
- **Research and deployment assets:** Colab notebook, benchmark runner, automated tests, requirements files, Dockerfile and Docker Compose configuration.

## Scenario design

| Regime | Target bay utilization | Scenario characteristics |
|---|---:|---|
| Normal | 65–75% | Standard workshop load |
| Peak/Rush | 85–95% | High booking load |
| Cascading Outage | 85–95% | One bay failure, one technician absence and parts delays in the same workshop day |

Utilization is calculated as total booked job-duration minutes divided by available bay-minutes for the day. Each generated day records target and realized utilization. Job durations are sampled from log-normal distributions and clipped to 25–240 minutes; durations are not snapped to fixed 15-minute intervals.

The generator balances regime counts as evenly as possible and records its seed, counts and duration assumptions in `data/dwr_bench_manifest.json`. For cascading-outage days, the manifest row's `parts_delay_count` equals the number of booking records flagged with `parts_delayed=True`.

## Run locally

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

Open `http://localhost:8501`.

## Deploy the dashboard with Streamlit Community Cloud

The recommended public demo deployment runs directly from GitHub rather than through a temporary Colab tunnel.

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and sign in with GitHub.
2. Choose **Create app**.
3. Select repository `zkhan2004/Workshop_Rush_DWR_Bench`.
4. Select branch `research-upgrade`.
5. Set the main file path to `app.py`.
6. Deploy.

Keep the repository's `requirements.txt` at the root. Add `OPENAI_API_KEY` only through Streamlit app secrets if you want optional LLM triage; the application can run with the deterministic fallback without that key. Do not commit API keys or other secrets to GitHub.

## Run in Google Colab

1. Open the [Colab notebook](https://colab.research.google.com/github/zkhan2004/Workshop_Rush_DWR_Bench/blob/research-upgrade/Workshop_Rush_Colab.ipynb).
2. Run the cells from top to bottom to clone the `research-upgrade` branch, install dependencies, generate DWR-Bench, run the solver sample and execute tests.
3. Use the Streamlit Community Cloud deployment instructions above to access the interactive web dashboard.

The notebook intentionally does not create a temporary public tunnel. Colab tunnel services can be rate-limited and can interfere with Streamlit's JavaScript component loading. The notebook is for reproducible data generation and experiments; Streamlit Community Cloud hosts the web application.

## Generate the full synthetic benchmark

```bash
python -m src.data_prep
```

This generates 2,000 synthetic workshop days by default and writes:

- `data/dwr_bench_days.csv` — one row per simulated workshop day.
- `data/dwr_bench_bookings.csv` — booking-level records.
- `data/dwr_bench_manifest.json` — generation seed, regime counts, booking count and data status.

To generate a different number of days or use another seed, call `generate_benchmark(output_dir, n_days, seed)` from `src.data_prep`.

## Run a solver evaluation sample

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5
```

The script generates the requested dataset, then evaluates up to 30 generated days. Evaluation samples are selected in a reproducible round-robin across operating regimes. The five-second limit is applied separately to each CP-SAT solver call. The implementation forwards `--time-limit` through the orchestration layer to `CpSolver.parameters.max_time_in_seconds`.

The script writes:

- `data/benchmark_results_sample.csv` — per-day metrics, final solver status, every CP-SAT attempt status, number of CP-SAT calls (including verifier-driven replans), final and total solver wall time, verification result and any error.
- `data/benchmark_summary_sample.json` — generated-day count, requested and attempted evaluation counts, completed evaluation days, total CP-SAT calls, total solver wall time, error count, per-call time limit, final evaluation-status distribution and per-attempt CP-SAT status distribution.

Do not state that 2,000 days were solver-evaluated when only 30 were selected. Report separately: generated dataset size, number of solver calls that returned a status, solver status counts, time limit per call, seed and the metrics calculated for the evaluated sample. `OPTIMAL` and `FEASIBLE` are successful solution statuses; `INFEASIBLE`, `UNKNOWN` and errors must be reported separately.

## Statistical benchmark analysis

After generating DWR-Bench, run:

```bash
python scripts/analyze_benchmark.py
```

This writes `data/dwr_bench_analysis.json` with regime-level utilization means and bootstrap 95% confidence intervals, target-band checks, booking-duration coverage and data-integrity checks. These intervals quantify variation within the synthetic benchmark; they do not establish real-world population validity. See `docs/RESEARCH_VALIDATION.md` for interpretation guidance.

## Greedy baseline comparison

`src/baseline_agent.py` provides a deterministic priority-first, earliest-feasible comparator. The live dashboard compares its schedule with CP-SAT using the same current bookings and selected unavailable bays/technicians. It is a heuristic baseline, not an optimal solver. The benchmark paper should additionally compare both methods on the same stratified multi-day evaluation sample.

## Optional LLM triage

Install the optional client:

```bash
pip install -r requirements-llm.txt
```

Set `OPENAI_API_KEY` in the environment before launching the app, or configure it in Streamlit Community Cloud secrets. The LLM triage toggle is off by default. If no key is available or the API call fails, the triage agent uses its deterministic fallback. The LLM does not assign bays, technicians or timestamps; CP-SAT remains responsible for scheduling.

## Paired rule-based versus LLM triage experiment

The paired experiment evaluates rule-based triage and optional LLM triage on the same generated workshop days, with the same disruption inputs and CP-SAT time limit. It also records a greedy schedule using the priority-enriched bookings for each triage mode.

Start with a small sample:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 3 --seed 20261214 --time-limit 5 --triage-modes both
```

The `both` mode requires `OPENAI_API_KEY` and can incur API charges. Each booking may trigger a structured LLM call, and verifier-driven replanning can trigger another triage pass. Increase the sample only after checking the API usage and the first output.

For a no-API baseline:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes rules
```

Outputs:

- `data/agent_comparison_results.csv` — one row per day and requested triage mode, including solver statuses, verification, greedy metrics, structured LLM decisions and rule-fallback counts.
- `data/agent_comparison_summary.json` — per-mode aggregate metrics and, when both modes are run, paired LLM-minus-rules differences with bootstrap 95% intervals.

A requested LLM run is not automatically a successful LLM experiment: inspect `triage_structured_llm_count`, `triage_rule_fallback_count` and `triage_fallback_rate`. If all calls fall back to rules, report that the LLM condition was not successfully evaluated. The LLM is advisory and cannot assign resources or timestamps.

## Multi-seed generator sensitivity analysis

To check whether the synthetic workload profile is overly dependent on one random seed, run:

```bash
python scripts/run_sensitivity.py --seeds 20261214,20261215,20261216 --days-per-seed 2000
```

This generates three independent 2,000-day datasets under `data/sensitivity/seed_<seed>/` and reports per-regime utilization, booking volume, target-band coverage and bootstrap intervals. It evaluates the generator only; it does not run CP-SAT or establish real-world validity. Use the same protocol with additional pre-specified seeds for a stronger sensitivity study.

## Automated tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions checks Python syntax, runs the test suite, validates the committed DWR-Bench profile, and smoke-tests both the CP-SAT benchmark runner and the no-API paired triage experiment on pushes and pull requests targeting `main` or `research-upgrade`.

## Docker

```bash
docker compose up --build
```

Then open `http://localhost:8501`.

## Architecture

```text
Bookings + advisor notes + disruption state
                    |
                    v
       Agent 2: Portfolio-aware triage / negotiation
                    |
                    v
       Agent 1: OR-Tools CP-SAT scheduler
                    |
                    v
       Independent hard-constraint verifier
             /                 \\
          PASS                 FAIL
           |                    |
     Manager review       Findings returned to Agent 2
     + export             + bounded CP-SAT replan
```

## Professor handover and research experiments

- [Professor-facing research upgrade handover](docs/PROFESSOR_HANDOVER.md) — maps the review comments to the implementation, provides reproducible commands and states remaining empirical work.
- [Reproducible experiment protocol](docs/EXPERIMENT_PROTOCOL.md) — defines benchmark, baseline, sensitivity and optional LLM-ablation procedures.
- [Experimental results record](docs/EXPERIMENTAL_RESULTS_RECORD.md) — use this to record actual measured results; do not replace placeholders with estimates.
- [Research experiment workflow](.github/workflows/research-experiments.yml) — runs the 30-day CP-SAT/greedy evaluation, three-seed generator sensitivity and rules-based triage comparison; results are saved as a GitHub Actions artifact. Run it manually after the PR is merged into the default branch.

## Research and reporting cautions

- DWR-Bench is a proposed synthetic benchmark, not a real-world industry dataset.
- The optional OpenAI integration provides triage recommendations; do not describe the application as a trained LLM or claim that it learns from historical workshop data.
- Report generated days and completed evaluation days separately. One evaluation day can involve more than one CP-SAT call when verifier feedback triggers replanning.
- Report total CP-SAT calls, total solver wall time, the per-call time limit, final evaluation-status distribution and per-attempt CP-SAT status distribution.
- Report the solver time limit per call, random seed, regime distribution, realized utilization, escalation rate, tardiness and independent verification results.
- Do not claim zero constraint violations unless that result is calculated from the independent verifier for the evaluated runs.
- A 2,000-day synthetic dataset is not, by itself, proof of statistical validity. Include distribution checks, uncertainty intervals and sensitivity analysis in the paper.

## Repository layout

```text
Workshop_Rush_DWR_Bench/
├── .github/workflows/tests.yml
├── .streamlit/config.toml
├── app.py
├── Workshop_Rush_Colab.ipynb
├── data/
│   ├── dwr_bench_days.csv
│   ├── dwr_bench_bookings.csv
│   └── dwr_bench_manifest.json
├── scripts/run_benchmark.py
├── scripts/run_agent_comparison.py
├── scripts/run_sensitivity.py
├── scripts/analyze_benchmark.py
├── docs/RESEARCH_VALIDATION.md
├── src/
│   ├── data_prep.py
│   ├── triage_agent.py
│   ├── optimizer_agent.py
│   ├── verification.py
│   ├── agents.py
│   └── evaluation.py
├── tests/
│   ├── test_benchmark.py
│   ├── test_data_prep.py
│   ├── test_evaluation.py
│   ├── test_replanning.py
│   ├── test_negotiation.py
│   ├── test_agent_comparison.py
│   ├── test_sensitivity.py
│   └── test_verification.py
├── requirements.txt
├── requirements-llm.txt
├── requirements-dev.txt
├── Dockerfile
└── docker-compose.yml
```

## Citation

If you use DWR-Bench in a paper, cite the repository version and record the release tag, generation seed and dataset manifest. Suggested dataset name: **Dynamic Workshop Rescheduling Benchmark (DWR-Bench), v1.0.0**. The repository includes `CITATION.cff`.

## License

MIT License. See `LICENSE`.
