import pandas as pd

from scripts.run_agent_comparison import bootstrap_paired_difference, select_stratified_days


def test_paired_bootstrap_reports_mean_and_interval():
    result = bootstrap_paired_difference([2, 4, 6, 8], seed=7, repetitions=200)
    assert result["n"] == 4
    assert result["mean_difference"] == 5.0
    assert result["ci95_low"] <= result["mean_difference"] <= result["ci95_high"]


def test_stratified_selection_covers_regimes():
    days = pd.DataFrame({
        "day_id": ["n1", "n2", "p1", "p2", "o1", "o2"],
        "regime": ["Normal", "Normal", "Peak/Rush", "Peak/Rush", "Cascading Outage", "Cascading Outage"],
    })
    selected = select_stratified_days(days, 3)
    assert set(selected["regime"]) == {"Normal", "Peak/Rush", "Cascading Outage"}
