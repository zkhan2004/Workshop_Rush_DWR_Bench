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
    assert meta["parts_delay_count"] == int(jobs.parts_delayed.sum())


def test_generated_day_is_reproducible_for_a_fixed_seed():
    first, _, _, first_meta = generate_workshop_day(seed=1234, regime="Cascading Outage")
    second, _, _, second_meta = generate_workshop_day(seed=1234, regime="Cascading Outage")
    assert first.equals(second)
    assert first_meta == second_meta


def test_cascading_outage_always_contains_all_three_disruptions_across_seeds():
    for seed in range(50):
        jobs, _, _, meta = generate_workshop_day(
            seed=seed, regime="Cascading Outage", day_id=f"OUTAGE-{seed:03d}"
        )
        assert meta["bay_down"]
        assert meta["absent_technician"]
        assert jobs["parts_delayed"].astype(bool).any()
        assert meta["parts_delay_count"] >= 1
        assert meta["parts_delay_count"] == int(jobs["parts_delayed"].astype(bool).sum())

