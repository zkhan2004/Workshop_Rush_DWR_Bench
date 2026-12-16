# DWR-Bench research validation and experimental protocol

## 1. Dataset integrity and scope

DWR-Bench is a fully synthetic benchmark. It is not a real workshop dataset and does not establish external validity. The generator creates balanced Normal, Peak/Rush and Cascading Outage regimes, samples repair durations from a clipped log-normal distribution, and records the seed and scenario metadata.

Generate and profile the dataset:

```bash
python -m src.data_prep
python scripts/analyze_benchmark.py
```

The statistical profile reports regime-level realized utilization, bootstrap 95% intervals, duration coverage and integrity checks. The intervals describe variation within generated scenarios only. They are not confidence intervals for a real-world workshop population.

For the utilisation targets requested in the research brief, verify both the target metadata and the realized workload. A target parameter alone is not proof that every generated day falls inside the desired band. If a generator check fails, investigate the generated CSV and revise the simulator rather than hiding or filtering failed days.

## 2. Solver comparison

The deterministic greedy comparator is priority-first and earliest-feasible. CP-SAT and greedy must receive identical bookings, unavailable bays and absent technicians. Report scheduled jobs, escalations, tardiness, on-time rate, execution time and independent verifier outcomes.

Run a stratified sample:

```bash
python scripts/run_benchmark.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5
```

The time limit is applied per CP-SAT call, not per day. A verifier-driven replan can create additional solver calls. Report generated days, requested sample size, completed evaluation days, total solver calls, per-attempt status counts, final status counts, total wall time and the per-call time limit separately.

## 3. Paired triage comparison

The paired experiment compares rule-based triage and optional LLM triage on the same stratified synthetic workshop days:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 3 --seed 20261214 --time-limit 5 --triage-modes both
```

The LLM condition requires `OPENAI_API_KEY` and can incur API charges. Each booking may trigger a structured tool call; a verifier-driven re-triage can trigger further calls. Begin with a small sample and inspect the output before increasing it.

The runner records the requested triage mode, model name, number of structured LLM decisions, rule-fallback decisions, fallback rate, CP-SAT status, solver calls, independent verification and greedy metrics. A requested LLM condition with zero structured decisions is a failed LLM execution, not evidence about LLM performance. Report API failures and fallback rates transparently.

The summary includes paired LLM-minus-rules differences and bootstrap 95% intervals when both conditions were selected. These intervals are exploratory for small samples; use a sufficiently large, pre-specified evaluation sample for a paper. Because model calls may be nondeterministic and model versions can change, record the model identifier, date, prompt/schema version and API settings alongside the results.

For a no-API test:

```bash
python scripts/run_agent_comparison.py --days 2000 --evaluate-days 30 --seed 20261214 --time-limit 5 --triage-modes rules
```

## 4. Closed-loop verification

The orchestration layer passes structured verifier findings back to triage and excludes the rejected job/bay/technician assignment before asking CP-SAT to solve again. The LLM does not directly edit a timetable.

The automated test `tests/test_replanning.py` injects a verifier finding on the first mocked solve, checks that the rejected assignment is forbidden on the next solve, and confirms that the second valid schedule is publishable. This is a controlled software test, not a measured field-performance result.

For research reporting, distinguish:
- verifier unit-test success;
- observed verifier pass rate across benchmark runs;
- number of replan attempts and exclusions;
- unresolved cases where the bounded loop stops without a publishable schedule.

Do not claim that feedback improves outcomes unless a paired experiment demonstrates that improvement.

## 5. Reporting checklist

For every experiment, record:
- dataset version, generation seed, regime counts and booking count;
- number of generated days versus days actually evaluated;
- triage mode, model identifier and fallback rate;
- CP-SAT per-call time limit, call count, final and per-attempt statuses;
- scheduled, escalated and review-required bookings;
- tardiness and on-time rate;
- greedy-versus-CP-SAT results on identical scenarios;
- independent verification pass rate and violation counts;
- bootstrap method, resampling unit, interval and sample size;
- synthetic-data assumptions and limitations.

A 2,000-day synthetic dataset is a benchmark resource, not proof of statistical validity or real-world effectiveness. Domain calibration and evaluation with appropriately governed real operational data remain future work.


## 6. Multi-seed generator sensitivity

Run the generator under multiple independent seeds:

```bash
python scripts/run_sensitivity.py --seeds 20261214,20261215,20261216 --days-per-seed 2000
```

The script reports seed-level and pooled day-level utilization summaries, booking volume and target-band coverage by regime. It writes `sensitivity_results.csv` and `sensitivity_summary.json` beneath `data/sensitivity/`. This is sensitivity analysis of the synthetic generator only; it does not evaluate CP-SAT and does not establish external validity. Pre-specify seeds and report any generated days outside the target bands rather than silently discarding them.
