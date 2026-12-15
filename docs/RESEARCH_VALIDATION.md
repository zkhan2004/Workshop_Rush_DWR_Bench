# DWR-Bench statistical analysis and baseline

## Greedy comparator

`src/baseline_agent.py` implements a deterministic priority-first, earliest-feasible greedy scheduler. It uses the same bookings, resource compatibility, shifts, release times, workshop horizon and disruption inputs as the CP-SAT agent. It is a transparent heuristic comparator, not an optimal solver.

The dashboard compares this baseline with the CP-SAT result under the same selected disruptions. The comparison should report scheduled jobs, escalations, tardiness, on-time rate, runtime and verifier findings. Do not compare a disrupted CP-SAT result against an undisrupted baseline.

## Statistical profile

Run:

```bash
python scripts/analyze_benchmark.py
```

The script writes `data/dwr_bench_analysis.json` with regime-level utilization summaries, percentile-bootstrap 95% confidence intervals, duration coverage and integrity checks.

The intervals describe variability in the generated benchmark. They do not establish population-level uncertainty or real-world validity. Synthetic benchmark claims must remain explicitly labelled synthetic until calibrated and validated against appropriate real operational data.

## Reproducible experiment

Use a fixed seed and stratified regime sample. Report generated days separately from days actually evaluated by CP-SAT, as well as all solver calls, statuses, per-call time limits, errors, verification rates and baseline-versus-CP-SAT metrics.
