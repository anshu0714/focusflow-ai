"""Compare paired schedules by replaying held-out task effort."""

import argparse
import json
from datetime import date, datetime, timedelta
from importlib import import_module
from importlib.metadata import version
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, model_validator

from app.constraint_scheduling import optimize_schedule
from app.models import Task, TaskPriority
from app.schemas import ConfirmedSlotRequest, PlanningPreferencesRequest, StrictRequest
from app.scheduling import (
    MINIMUM_BREAK_MINUTES, PlanningSettings, ScheduleProposal, aware_utc, generate_schedule,
    is_overdue, validate_confirmed_slots, working_boundaries,
)
from common import write_report
from duration_snapshot import Snapshot
from evaluate_duration import evaluate, forecast, held_out_rows


class WorkItem(StrictRequest):
    task: UUID
    estimated_minutes: int = Field(strict=True, ge=1, le=1440)
    due_at: AwareDatetime | None = None
    priority: TaskPriority = TaskPriority.MEDIUM


class Workload(PlanningPreferencesRequest):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    participant: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    planned_at: AwareDatetime
    start_date: date
    end_date: date
    tasks: list[WorkItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_range_and_tasks(self):
        if not 0 <= (self.end_date - self.start_date).days < 31:
            raise ValueError("Invalid workload date range.")
        if len({item.task for item in self.tasks}) != len(self.tasks):
            raise ValueError("Duplicate workload task.")
        return self


class Workloads(StrictRequest):
    workloads: list[Workload] = Field(min_length=1, max_length=100)


def replay(proposal: ScheduleProposal, tasks: dict[str, Task], actual: dict[str, int],
           settings: PlanningSettings, start_date: date) -> dict:
    zone = ZoneInfo(settings.timezone)
    eligible = {key for key, task in tasks.items() if task.due_at and not is_overdue(task, start_date, zone)}
    on_time = completed = deferred = within_plan = capacity_overrun = window_overrun = 0
    used_seconds: dict[date, int] = {}
    last_finish: datetime | None = None
    for slot in sorted(proposal.slots, key=lambda slot: slot.start_at):
        day = slot.start_at.astimezone(zone).date()
        _, closes = working_boundaries(day, settings, zone)
        start = slot.start_at
        if last_finish is not None:
            start = max(start, last_finish + timedelta(minutes=MINIMUM_BREAK_MINUTES))
        used = used_seconds.get(day, 0)
        capacity = settings.daily_capacity_minutes * 60
        if start >= closes or used >= capacity:
            deferred += 1
            continue
        # Once started, the task runs to completion. Its actual effort was
        # unknown at admission and may push later tasks outside the day.
        seconds = actual[slot.task_id]
        last_finish = start + timedelta(seconds=seconds)
        used_seconds[day] = used + seconds
        completed += 1
        within_plan += last_finish <= slot.end_at
        capacity_overrun += max(0, used + seconds - capacity)
        window_overrun += max(0, int((last_finish - closes).total_seconds()))
        if slot.task_id in eligible:
            on_time += last_finish <= aware_utc(tasks[slot.task_id].due_at)
    return {
        "eligible_deadlines": len(eligible), "replayed_on_time": on_time, "completed": completed,
        "unscheduled": len(tasks) - len(proposal.slots), "deferred": deferred, "finished_within_slot": within_plan,
        "capacity_overrun_seconds": capacity_overrun, "window_overrun_seconds": window_overrun,
    }


def compare(training: Snapshot, testing: Snapshot, workloads: Workloads) -> list[dict]:
    try:
        import_module("ortools.sat.python.cp_model")
    except ImportError as exc:
        raise RuntimeError("Install evaluation/requirements-cp-sat.txt before replay.") from exc
    holdout = {(row.participant, row.task): row for row in held_out_rows(training, testing)}
    results = []
    seen = set()
    case_ids = set()
    for case in workloads.workloads:
        if case.id in case_ids or case.planned_at < training.captured_at:
            raise ValueError("Duplicate workload or planning before the training cutoff.")
        case_ids.add(case.id)
        settings = PlanningSettings(tuple(case.available_weekdays), case.daily_start_time, case.daily_end_time,
                                    case.daily_capacity_minutes, case.timezone)
        history = [row for row in training.rows if row.participant == case.participant]
        planned = {}
        actual = {}
        for item in case.tasks:
            key = case.participant, item.task
            observation = holdout.get(key)
            if observation is None or case.planned_at >= observation.started_at or key in seen:
                raise ValueError("Each workload task needs one measured holdout outcome after planning.")
            if item.estimated_minutes * 60 != observation.estimate_seconds:
                raise ValueError("The pre-work estimate differs from the first timer estimate.")
            seen.add(key)
            point, buffer, _ = forecast(observation.estimate_seconds, history)
            planned[item.task] = (observation.estimate_seconds, point, buffer)
            actual[str(item.task)] = observation.actual_seconds

        for mode in ("original", "predicted", "fixed", "adaptive"):
            if mode == "adaptive" and any(buffer is None for _, _, buffer in planned.values()):
                continue
            tasks = []
            for item in case.tasks:
                original, point, buffer = planned[item.task]
                durations = {"original": original, "predicted": point,
                             "fixed": point + ceil(point / 5), "adaptive": point + (buffer or 0)}
                tasks.append(Task(id=str(item.task), title=str(item.task), status="TODO", priority=item.priority.value,
                                  created_at=case.planned_at, due_at=item.due_at,
                                  estimated_minutes=ceil(durations[mode] / 60)))
            tasks_by_id = {task.id: task for task in tasks}
            for method in ("greedy", "cp_sat"):
                start = perf_counter()
                if method == "greedy":
                    proposal = generate_schedule(tasks, settings, case.start_date, case.end_date)
                    status = fallback = None
                else:
                    solved = optimize_schedule(tasks, settings, case.start_date, case.end_date)
                    proposal, status, fallback = solved.proposal, solved.status, solved.fallback
                    if status in ("UNAVAILABLE", "MODEL_INVALID", "INFEASIBLE"):
                        raise RuntimeError(f"CP-SAT returned {status}.")
                runtime = (perf_counter() - start) * 1000
                slots = [ConfirmedSlotRequest(task_id=s.task_id, start_at=s.start_at, end_at=s.end_at,
                                              position=s.position) for s in proposal.slots]
                validate_confirmed_slots(slots, {slot.task_id: tasks_by_id[slot.task_id] for slot in slots},
                                         settings, case.start_date, case.end_date)
                metrics = replay(proposal, tasks_by_id, actual, settings, case.start_date)
                results.append(dict(workload=case.id, duration_mode=mode, method=method, solver_status=status,
                                    fallback=fallback, runtime_ms=runtime, **metrics))
    return results


def summarize(rows: list[dict]) -> dict:
    summary = {}
    for mode in dict.fromkeys(row["duration_mode"] for row in rows):
        summary[mode] = {}
        for method in ("greedy", "cp_sat"):
            pair = [row for row in rows if row["duration_mode"] == mode and row["method"] == method]
            totals = {key: sum(row[key] for row in pair) for key in (
                "replayed_on_time", "eligible_deadlines", "completed", "unscheduled", "deferred",
                "capacity_overrun_seconds", "window_overrun_seconds", "finished_within_slot",
            )}
            summary[mode][method] = dict(workloads=len(pair), **totals,
                                        median_runtime_ms=median(row["runtime_ms"] for row in pair))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Run the explicitly synthetic fixture.")
    parser.add_argument("inputs", type=Path, nargs="*", metavar="INPUT")
    args = parser.parse_args()
    if (args.demo and args.inputs) or (not args.demo and len(args.inputs) != 3):
        parser.error("Use --demo or supply training.json testing.json workloads.json.")
    try:
        if args.demo:
            from replay_demo import demo_inputs
            training, testing, workloads = demo_inputs()
        else:
            training = Snapshot.model_validate_json(args.inputs[0].read_bytes())
            testing = Snapshot.model_validate_json(args.inputs[1].read_bytes())
            workloads = Workloads.model_validate_json(args.inputs[2].read_bytes())
        rows = compare(training, testing, workloads)
    except (OSError, ValueError):
        parser.exit(2, "Invalid or unmatched replay inputs. See evaluation/README.md.\n")
    except RuntimeError as exc:
        parser.exit(2, f"{exc} See evaluation/README.md.\n")
    selected = {(case.participant, item.task) for case in workloads.workloads for item in case.tasks}
    scored = Snapshot(captured_at=testing.captured_at,
                      rows=[row for row in testing.rows if (row.participant, row.task) in selected])
    summary = {"provenance": "synthetic_demo" if args.demo else "user_supplied_pilot",
               "ortools": version("ortools"), "replay": summarize(rows),
               "duration_evaluation": evaluate(training, scored)}
    if args.demo:
        write_report("scheduler_replay_demo", rows, summary)
    else:
        print(json.dumps({"cases": rows, "summary": summary}, indent=2))


if __name__ == "__main__":
    main()
