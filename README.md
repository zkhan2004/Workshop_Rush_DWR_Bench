# Workshop Rush: Queue Rescue — Neuro-Symbolic DWR-Bench Edition

[Open the Colab notebook](https://colab.research.google.com/github/YOUR-USERNAME/Workshop_Rush_DWR_Bench/blob/main/Workshop_Rush_Colab.ipynb) · Replace `YOUR-USERNAME` after creating the GitHub repository.

A research-oriented upgrade of the original Workshop Rush hackathon application. The original dark Streamlit dashboard and its operational workflow are retained, while the scheduling core is upgraded to a verifiable two-agent architecture.

## What is included

- **Streamlit dashboard:** Workshop Rush branding, bay-outage and technician-absence controls, live replanning, Plotly timeline, KPI summary, moved/escalated bookings, manager review and Excel export.
- **Agent 1 — Symbolic Constraint & Optimization Agent:** Google OR-Tools CP-SAT assigns each job to a compatible bay and qualified technician while enforcing equipment compatibility, technician skills, shift windows, release times, workshop closing time and bay/technician non-overlap.
- **Agent 2 — Triage, Negotiation & Explanation Agent:** reads structured booking context and advisor notes, recommends urgency, compensation tier and rationale. It supports optional OpenAI structured-JSON triage when `OPENAI_API_KEY` is configured; an auditable deterministic fallback is included.
- **Closed-loop verification:** a separate verifier independently checks the solver output. A plan with any detected hard-constraint violation is marked `REVIEW_REQUIRED` and cannot be approved or exported.
- **DWR-Bench generator:** creates 2,000 synthetic workshop days across Normal, Peak/Rush and Cascading Outage regimes, with stochastic log-normal job durations.
- **Reproducibility and deployment:** seeded data generation, benchmark script, tests, requirements, Dockerfile and Docker Compose.

## Professor's requested scenario design

| Regime | Target bay utilization | Scenario characteristics |
|---|---:|---|
| Normal | 65–75% | Standard workshop load |
| Peak/Rush | 85–95% | High booking load |
| Cascading Outage | 85–95% | One bay failure, one technician absence and parts delays in the same workshop day |

Utilization is defined as total booked job-duration minutes divided by available bay-minutes for the day. Each generated day records both target and realized utilization. Job durations are sampled from a log-normal distribution and clipped to a practical 25–240 minute range; they are not rounded to fixed 15-minute multiples.

The generator produces balanced regime counts (as equal as possible) and records its seed and assumptions in `data/dwr_bench_manifest.json`. The dataset is fully synthetic and contains no real customer or workshop records.

## Quick start — local machine

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open `http://localhost:8501`.

## Google Colab

1. Push this complete folder to a public or private GitHub repository.
2. Open `Workshop_Rush_Colab.ipynb` in Google Colab.
3. Set `GITHUB_REPO` in the first configuration cell to your repository URL, then run the notebook from top to bottom.
4. The notebook installs dependencies, regenerates DWR-Bench, runs the tests, starts Streamlit and optionally creates a temporary Cloudflare tunnel for a live demonstration. To enable the optional LLM triage, add `OPENAI_API_KEY` in Colab Secrets and allow notebook access; without it, the transparent rule-based triage fallback is used.

The tunnel URL is temporary and anyone with the link may access the demo while it is running. Use synthetic data only and stop the tunnel after presenting.

## Generate the full 2,000-day benchmark

```bash
python -m src.data_prep
```

This writes:
- `data/dwr_bench_days.csv` — one row per simulated workshop day.
- `data/dwr_bench_bookings.csv` — booking-level records for all simulated days.
- `data/dwr_bench_manifest.json` — generation settings, seed, counts and duration model.

## Run a solver evaluation sample

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214
```

The full benchmark is generated, while the solver is run on a configurable sample to keep local compute practical. Increase `--evaluate-days` for a larger evaluation. The sample metrics are written to `data/benchmark_results_sample.csv`.

## Optional LLM triage

Install the optional client:

```bash
pip install -r requirements-llm.txt
```

Set `OPENAI_API_KEY` in the environment before launching the app. The dashboard's LLM toggle is off by default. If no key is available or the API call fails, the triage agent falls back to transparent keyword-based rules. The LLM is never allowed to assign bays, technicians or timestamps.

## Docker

```bash
docker compose up --build
```

Then open `http://localhost:8501`.

## Architecture

```text
Service bookings + advisor notes + disruption state
                    |
                    v
       Agent 2: Triage / negotiation
       structured priority + rationale
                    |
                    v
       Agent 1: OR-Tools CP-SAT solver
       bay + technician + start/end times
                    |
                    v
       Independent hard-constraint verifier
             /                 \\
          PASS                 FAIL
           |                    |
     Manager review       REVIEW_REQUIRED
     + Excel export       no approval/export
```

## Research and reporting cautions

- DWR-Bench is a proposed synthetic benchmark dataset, not a real-world industry dataset.
- The current OpenAI integration is an optional structured triage call; do not claim the application is a trained LLM or that it learns from historical workshop data.
- Report the exact number of days actually solved, solver status, time limit, seed, regime distribution, realized utilization distribution, escalation rate, tardiness and verification rate.
- Do not report a zero-violation result unless it is calculated from the independent verifier for the evaluated runs.
- A generated 2,000-day dataset is not, by itself, proof of statistical validity. Include distribution summaries, confidence intervals and sensitivity analysis in the paper.

## Repository layout

```text
Workshop_Rush_DWR_Bench/
├── app.py
├── Workshop_Rush_Colab.ipynb
├── src/
│   ├── data_prep.py
│   ├── triage_agent.py
│   ├── optimizer_agent.py
│   ├── verification.py
│   ├── agents.py
│   └── evaluation.py
├── scripts/run_benchmark.py
├── tests/
├── data/
├── requirements.txt
├── requirements-llm.txt
├── Dockerfile
└── docker-compose.yml
```

## Citation

If you use the benchmark in a paper, cite the repository version and include the release commit/tag, generation seed and dataset manifest. Suggested dataset name: **Dynamic Workshop Rescheduling Benchmark (DWR-Bench), v1.0.0**.

## License

MIT License. See `LICENSE`.
