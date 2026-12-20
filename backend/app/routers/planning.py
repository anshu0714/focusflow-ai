"""Planning preferences, deterministic preview, and confirmed schedule persistence."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.dependencies import CsrfProtectedSession, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import PlanningPreferences, Schedule, ScheduleItem, Task, User, utc_now
from app.planning_tokens import (
    InvalidPreviewToken,
    create_preview_token,
    decode_preview_token,
    validate_preview_submission,
)
from app.schemas import (
    ConfirmedScheduleItemResponse,
    ConfirmedScheduleResponse,
    PlanningConfirmRequest,
    PlanningPreferencesRequest,
    PlanningPreferencesResponse,
    PlanningPreviewResponse,
    PlanningRangeRequest,
)
from app.scheduling import (
    DEFAULT_HORIZON_DAYS,
    MINIMUM_BREAK_MINUTES,
    PlanningSettings,
    ScheduleValidationError,
    generate_schedule,
    validate_confirmed_slots,
)


router = APIRouter(prefix="/api/planning", tags=["planning"])
DEFAULT_WEEKDAYS = [0, 1, 2, 3, 4]
DEFAULT_START_TIME = time(9, 0)
DEFAULT_END_TIME = time(17, 0)
DEFAULT_CAPACITY_MINUTES = 480
DEFAULT_TIMEZONE = "UTC"


def settings_from_model(preferences: PlanningPreferences | None) -> PlanningSettings:
    if preferences is None:
        return PlanningSettings(
            available_weekdays=tuple(DEFAULT_WEEKDAYS),
            daily_start_time=DEFAULT_START_TIME,
            daily_end_time=DEFAULT_END_TIME,
            daily_capacity_minutes=DEFAULT_CAPACITY_MINUTES,
            timezone=DEFAULT_TIMEZONE,
        )
    return PlanningSettings(
        available_weekdays=tuple(int(day) for day in preferences.available_weekdays.split(",")),
        daily_start_time=preferences.daily_start_time,
        daily_end_time=preferences.daily_end_time,
        daily_capacity_minutes=preferences.daily_capacity_minutes,
        timezone=preferences.timezone,
    )


def preferences_response(preferences: PlanningPreferences | None) -> PlanningPreferencesResponse:
    settings = settings_from_model(preferences)
    return PlanningPreferencesResponse(
        available_weekdays=list(settings.available_weekdays),
        daily_start_time=settings.daily_start_time,
        daily_end_time=settings.daily_end_time,
        daily_capacity_minutes=settings.daily_capacity_minutes,
        timezone=settings.timezone,
        created_at=preferences.created_at if preferences else None,
        updated_at=preferences.updated_at if preferences else None,
        is_default=preferences is None,
    )


def resolve_range(request: PlanningRangeRequest, timezone: str) -> tuple[date, date]:
    start = request.start_date or datetime.now(ZoneInfo(timezone)).date()
    if start.year < 1900 or start.year > 9998 or (request.end_date and request.end_date.year > 9998):
        raise ApiError(422, "invalid_planning_range", "Choose planning dates between 1900 and 9998.")
    end = request.end_date or start + timedelta(days=DEFAULT_HORIZON_DAYS - 1)
    return start, end


@router.get("/preferences", response_model=PlanningPreferencesResponse)
def get_preferences(user: CurrentUser, db: DatabaseSession) -> PlanningPreferencesResponse:
    preferences = db.get(PlanningPreferences, user.id)
    return preferences_response(preferences)


@router.put("/preferences", response_model=PlanningPreferencesResponse)
def put_preferences(
    payload: PlanningPreferencesRequest,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> PlanningPreferencesResponse:
    preferences = db.get(PlanningPreferences, auth_session.user_id)
    if preferences is None:
        preferences = PlanningPreferences(
            user_id=auth_session.user_id,
            available_weekdays=",".join(str(day) for day in payload.available_weekdays),
            daily_start_time=payload.daily_start_time,
            daily_end_time=payload.daily_end_time,
            daily_capacity_minutes=payload.daily_capacity_minutes,
            timezone=payload.timezone,
        )
        db.add(preferences)
    else:
        preferences.available_weekdays = ",".join(str(day) for day in payload.available_weekdays)
        preferences.daily_start_time = payload.daily_start_time
        preferences.daily_end_time = payload.daily_end_time
        preferences.daily_capacity_minutes = payload.daily_capacity_minutes
        preferences.timezone = payload.timezone
        preferences.updated_at = utc_now()
    db.commit()
    db.refresh(preferences)
    return preferences_response(preferences)


@router.post("/preview", response_model=PlanningPreviewResponse)
def preview_schedule(
    payload: PlanningRangeRequest,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> PlanningPreviewResponse:
    preferences = db.get(PlanningPreferences, auth_session.user_id)
    settings = settings_from_model(preferences)
    start_date, end_date = resolve_range(payload, settings.timezone)
    tasks = list(
        db.scalars(
            select(Task).where(Task.user_id == auth_session.user_id, Task.status != "COMPLETED").limit(101)
        ).all()
    )
    if len(tasks) > 100:
        raise ApiError(422, "planning_task_limit", "Complete or remove tasks until at most 100 unfinished tasks remain.")
    proposal = generate_schedule(tasks, settings, start_date, end_date)
    return PlanningPreviewResponse(
        proposal_token=create_preview_token(
            auth_session.user_id,
            start_date,
            end_date,
            proposal.slots,
        ),
        start_date=start_date,
        end_date=end_date,
        timezone=settings.timezone,
        break_minutes=MINIMUM_BREAK_MINUTES,
        slots=proposal.slots,
        unscheduled=proposal.unscheduled,
    )


@router.get("/confirmed/latest", response_model=ConfirmedScheduleResponse | None)
def latest_confirmed_schedule(user: CurrentUser, db: DatabaseSession) -> ConfirmedScheduleResponse | None:
    schedule = db.scalar(
        select(Schedule)
        .options(selectinload(Schedule.items).selectinload(ScheduleItem.task))
        .where(Schedule.user_id == user.id, Schedule.status == "CONFIRMED")
        .order_by(Schedule.created_at.desc(), Schedule.id.desc())
        .limit(1)
    )
    if schedule is None:
        return None
    settings = settings_from_model(db.get(PlanningPreferences, user.id))
    return schedule_response(schedule, settings.timezone)


@router.post("/confirm", response_model=ConfirmedScheduleResponse, status_code=201)
def confirm_schedule(
    payload: PlanningConfirmRequest,
    auth_session: CsrfProtectedSession,
    db: DatabaseSession,
) -> ConfirmedScheduleResponse:
    try:
        claims = decode_preview_token(
            payload.proposal_token,
            auth_session.user_id,
            payload.start_date,
            payload.end_date,
        )
    except InvalidPreviewToken as exc:
        raise ApiError(422, "invalid_proposal_token", "The schedule preview is invalid or no longer available. Generate a new preview.") from exc

    existing = db.scalar(
        select(Schedule)
        .options(selectinload(Schedule.items).selectinload(ScheduleItem.task))
        .where(
            Schedule.confirmation_key == claims.confirmation_key,
            Schedule.user_id == auth_session.user_id,
        )
    )
    preferences = db.get(PlanningPreferences, auth_session.user_id)
    settings = settings_from_model(preferences)
    if existing is not None:
        return schedule_response(existing, settings.timezone)
    try:
        validate_preview_submission(claims, payload.slots)
    except InvalidPreviewToken as exc:
        raise ApiError(422, "invalid_proposal_token", "The schedule preview is invalid or no longer available. Generate a new preview.") from exc

    task_ids = [slot.task_id for slot in payload.slots]
    tasks = list(
        db.scalars(
            select(Task).where(Task.user_id == auth_session.user_id, Task.id.in_(task_ids))
        ).all()
    ) if task_ids else []
    tasks_by_id = {task.id: task for task in tasks}
    try:
        validate_confirmed_slots(
            payload.slots,
            tasks_by_id,
            settings,
            payload.start_date,
            payload.end_date,
        )
    except ScheduleValidationError as exc:
        raise ApiError(422, exc.code, exc.message) from exc

    schedule = Schedule(
        user_id=auth_session.user_id,
        confirmation_key=claims.confirmation_key,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="CONFIRMED",
    )
    schedule.items = [
        ScheduleItem(
            task_id=slot.task_id,
            start_at=slot.start_at,
            end_at=slot.end_at,
            position=slot.position,
        )
        for slot in payload.slots
    ]
    db.add(schedule)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(Schedule)
            .options(selectinload(Schedule.items).selectinload(ScheduleItem.task))
            .where(
                Schedule.confirmation_key == claims.confirmation_key,
                Schedule.user_id == auth_session.user_id,
            )
        )
        if existing is not None:
            return schedule_response(existing, settings.timezone)
        raise ApiError(409, "schedule_confirmation_conflict", "The schedule could not be confirmed because its state changed.") from exc

    saved = db.scalar(
        select(Schedule)
        .options(selectinload(Schedule.items).selectinload(ScheduleItem.task))
        .where(Schedule.id == schedule.id)
    )
    assert saved is not None
    return schedule_response(saved, settings.timezone)


def schedule_response(schedule: Schedule, timezone: str) -> ConfirmedScheduleResponse:
    return ConfirmedScheduleResponse(
        id=schedule.id,
        start_date=schedule.start_date,
        end_date=schedule.end_date,
        status=schedule.status,
        created_at=schedule.created_at,
        timezone=timezone,
        items=[
            ConfirmedScheduleItemResponse(
                task_id=item.task_id,
                title=item.task.title,
                start_at=item.start_at,
                end_at=item.end_at,
                position=item.position,
            )
            for item in sorted(schedule.items, key=lambda value: value.position)
        ],
    )
