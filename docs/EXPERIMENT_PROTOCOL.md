# Reproducible triage ablation protocol

## Research question

Does optional LLM-based triage change downstream scheduling outcomes compared with the deterministic rule-based triage agent, when both methods receive the same synthetic workshop scenarios and the same CP-SAT scheduler?

This is an ablation experiment, not evidence that an LLM is inherently better. The LLM proposes priorities and customer-recovery recommendations only. CP-SAT remains the sole scheduling authority, and the independent verifier remains the publication gate.

## Experimental controls

Keep these settings identical between runs:

- Dataset size: 2,000 generated synthetic workshop days.
- Random seed: 20261214.
- Evaluation sample: the same round-robin stratified days across Normal, Peak/Rush and Cascading Outage.
- CP-SAT time limit: 5 seconds per solver call.
- Baseline: the same greedy scheduler and disruption inputs.
- Software version, Python environment and machine.
- No manual edits to generated CSV files between runs.

The two runs generate the same dataset and select the same days. Run them in separate output directories so results cannot overwrite each other.

## Step 1 — Install dependencies

For the deterministic run:

```bash
pip install -r requirements-dev.txt
```

For the LLM run, also install the optional client:

```bash
pip install -r requirements-llm.txt
```

Set `OPENAI_API_KEY` in the environment or the deployment secret store. Never place the key in source code, a notebook output, or a committed file. Record the model identifier used (the default is `gpt-4o-mini`) and the experiment date in the paper.

## Step 2 — Run a low-cost integration check

First evaluate three days, one from each regime:

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 3 --seed 20261214 --time-limit 5 --triage-mode rules --output data/ablation_rules_smoke
python scripts/run_benchmark.py --days 2000 --evaluate-days 3 --seed 20261214 --time-limit 5 --triage-mode llm --output data/ablation_llm_smoke
```

The LLM mode stops with a clear error if the API key or optional OpenAI package is missing. It does not silently turn a requested LLM experiment into a rules-only run.

Inspect `benchmark_summary_sample.json` and `benchmark_results_sample.csv` in each output directory. Confirm that the LLM run reports `openai_structured` triage decisions. Any failed model calls are counted under `llm_fallback_count` and `transparent_rules`; report them rather than describing the run as fully LLM-powered.

## Step 3 — Run the paired evaluation

After the smoke check succeeds, increase the sample size. The following example evaluates 30 days (10 per regime):

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-mode rules --output data/ablation_rules_30
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-mode llm --output data/ablation_llm_30
```

A full 2,000-day solver evaluation is optional and may require substantial compute time and LLM API usage. Do not describe generated days as solver-evaluated days.

## Step 4 — Report outcomes

For each mode, report:

- Generated days, requested evaluation days, completed evaluation days and errors.
- Number of CP-SAT calls, total solver wall time and time limit per call.
- Final solver statuses and all attempt statuses.
- Independent verifier pass rate and violation counts.
- Scheduled, escalated and review-required jobs.
- Mean tardiness and on-time rate.
- Greedy baseline results under the same conditions.
- Triage source counts and LLM fallback count.
- Results separately for Normal, Peak/Rush and Cascading Outage.

Compare the two modes using paired day-level differences, not only overall averages. Include confidence intervals for the paired differences if the sample supports them. With a small sample, describe the results as exploratory.

## Results table template

Populate this table only from the generated JSON/CSV files. Do not enter expected or illustrative numbers as observed results.

| Measure | Rules triage | LLM triage | Paired difference |
|---|---:|---:|---:|
| Completed evaluation days | — | — | — |
| Scheduled jobs (mean/day) | — | — | — |
| Escalated jobs (mean/day) | — | — | — |
| Mean tardiness (minutes) | — | — | — |
| On-time rate | — | — | — |
| Verifier pass rate | — | — | — |
| CP-SAT wall time (seconds/day) | — | — | — |
| LLM structured decisions | N/A | — | N/A |
| LLM fallback decisions | N/A | — | N/A |

## Interpretation and limitations

- The LLM output is a proposal layer; it does not directly change bay, technician or start-time assignments.
- A high fallback count means the LLM condition was not consistently delivered. Disclose this and avoid treating fallback decisions as LLM decisions.
- The same synthetic benchmark is used for both modes. Results do not establish performance in a real workshop.
- A difference in scheduling metrics may arise because triage priorities alter the CP-SAT objective; it does not prove that customer communication quality improved.
- Assess triage quality separately with a labelled expert-reviewed test set before making claims about urgency classification or customer satisfaction.
- Record API model/version, date, parameters, software commit and any rate-limit or service errors for reproducibility.
