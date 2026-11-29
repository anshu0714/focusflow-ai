"""Pure deterministic scheduling and confirmation validation."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models import Task, TaskPriority
from app.schemas import ConfirmedSlotRequest, ProposedScheduleSlot, UnscheduledTaskResponse


MINIMUM_BREAK_MINUTES = 15
DEFAULT_HORIZON_DAYS = 7
MAX_HORIZON_DAYS = 31
PRIORITY_RANK = {TaskPriority.HIGH.value: 0, TaskPriority.MEDIUM.value: 1, TaskPriority.LOW.value: 2}


@dataclass(frozen=True)
class PlanningSettings:
    available_weekdays: tuple[int, ...]
    daily_start_time: time
    daily_end_time: time
    daily_capacity_minutes: int
    timezone: str


@dataclass(frozen=True)
class ScheduleProposal:
    slots: list[ProposedScheduleSlot]
    unscheduled: list[UnscheduledTaskResponse]


class ScheduleValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def aware_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def working_window_minutes(settings: PlanningSettings) -> int:
    start = settings.daily_start_time.hour * 60 + settings.daily_start_time.minute
    end = settings.daily_end_time.hour * 60 + settings.daily_end_time.minute
    return end - start


def resolve_wall_time(day: date, value: time, zone: ZoneInfo) -> datetime | None:
    """Resolve a local wall time, rejecting nonexistent DST-gap values.

    Ambiguous fall-back values use fold=0 consistently so identical input remains deterministic.
    """

    naive = datetime.combine(day, value)
    candidate = naive.replace(tzinfo=zone, fold=0)
    round_trip = candidate.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
    if round_trip != naive:
        return None
    return candidate


def working_boundaries(day: date, settings: PlanningSettings, zone: ZoneInfo) -> tuple[datetime, datetime] | None:
    start = resolve_wall_time(day, settings.daily_start_time, zone)
    end = resolve_wall_time(day, settings.daily_end_time, zone)
    if start is None or end is None:
        return None
    start_utc = start.astimezone(UTC)
    end_utc = end.astimezone(UTC)
    if end_utc <= start_utc:
        return None
    return start_utc, end_utc


def is_overdue(task: Task, start_date: date, zone: ZoneInfo) -> bool:
    if task.due_at is None:
        return False
    local_due = aware_utc(task.due_at).astimezone(zone)
    return local_due.date() < start_date


def task_sort_key(task: Task, start_date: date, zone: ZoneInfo) -> tuple:
    due = aware_utc(task.due_at) if task.due_at is not None else datetime.max.replace(tzinfo=UTC)
    has_deadline = 0 if task.due_at is not None else 1
    overdue_rank = 0 if is_overdue(task, start_date, zone) else 1
    created = aware_utc(task.created_at)
    return (has_deadline, overdue_rank, due, PRIORITY_RANK[task.priority], created, task.id)


def generate_schedule(
    tasks: list[Task],
    settings: PlanningSettings,
    start_date: date,
    end_date: date,
) -> ScheduleProposal:
    zone = ZoneInfo(settings.timezone)
    day_boundaries = {}
    for offset in range((end_date - start_date).days + 1):
        day = start_date + timedelta(days=offset)
        if day.weekday() not in settings.available_weekdays:
            continue
        boundaries = working_boundaries(day, settings, zone)
        if boundaries is not None:
            day_boundaries[day] = boundaries
    days = list(day_boundaries)
    state = {
        day: {
            "cursor": day_boundaries[day][0],
            "working_end": day_boundaries[day][1],
            "used": 0,
            "count": 0,
        }
        for day in days
    }
    slots: list[ProposedScheduleSlot] = []
    unscheduled: list[UnscheduledTaskResponse] = []
    incomplete_by_id = {task.id: task for task in tasks if task.status != "COMPLETED"}
    incomplete = list(incomplete_by_id.values())

    for task in sorted(incomplete, key=lambda item: task_sort_key(item, start_date, zone)):
        overdue = is_overdue(task, start_date, zone)
        if task.estimated_minutes > settings.daily_capacity_minutes:
            unscheduled.append(_unscheduled(task, "DURATION_EXCEEDS_DAILY_CAPACITY", "Task duration exceeds the configured daily capacity.", overdue))
            continue
        if task.estimated_minutes > working_window_minutes(settings):
            unscheduled.append(_unscheduled(task, "DURATION_EXCEEDS_WORKING_WINDOW", "Task duration does not fit inside the configured working hours.", overdue))
            continue
        if not days:
            unscheduled.append(_unscheduled(task, "NO_AVAILABLE_DAY", "No configured weekday is available in this planning range.", overdue))
            continue

        placed = False
        deadline_blocked = False
        due = aware_utc(task.due_at) if task.due_at is not None else None
        for day in days:
            day_state = state[day]
            if day_state["used"] + task.estimated_minutes > settings.daily_capacity_minutes:
                continue
            start_at = day_state["cursor"]
            if day_state["count"]:
                start_at += timedelta(minutes=MINIMUM_BREAK_MINUTES)
            end_at = start_at + timedelta(minutes=task.estimated_minutes)
            if end_at > day_state["working_end"]:
                continue
            if due is not None and not overdue and end_at.astimezone(UTC) > due:
                deadline_blocked = True
                break

            slots.append(
                ProposedScheduleSlot(
                    task_id=task.id,
                    title=task.title,
                    start_at=start_at,
                    end_at=end_at,
                    position=len(slots),
                    priority=TaskPriority(task.priority),
                    due_at=due,
                    overdue=overdue,
                )
            )
            day_state["cursor"] = end_at
            day_state["used"] += task.estimated_minutes
            day_state["count"] += 1
            placed = True
            break

        if not placed:
            if deadline_blocked:
                unscheduled.append(_unscheduled(task, "DEADLINE_BEFORE_AVAILABLE_SLOT", "No valid continuous slot is available before this task's deadline.", overdue))
            else:
                unscheduled.append(_unscheduled(task, "NO_AVAILABLE_SLOT", "No continuous slot satisfies the working-hours, break, and capacity constraints.", overdue))

    return ScheduleProposal(slots=slots, unscheduled=unscheduled)


def validate_confirmed_slots(
    slots: list[ConfirmedSlotRequest],
    tasks_by_id: dict[str, Task],
    settings: PlanningSettings,
    start_date: date,
    end_date: date,
) -> None:
    zone = ZoneInfo(settings.timezone)
    if len(tasks_by_id) != len(slots):
        raise ScheduleValidationError("invalid_schedule_tasks", "One or more schedule tasks are unavailable.")

    by_day: dict[date, list[tuple[datetime, datetime]]] = {}
    daily_minutes: dict[date, int] = {}
    for slot in slots:
        task = tasks_by_id.get(slot.task_id)
        if task is None or task.status == "COMPLETED":
            raise ScheduleValidationError("invalid_schedule_tasks", "One or more schedule tasks are unavailable.")
        start_utc = aware_utc(slot.start_at)
        end_utc = aware_utc(slot.end_at)
        duration = int((end_utc - start_utc).total_seconds() / 60)
        if duration != task.estimated_minutes or (end_utc - start_utc).total_seconds() % 60:
            raise ScheduleValidationError("invalid_slot_duration", "Every slot must exactly match its task estimate.")

        local_start = start_utc.astimezone(zone)
        local_end = end_utc.astimezone(zone)
        local_day = local_start.date()
        if local_end.date() != local_day or local_day < start_date or local_day > end_date:
            raise ScheduleValidationError("slot_outside_range", "Schedule slots must stay within one day of the planning range.")
        if local_day.weekday() not in settings.available_weekdays:
            raise ScheduleValidationError("unavailable_weekday", "A schedule slot uses an unavailable weekday.")
        boundaries = working_boundaries(local_day, settings, zone)
        if boundaries is None or start_utc < boundaries[0] or end_utc > boundaries[1]:
            raise ScheduleValidationError("outside_working_hours", "A schedule slot is outside configured working hours.")

        daily_minutes[local_day] = daily_minutes.get(local_day, 0) + duration
        if daily_minutes[local_day] > settings.daily_capacity_minutes:
            raise ScheduleValidationError("daily_capacity_exceeded", "A schedule day exceeds the configured capacity.")

        overdue = is_overdue(task, start_date, zone)
        if task.due_at is not None and not overdue and end_utc > aware_utc(task.due_at):
            raise ScheduleValidationError("deadline_exceeded", "A schedule slot ends after its task deadline.")
        by_day.setdefault(local_day, []).append((start_utc, end_utc))

    for day_slots in by_day.values():
        ordered = sorted(day_slots)
        for previous, current in zip(ordered, ordered[1:]):
            if current[0] < previous[1] + timedelta(minutes=MINIMUM_BREAK_MINUTES):
                raise ScheduleValidationError("slots_overlap_or_break_missing", "Schedule slots must not overlap and must include the minimum break.")


def _unscheduled(task: Task, code: str, message: str, overdue: bool) -> UnscheduledTaskResponse:
    return UnscheduledTaskResponse(
        task_id=task.id,
        title=task.title,
        reason_code=code,
        message=message,
        overdue=overdue,
    )
