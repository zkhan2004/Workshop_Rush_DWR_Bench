# Reproducible Research Experiment Protocol

## Purpose

This protocol defines a reproducible evaluation of the Workshop Rush neuro-symbolic scheduling pipeline on DWR-Bench. The dataset is fully synthetic. The experiments assess implementation behaviour under controlled generated scenarios; they do not establish performance in real workshops.

## Research questions

1. How does CP-SAT compare with the deterministic greedy baseline on the same generated workshop days?
2. Do results remain directionally stable across independent synthetic generation seeds?
3. Does triage mode change scheduling outcomes when the same CP-SAT scheduler and verifier are used? The initial no-cost comparison uses rules-based triage. An LLM ablation is optional and must be reported separately.

## Fixed evaluation settings

- Dataset: DWR-Bench, generated synthetically.
- Main seed: 20261214.
- Main dataset size: 2,000 generated days.
- Solver evaluation: 30 stratified days (10 per regime when all regimes are represented).
- CP-SAT limit: 5 seconds per solver call; verifier-driven replans can result in multiple calls per day.
- Baseline: deterministic greedy scheduler using the same generated bookings and disruptions.
- Sensitivity seeds: 20261214, 20261215 and 20261216; 2,000 generated days per seed.
- Software: record the Git commit and Python/dependency versions with every run.

## Experiments

### A. Benchmark integrity

```bash
python scripts/analyze_benchmark.py --output artifacts/dwr_bench_analysis.json
```

Record regime counts, utilization bands, duration distribution, missing values, and whether every cascading-outage day includes bay failure, technician absence and parts delay.

### B. CP-SAT versus greedy baseline

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --output artifacts/cp_sat_vs_greedy
```

Report generated days and evaluated days separately. Report completed days, errors, solver status counts, solver calls, total solver wall time, per-call time limit, verifier pass rate, scheduled jobs, escalations, tardiness and on-time rate. Report results by regime as well as overall. Do not describe 2,000 generated days as 2,000 solver-evaluated days.

### C. Multi-seed generator sensitivity

```bash
python scripts/run_sensitivity.py --seeds 20261214,20261215,20261216 --days-per-seed 2000 --output artifacts/sensitivity
```

This profiles the generated workload distribution and target utilization bands. Its confidence intervals quantify variation within the synthetic generator, not uncertainty about real-world workshops.

### D. Rules-based triage comparison

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes rules --output artifacts/triage_rules
```

This provides a no-API baseline and records triage/solver outcomes. It is not an LLM experiment.

### E. Optional LLM ablation

The optional LLM comparison is not part of the default automated run because it can incur API charges and depends on a configured secret and model availability. Only run it after confirming API budget and credentials:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes both --output artifacts/triage_llm_vs_rules
```

Record the model identifier, date, structured LLM decisions, rule-fallback decisions, fallback rate and API errors. If structured LLM decisions are zero, the LLM condition was not evaluated. Do not interpret fallback decisions as LLM outputs.

## Statistical reporting

Use per-day paired comparisons where both methods process the same day. Report means, dispersion and confidence intervals only where supported by the saved outputs. For small evaluation samples, label findings exploratory. Avoid causal or generalization claims beyond the synthetic benchmark.

## Research limitations

- DWR-Bench is synthetic and requires future validation against appropriately governed real workshop data.
- The CP-SAT time limit applies per solver call, not necessarily to the whole day; replanning may make multiple calls.
- A verifier pass establishes only that the checked hard constraints hold for that evaluated schedule.
- Scheduling outcomes do not measure customer satisfaction or the quality of negotiation language.
- LLM ablation results are conditional on the chosen model, prompt, API version and fallback rate.
- The current 30-day evaluation is a reproducible initial experiment, not a complete statistical validation of all 2,000 generated days.

## Required outputs

Retain the generated dataset manifest, benchmark integrity JSON, per-day CSVs, summary JSONs, sensitivity CSV/JSON, experiment command, commit SHA, Python version and dependency versions. Populate `docs/EXPERIMENTAL_RESULTS_RECORD.md` from these outputs only. Do not replace placeholders with expected values.
