from src.data_prep import generate_workshop_day, REGIMES

def test_all_regimes_have_expected_utilization_bands():
    for idx, regime in enumerate(REGIMES):
        _, _, _, meta = generate_workshop_day(seed=100+idx, regime=regime)
        low, high = ((.65,.75) if regime == "Normal" else (.85,.95))
        assert low <= meta["realized_bay_utilization"] <= high

def test_durations_are_stochastic_not_fixed_quarters():
    jobs, _, _, _ = generate_workshop_day(seed=77, regime="Peak/Rush")
    assert jobs.duration_min.nunique() > 5
    assert not (jobs.duration_min % 15 == 0).all()

def test_cascading_outage_includes_three_disruption_types():
    jobs, _, _, meta = generate_workshop_day(seed=88, regime="Cascading Outage")
    assert meta["bay_down"]
    assert meta["absent_technician"]
    assert jobs.parts_delayed.any()
