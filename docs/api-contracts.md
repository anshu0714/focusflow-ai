# REST API Contracts

Implemented routes live under `/api`. Responses use UTC ISO 8601 timestamps, authenticated ownership checks, and a consistent error shape: `{ "error": { "code": "string", "message": "string", "details": {} } }`. A later versioning change is a breaking API decision.

## Authentication

- `POST /api/auth/register` — `{ name, email, password }` → `201 { id, name, email, created_at, updated_at }` and session/CSRF cookies.
- `POST /api/auth/login` — `{ email, password }` → `200 { id, name, email, created_at, updated_at }` and new session/CSRF cookies.
- `POST /api/auth/logout` — requires the session cookie and `X-CSRF-Token` matching the CSRF cookie → `204`, invalidates the database session, and clears cookies.
- `GET /api/auth/me` — requires a valid unexpired session cookie → `200 { id, name, email, created_at, updated_at }`.

Passwords are 8–128 characters for registration, write-only, and never appear in responses or validation details. Names are 1–120 trimmed characters. Emails are validated then trimmed and case-folded. Duplicate email returns `409`; invalid credentials return a generic `401`; absent, invalid, or expired authentication returns `401`; CSRF failure returns `403`; malformed input returns `422`; and request bodies over 16 KiB return `413` by default.

The opaque session token is sent in an HttpOnly cookie. A separate readable CSRF cookie must be copied to `X-CSRF-Token` for every state-changing authenticated request. The frontend must send credentials with API requests. Cookie Secure behavior and credentialed CORS origins are environment-configured.

## Tasks

Task shape: `{ id, title, description, due_at, estimated_minutes, priority, status, source, created_at, updated_at }`. Priority is `LOW | MEDIUM | HIGH`; status is `TODO | IN_PROGRESS | COMPLETED`; source is `MANUAL | AI_SUGGESTION`.

- `GET /api/tasks?status=&priority=&limit=&offset=` → `200 { items, total, limit, offset }`. `limit` defaults to 50 and is bounded to 1–100; `offset` defaults to 0.
- `POST /api/tasks` — `{ title, description?, due_at?, estimated_minutes, priority?, status? }` → `201` and the task shape. The server derives ownership and assigns `source: MANUAL`.
- `GET /api/tasks/{task_id}` → `200` and the task shape.
- `PATCH /api/tasks/{task_id}` — one or more editable task fields → `200` and the task shape.
- `DELETE /api/tasks/{task_id}` → `204`.

All task routes require authentication. `POST`, `PATCH`, and `DELETE` also require the CSRF header. Unknown or unowned IDs return `404` to avoid resource enumeration. Clients cannot set `id`, `user_id`, `source`, `created_at`, or `updated_at`. Titles are 1–200 trimmed characters, descriptions are at most 2,000 characters, durations are 1–1,440 minutes, and submitted due times require an explicit UTC offset.

### Task timers

Task responses additionally report `tracked_seconds` (sum of closed sessions), `active_timer_id`, and `active_timer_started_at` (UTC or null).

- `POST /api/tasks/{task_id}/timer/start` with `{ entry_id }` (client-generated UUID) returns the current task. Reuse the UUID when retrying the same start. Completed tasks and a running timer elsewhere on the account return `409`.
- `POST /api/tasks/{task_id}/timer/stop` with `{ entry_id }` targets a specific session and returns the current task. Repeating a stop does not stop later sessions. Unknown or unowned tasks and entries return `404`.

Both endpoints require authentication and CSRF. Updating a task to COMPLETED closes any running timer for that task in the same transaction.

Task responses also expose `completed_at` (UTC or null).

- `GET /api/tasks/{task_id}/time-entries?offset=0` returns up to 20 owned entries, newest first. Each includes `id`, `source` (TIMED or MANUAL), `started_at`, `stopped_at`, `duration_seconds`, `corrected_seconds`, and `note`. Manual timestamps represent logging time.
- `POST /api/tasks/{task_id}/time-entries` adds missed time with a retry UUID `entry_id`, whole `duration_seconds` (1–86400), and optional `note` (max 500 characters). Returns the updated task.
- `PATCH /api/tasks/{task_id}/time-entries/{entry_id}` updates a closed entry's `duration_seconds` (0–86400, or null to restore the original) and/or `note` (null or blank clears it). Returns the updated task. Running entries return `409`.

Time history requires authentication. Writes also require CSRF. Unknown and unowned resources return `404`.

## AI extraction and review

- `POST /api/ai/extract-tasks` — `{ note }` → `200 { suggestions, provider }`.

Suggestion shape: `{ id, title, description, estimated_minutes, priority, due_at, priority_explanation, confidence }`. The note is trimmed and must contain 1–5,000 characters. The endpoint requires a valid authenticated session and matching CSRF header. Suggestions are limited to 20, strictly validated, returned for review, and never persisted by extraction.

The current per-user limit defaults to five extraction attempts per 60 seconds. A limit breach returns `429 ai_rate_limit_exceeded`. Provider timeout or unavailability returns `503 ai_unavailable`; malformed provider output returns `502 ai_invalid_response`. These responses never expose provider internals or prompts. The frontend saves an accepted, edited suggestion by explicitly calling `POST /api/tasks`; rejected and unreviewed suggestions remain browser-only.

Example request:

```json
{ "note": "Finish the report by 1 December at 5 PM +05:30, then email my supervisor." }
```

Example response:

```json
{
  "provider": "ollama",
  "suggestions": [
    {
      "id": "c8e3c211-f8c5-4fa4-b187-86edc7ff32b8",
      "title": "Finish the report",
      "description": null,
      "estimated_minutes": 90,
      "priority": "HIGH",
      "due_at": "2026-12-01T11:30:00Z",
      "priority_explanation": "The note contains a near, explicit deadline.",
      "confidence": 0.88
    }
  ]
}
```

## Planning preferences

- `GET /api/planning/preferences` → effective preferences. If no row exists, returns Monday–Friday, `09:00:00`–`17:00:00`, 480 minutes, UTC, and `is_default: true` without persisting anything.
- `PUT /api/planning/preferences` — `{ available_weekdays, daily_start_time, daily_end_time, daily_capacity_minutes, timezone }` → saved preferences with `is_default: false`.

Weekdays use `0` for Monday through `6` for Sunday and must be unique. Times use local wall-clock values. Capacity must be positive and no greater than the working window. Timezone must be a valid IANA name. Both routes require authentication; PUT also requires CSRF.

## Schedule preview and confirmation

- `GET /api/planning/confirmed/latest` — authenticated read of the current user's most recently confirmed schedule, in the same shape as confirmation. Returns `200 null` when the user has no saved schedule. Block timestamps stay in UTC; the response timezone is the user's current planning display timezone.

- `POST /api/planning/preview` — optional `{ start_date, end_date }` → `{ proposal_token, start_date, end_date, timezone, break_minutes, slots, unscheduled }`.
- `POST /api/planning/confirm` — `{ proposal_token, start_date, end_date, slots }` → `201 { id, start_date, end_date, status, created_at, timezone, items }`.

Omitting both preview dates uses seven local calendar days starting today in the configured timezone. Explicit inclusive ranges may span 1–31 days. Preview requires authentication and CSRF, loads only owned incomplete tasks, returns UTC slot timestamps plus the display timezone, and persists nothing.

Slot shape: `{ task_id, title, start_at, end_at, position, priority, due_at, overdue }`. Unscheduled shape: `{ task_id, title, reason_code, message, overdue }`. Reasons include `DURATION_EXCEEDS_DAILY_CAPACITY`, `DURATION_EXCEEDS_WORKING_WINDOW`, `NO_AVAILABLE_DAY`, `DEADLINE_BEFORE_AVAILABLE_SLOT`, and `NO_AVAILABLE_SLOT`.

Confirmation requires CSRF and accepts only a reviewed subset of the signed preview slots after removals. The short-lived preview token is HMAC-signed and binds the authenticated user, range, expiry, confirmation key, and allowed task/time slots. Invented, modified, expired, cross-user, or range-replayed tokens return `422 invalid_proposal_token`. The server then reloads owned tasks and current preferences and revalidates eligibility, exact duration, planning range, weekdays, working hours, daily capacity, deadlines, overlaps, 15-minute breaks, unique tasks, and unique positions. Any invalid item rejects the whole request. The embedded unique confirmation key makes retries idempotent without duplicate items.

Example preview excerpt:

```json
{
  "proposal_token": "11111111-1111-4111-8111-111111111111",
  "start_date": "2026-11-30",
  "end_date": "2026-12-06",
  "timezone": "Asia/Kolkata",
  "break_minutes": 15,
  "slots": [{
    "task_id": "task-uuid",
    "title": "Finish report",
    "start_at": "2026-11-30T03:30:00Z",
    "end_at": "2026-11-30T05:00:00Z",
    "position": 0,
    "priority": "HIGH",
    "due_at": "2026-12-01T11:30:00Z",
    "overdue": false
  }],
  "unscheduled": []
}
```

## Pilot

- `GET /api/pilot` returns the current account's `participant`, `training`, `workload`, and `testing` (nullable until frozen).
- `POST /api/pilot/training` accepts a 1–32 character alphanumeric pseudonym with optional hyphens or underscores. It freezes up to 1,000 recent eligible observations.
- `POST /api/pilot/workload` accepts `{ start_date, end_date, task_ids }`. It freezes an inclusive 1–31 day horizon, current planning preferences, and up to 100 owned To do tasks with no time entries. The server supplies the planning timestamp.
- `POST /api/pilot/testing` freezes outcomes after every planned task has a matching positive, completed timer-only observation and the first timer estimate matches the plan.

All writes require CSRF. POST retries return the saved state once the artifact exists. The JSON artifacts are compatible with the offline replay and omit names, task titles, descriptions, and notes.

## Future contracts (not implemented)

The remaining dashboard summary contract is optional later work; the current dashboard derives its values from owned task data.

## Dashboard

- `GET /dashboard/summary` → `200 { task_counts, completed_minutes, upcoming_tasks, current_schedule_id? }`.

The dashboard derives data from owned tasks; it is not a separate source of truth.

Hosted AI extraction may use the Gemini provider via server-side configuration. The request, validated suggestion response, approval flow and error codes are unchanged.

Basic validation: obvious junk AI notes and task titles are rejected with 422 before provider calls or persistence; valid non-actionable notes may return zero suggestions. Cloud Gemini requests additionally share a configurable per-process rolling daily budget. Planning preview accepts up to 100 unfinished tasks. Required task fields cannot be explicitly nulled on PATCH.

Cloud AI recovery: one bounded retry for transient Gemini failures, then at most one Groq attempt when configured. Quota and other non-transient failures skip retry. The response provider field identifies the provider that actually returned validated suggestions. An overall logical request cap and per-provider attempt caps apply.

AI Notes additionally perform a local English lexicon check for predominantly ASCII-letter notes, requiring recognizable English context before contacting Gemini or Groq. Primarily non-Latin notes bypass this English check; the existing structural checks remain. The browser rejects dense mixed keyboard mashes. This is an offline heuristic and may reject unfamiliar English-only shorthand; users can include a short action or context phrase.
