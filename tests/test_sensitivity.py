from scripts.run_sensitivity import bootstrap_mean_ci, run_sensitivity


def test_sensitivity_bootstrap_handles_values():
    result = bootstrap_mean_ci([0.7, 0.72, 0.74], seed=11, repetitions=100)
    assert abs(result["mean"] - 0.72) < 1e-12
    assert result["ci95_low"] <= result["mean"] <= result["ci95_high"]


def test_sensitivity_runner_writes_seed_level_outputs(tmp_path):
    result = run_sensitivity([101, 202], 3, tmp_path)
    assert result["total_generated_days"] == 6
    assert (tmp_path / "sensitivity_results.csv").exists()
    assert (tmp_path / "sensitivity_summary.json").exists()
