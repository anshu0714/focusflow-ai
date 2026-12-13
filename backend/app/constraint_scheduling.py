"""Experimental CP-SAT planner using the production scheduler's hard rules."""

from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.models import Task, TaskPriority
from app.schemas import ProposedScheduleSlot
from app.scheduling import (
    MINIMUM_BREAK_MINUTES, PRIORITY_RANK, PlanningSettings, ScheduleProposal, _unscheduled,
    aware_utc, generate_schedule, is_overdue, task_sort_key, working_boundaries, working_window_minutes,
)


@dataclass(frozen=True)
class ConstraintResult:
    proposal: ScheduleProposal
    status: str
    fallback: str | None = None


def optimize_schedule(
    tasks: list[Task], settings: PlanningSettings, start_date: date, end_date: date,
    *, time_limit_seconds: float = 1.0,
) -> ConstraintResult:
    greedy = generate_schedule(tasks, settings, start_date, end_date)
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return ConstraintResult(greedy, "UNAVAILABLE", "missing_dependency")

    zone = ZoneInfo(settings.timezone)
    days = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
    windows = [
        bounds for day in days if day.weekday() in settings.available_weekdays
        and (bounds := working_boundaries(day, settings, zone)) is not None
    ]
    max_work_minutes = min(settings.daily_capacity_minutes, working_window_minutes(settings))
    active = {task.id: task for task in tasks if task.status != "COMPLETED"}
    ordered = sorted(active.values(), key=lambda task: task_sort_key(task, start_date, zone))
    deadlines = {
        task.id: aware_utc(task.due_at) for task in ordered
        if task.due_at is not None and not is_overdue(task, start_date, zone)
    }
    # One extra deadline must outweigh every possible change in priority score.
    deadline_weight = 4 * len(ordered) + 1
    weights = {
        task.id: (deadline_weight if task.id in deadlines else 0) + (4, 2, 1)[PRIORITY_RANK[task.priority]]
        for task in ordered
    }
    model = cp_model.CpModel()
    options = {task.id: [] for task in ordered}
    objective = []
    for day_index, (opens, closes) in enumerate(windows):
        intervals, work = [], []
        for task in ordered:
            minutes = task.estimated_minutes
            cutoff = min(closes, deadlines.get(task.id, closes))
            last_start = int((cutoff - opens).total_seconds() // 60) - minutes
            if minutes > max_work_minutes or last_start < 0:
                continue
            present = model.new_bool_var(f"pick_{task.id}_{day_index}")
            offset = model.new_int_var(0, last_start, f"start_{task.id}_{day_index}")
            # Pad intervals to enforce the break between tasks. Only the work
            # portion is bounded by the window, deadline and daily work budget.
            interval = model.new_optional_fixed_size_interval_var(
                offset, minutes + MINIMUM_BREAK_MINUTES, present, f"block_{task.id}_{day_index}",
            )
            intervals.append(interval)
            work.append(minutes * present)
            options[task.id].append((present, offset, opens))
            objective.append(weights[task.id] * present)
        model.add_no_overlap(intervals)
        model.add(sum(work) <= settings.daily_capacity_minutes)
    for choices in options.values():
        model.add_at_most_one(present for present, _, _ in choices)
    model.maximize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    status = solver.solve(model)
    name = solver.status_name(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return ConstraintResult(greedy, name, "no_solver_solution")
    if solver.objective_value < sum(weights[slot.task_id] for slot in greedy.slots):
        return ConstraintResult(greedy, name, "greedy_scores_higher")

    slots = []
    unscheduled = []
    greedy_reasons = {item.task_id: item for item in greedy.unscheduled}
    for task in ordered:
        for present, offset, opens in options[task.id]:
            if solver.boolean_value(present):
                start = opens + timedelta(minutes=solver.value(offset))
                slots.append(ProposedScheduleSlot(
                    task_id=task.id, title=task.title, start_at=start,
                    end_at=start + timedelta(minutes=task.estimated_minutes), position=0,
                    priority=TaskPriority(task.priority), due_at=aware_utc(task.due_at) if task.due_at else None,
                    overdue=is_overdue(task, start_date, zone),
                ))
                break
        else:
            if not options[task.id] and task.id in greedy_reasons:
                unscheduled.append(greedy_reasons[task.id])
            else:
                unscheduled.append(_unscheduled(
                    task, "NO_AVAILABLE_SLOT", "The optimized plan did not allocate a feasible slot to this task.",
                    is_overdue(task, start_date, zone),
                ))
    slots.sort(key=lambda slot: (slot.start_at, slot.task_id))
    return ConstraintResult(ScheduleProposal(
        [slot.model_copy(update={"position": index}) for index, slot in enumerate(slots)], unscheduled,
    ), name)
