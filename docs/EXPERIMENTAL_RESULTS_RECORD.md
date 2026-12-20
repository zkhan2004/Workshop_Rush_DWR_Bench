# Experimental Results Record

Use this file as a run log. Replace every bracketed field with values copied from the generated CSV/JSON outputs. Do not leave placeholders in a submitted results section and do not invent missing values.

## Run metadata

- Run date: [YYYY-MM-DD]
- Git commit: [commit SHA]
- Python version: [version]
- Dependency lock/environment: [requirements file and versions]
- Dataset version: [manifest version]
- Generation seed: [seed]
- Generated days: [count]
- Evaluated days: [count]
- Regime counts in evaluated sample: [Normal / Peak-Rush / Cascading Outage]
- Command: [exact command]

## CP-SAT versus greedy baseline

| Metric | Greedy baseline | CP-SAT | Difference / notes |
|---|---:|---:|---|
| Jobs scheduled | [value] | [value] | [value] |
| Jobs escalated | [value] | [value] | [value] |
| Mean tardiness (minutes) | [value] | [value] | [value] |
| On-time rate | [value] | [value] | [value] |
| Independent verifier pass rate | [value] | [value] | [value] |
| Mean runtime per day (seconds) | [value] | [value] | [value] |

- CP-SAT final status counts: [OPTIMAL / FEASIBLE / INFEASIBLE / UNKNOWN / ERROR]
- Total CP-SAT calls: [count]
- Total solver wall time (seconds): [value]
- Per-call time limit (seconds): [value]
- Replanning attempts and unresolved cases: [values]

## Rule-based versus LLM triage (only if LLM calls were actually executed)

- Model identifier and date: [value]
- Structured LLM decisions: [count]
- Rule-fallback decisions: [count]
- Fallback rate: [value]
- API errors: [count and description]
- Paired sample size: [n]

| Outcome | Rules | LLM | Paired difference (LLM minus rules) | 95% bootstrap CI |
|---|---:|---:|---:|---:|
| Jobs scheduled | [value] | [value] | [value] | [low, high] |
| Jobs escalated | [value] | [value] | [value] | [low, high] |
| Mean tardiness (minutes) | [value] | [value] | [value] | [low, high] |
| On-time rate | [value] | [value] | [value] | [low, high] |

If structured LLM decisions are zero, state that the LLM condition was not successfully evaluated and do not compare it as an LLM result.

## Benchmark integrity and sensitivity

- All three regimes present: [yes/no]
- All Normal days within 65–75% target utilization: [count / total]
- All Peak/Rush days within 85–95% target utilization: [count / total]
- All Cascading Outage days within 85–95% target utilization: [count / total]
- All Cascading Outage days include bay failure, technician absence and parts delay: [count / total]
- Duration range and unique duration count: [values]
- Sensitivity seeds and days per seed: [values]
- Seed-level utilization estimates and intervals: [values]

## Interpretation

[Write only conclusions supported by the results above. Distinguish measured outcomes from design expectations. Include limitations arising from synthetic data, solver time limits, LLM fallback and sample size.]

## Output files retained

- [benchmark_results_sample.csv]
- [benchmark_summary_sample.json]
- [agent_comparison_results.csv, if applicable]
- [agent_comparison_summary.json, if applicable]
- [sensitivity_results.csv, if applicable]
- [sensitivity_summary.json, if applicable]
- [dwr_bench_analysis.json]
