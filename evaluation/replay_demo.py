"""Small fictional workloads used to exercise the replay pipeline."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from duration_snapshot import Observation, Snapshot


def demo_inputs():
    from replay_scheduler import Workload, Workloads

    origin = datetime(2026, 12, 7, 9, tzinfo=UTC)
    planned_at = origin - timedelta(hours=1)
    training_rows = []
    for index in range(15):
        start = origin - timedelta(days=20 - index)
        actual = 3600 if index < 5 else 4200
        training_rows.append(Observation(
            participant="demo", task=UUID(int=index + 1), started_at=start, estimate_seconds=3600,
            completed_at=start + timedelta(seconds=actual), actual_seconds=actual,
        ))
    training = Snapshot(captured_at=planned_at - timedelta(hours=1), rows=training_rows)
    test_rows, cases = [], []
    for case_index, (label, capacity, entries) in enumerate((
        ("packing", 120, [(85, 105, 105), (40, 50, 150), (40, 45, 150)]),
        ("overrun", 120, [(60, 130, 120), (30, 20, 150)]),
    )):
        day = origin + timedelta(days=case_index)
        tasks = []
        for index, (estimate, actual, deadline) in enumerate(entries):
            task = UUID(int=100 + 10 * case_index + index)
            start = day + timedelta(hours=8, days=index)
            test_rows.append(Observation(
                participant="demo", task=task, started_at=start, estimate_seconds=estimate * 60,
                completed_at=start + timedelta(minutes=actual), actual_seconds=actual * 60,
            ))
            tasks.append({"task": task, "estimated_minutes": estimate, "due_at": day + timedelta(minutes=deadline)})
        cases.append(Workload(
            id=label, participant="demo", planned_at=planned_at, start_date=day.date(), end_date=day.date(),
            available_weekdays=[0, 1, 2, 3, 4], daily_start_time="09:00", daily_end_time="11:30",
            daily_capacity_minutes=capacity, timezone="UTC", tasks=tasks,
        ))
    testing = Snapshot(captured_at=origin + timedelta(days=7), rows=test_rows)
    return training, testing, Workloads(workloads=cases)
