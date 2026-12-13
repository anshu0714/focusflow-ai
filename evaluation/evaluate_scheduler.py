"""Compare greedy ordering policies or run the paired CP-SAT benchmark."""
import argparse
import json
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from app import scheduling as engine
from app.models import Task
from app.schemas import ConfirmedSlotRequest
from common import ROOT, write_report


PACKING_CASE = {
    "id": "deadline-packing", "days": 1, "capacity": 120,
    "tasks": [
        ["long", 85, "HIGH", "2026-12-07T10:45:00Z"],
        ["short-a", 40, "MEDIUM", "2026-12-07T11:30:00Z"],
        ["short-b", 40, "MEDIUM", "2026-12-07T11:30:00Z"],
    ],
}


def fifo(task, *_):
    return task.created_at, task.id


def edf(task, *_):
    return (task.due_at or datetime.max.replace(tzinfo=UTC), *fifo(task))


def evaluate(case, *, compare_cp_sat=False, duration_mode="original", time_limit=1.0):
    start = date.fromisoformat(case.get("start", "2026-12-07"))
    end = start + timedelta(days=case.get("days", 5) - 1)
    opens, closes = map(time.fromisoformat, case.get("hours", ["09:00", "17:00"]))
    settings = engine.PlanningSettings(
        tuple(case.get("weekdays", range(5))), opens, closes,
        case.get("capacity", 240), case.get("zone", "UTC"),
    )
    tasks = []
    for i, row in enumerate(case["tasks"]):
        title, minutes, priority, due, status = row + ["MEDIUM", None, "TODO"][len(row) - 2:]
        if duration_mode != "original":
            from evaluate_duration import point_estimate
            # Synthetic history probes how both solvers respond to the same inputs.
            minutes = point_estimate(minutes, [1.1, 1.15, 1.2, 1.25, 1.3])
            if duration_mode == "buffered":
                minutes += 15
        tasks.append(Task(id=str(uuid5(NAMESPACE_URL, f"focusflow/{case['id']}/{title}")),
                          title=title, estimated_minutes=minutes, priority=priority,
                          due_at=datetime.fromisoformat(due) if due else None, status=status,
                          created_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=i)))
    zone = ZoneInfo(settings.timezone)
    active = {task.id: task for task in tasks if task.status != "COMPLETED"}
    deadlines = {key for key, task in active.items() if task.due_at and not engine.is_overdue(task, start, zone)}
    capacity = sum(
        settings.daily_capacity_minutes for i in range((end - start).days + 1)
        if (day := start + timedelta(days=i)).weekday() in settings.available_weekdays
        and engine.working_boundaries(day, settings, zone)
    )
    methods = (("focusflow", engine.task_sort_key), ("fifo", fifo), ("edf", edf))
    if compare_cp_sat:
        methods = (methods[0], ("cp_sat", None))
    for method, order in methods:
        times = []
        solver_status = fallback = None
        if order is None:
            from app.constraint_scheduling import optimize_schedule

            def run():
                return optimize_schedule(tasks, settings, start, end, time_limit_seconds=time_limit)

            for _ in range(5):
                tick = perf_counter_ns()
                result = run()
                times.append((perf_counter_ns() - tick) / 1e6)
            proposal, solver_status, fallback = result.proposal, result.status, result.fallback
            repeatable = result == run()
        else:
            with patch.object(engine, "task_sort_key", order):
                for _ in range(5 if compare_cp_sat else 21):
                    tick = perf_counter_ns()
                    proposal = engine.generate_schedule(tasks, settings, start, end)
                    times.append((perf_counter_ns() - tick) / 1e6)
                repeatable = proposal == engine.generate_schedule(tasks, settings, start, end)
        slots = [ConfirmedSlotRequest.model_validate(slot.model_dump(include={
            "task_id", "start_at", "end_at", "position"
        })) for slot in proposal.slots]
        selected = {slot.task_id for slot in slots}
        reasons = {item.task_id: item.reason_code for item in proposal.unscheduled}
        minutes = sum((slot.end_at - slot.start_at).total_seconds() / 60 for slot in slots)
        violations = []
        if selected & reasons.keys() or selected | reasons.keys() != active.keys() or len(reasons) != len(proposal.unscheduled):
            violations.append("task_coverage")
        try:
            engine.validate_confirmed_slots(slots, {key: active[key] for key in selected if key in active},
                                            settings, start, end)
        except engine.ScheduleValidationError as exc:
            violations.append(exc.code)
        workload = sum(task.estimated_minutes for task in active.values())
        labels = {task.id: case.get("reasons", {})[task.title] for task in tasks
                  if not compare_cp_sat
                  and task.title in case.get("reasons", {})}
        on_time = sum(slot.task_id in deadlines and slot.end_at <= active[slot.task_id].due_at for slot in slots)
        comparison = dict(duration_mode=duration_mode, solver_status=solver_status, fallback=fallback) if compare_cp_sat else {}
        yield dict(scenario=case["id"], method=method, **comparison, scheduled=len(slots), unscheduled=len(reasons),
                   minutes_scheduled=minutes, workload_minutes=workload, available_capacity_minutes=capacity,
                   workload_fraction=minutes / workload if workload else None,
                   unscheduled_fraction=len(reasons) / len(active) if active else None,
                   utilization=minutes / capacity if capacity else None,
                   on_time=on_time, eligible_deadlines=len(deadlines),
                   deadline_satisfaction=on_time / len(deadlines) if deadlines else None,
                   validator_failed=bool(violations), violations=violations, repeatable=repeatable,
                   expected_reasons=len(labels), correct_reasons=sum(reasons.get(k) == v for k, v in labels.items()),
                   unscheduled_reasons={active[k].title: v for k, v in reasons.items()},
                   median_runtime_ms=median(times))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cp-sat", action="store_true", help="Run the paired Week 4 comparison.")
    args = parser.parse_args()
    cases = json.loads((ROOT / "scheduler_scenarios.json").read_text(encoding="utf-8"))
    if args.cp_sat:
        from importlib.metadata import version

        cases.append(PACKING_CASE)
        rows = [row for mode in ("original", "predicted", "buffered") for case in cases
                for row in evaluate(case, compare_cp_sat=True, duration_mode=mode)]
        summary = {
            "ortools": version("ortools") if any(row["solver_status"] not in (None, "UNAVAILABLE") for row in rows) else None,
            "modes": {
                mode: {
                    method: {
                        "scheduled": sum(row["scheduled"] for row in pair),
                        "on_time": sum(row["on_time"] for row in pair),
                        "eligible_deadlines": sum(row["eligible_deadlines"] for row in pair),
                        "fallbacks": sum(row["fallback"] is not None for row in pair),
                        "median_case_runtime_ms": median(row["median_runtime_ms"] for row in pair),
                    }
                    for method in ("focusflow", "cp_sat")
                    if (pair := [row for row in rows if row["duration_mode"] == mode and row["method"] == method])
                }
                for mode in ("original", "predicted", "buffered")
            },
        }
        write_report("scheduler_cp_sat", rows, summary)
        if any(row["validator_failed"] or row["solver_status"] in ("UNAVAILABLE", "MODEL_INVALID", "INFEASIBLE")
               for row in rows):
            raise SystemExit("CP-SAT comparison could not be fully verified")
        raise SystemExit(0)
    rows = [row for case in cases for row in evaluate(case)]
    write_report("scheduler", rows)
    if any(row["validator_failed"] or not row["repeatable"] or
           row["correct_reasons"] != row["expected_reasons"] for row in rows):
        raise SystemExit("Scheduler verification failed")
