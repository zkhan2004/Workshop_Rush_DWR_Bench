import json

import pandas as pd

from scripts import run_benchmark


def test_evaluation_forwards_time_limit_and_records_solver_status(monkeypatch, tmp_path):
    days = pd.DataFrame([{
        "day_id": "DWR-0001",
        "regime": "Normal",
        "seed": 123,
        "bay_down": "",
        "absent_technician": "",
    }])
    bookings = pd.DataFrame([{"job_id": "J1"}])
    bays = pd.DataFrame([{"bay_id": "B1"}])
    technicians = pd.DataFrame([{"tech_id": "T1"}])
    plan = pd.DataFrame([{
        "job_id": "J1",
        "status": "SCHEDULED",
        "end_min": 40,
    }])
    enriched = pd.DataFrame([{"job_id": "J1", "due_min": 50}])
    calls = {}

    monkeypatch.setattr(
        run_benchmark,
        "generate_workshop_day",
        lambda *args, **kwargs: (bookings, bays, technicians, {}),
    )

    def fake_pipeline(*args, **kwargs):
        calls.update(kwargs)
        return {
            "plan": plan,
            "enriched_bookings": enriched,
            "solver": {
                "status": "OPTIMAL",
                "wall_time_sec": 0.1,
                "total_solver_wall_time_sec": 0.1,
                "replan_attempts": 1,
                "replan_history": [{"solver_status": "OPTIMAL", "solver_wall_time_sec": 0.1}],
                "publishable": True,
            },
            "verification": {"valid": True, "violation_count": 0},
        }

    monkeypatch.setattr(run_benchmark, "run_neuro_symbolic_pipeline", fake_pipeline)

    summary = run_benchmark.evaluate_sample(
        days=days,
        evaluate_days=1,
        time_limit=5,
        output_dir=tmp_path,
    )

    assert calls["time_limit"] == 5.0
    assert summary["completed_evaluation_days"] == 1
    assert summary["total_solver_calls"] == 1
    assert summary["final_solver_status_counts"] == {"OPTIMAL": 1}
    assert summary["solver_attempt_status_counts"] == {"OPTIMAL": 1}
    assert (tmp_path / "benchmark_results_sample.csv").exists()

    saved_summary = json.loads(
        (tmp_path / "benchmark_summary_sample.json").read_text(encoding="utf-8")
    )
    assert saved_summary["time_limit_seconds_per_solver_call"] == 5.0
