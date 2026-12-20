# Database Schema

Use application-generated UUID strings for primary keys. All timestamps are UTC. Enable SQLite foreign-key enforcement on every connection. Alembic owns schema creation and evolution; application startup must not call `create_all()`.

## `users`

- `id` primary key.
- `email` normalized, required, unique.
- `password_hash` required.
- `name` required, trimmed, and limited to 120 characters.
- `created_at`, `updated_at` required.

Index: unique normalized email.

## `auth_sessions`

- `id` UUID string primary key; `user_id` required foreign key to `users` with cascade delete.
- `token_hash` required unique SHA-256 digest of a cryptographically random opaque token. The raw token exists only in the client cookie.
- `csrf_token_hash` required SHA-256 digest of the separate CSRF token.
- `expires_at` and `created_at` required UTC timestamps.

Indexes: unique token hash, user ID, and expiry time. Expired records never authenticate and may be cleaned up later as routine maintenance.

## `tasks`

- `id` UUID string primary key; `user_id` required foreign key to `users` with cascade delete.
- `title` required, trimmed, and 1–200 characters; `description` optional and at most 2,000 characters.
- `due_at` optional UTC timestamp; clients must submit an explicit timezone offset.
- `estimated_minutes` required integer from 1 through 1,440.
- `priority` constrained to `LOW`, `MEDIUM`, or `HIGH`.
- `status` constrained to `TODO`, `IN_PROGRESS`, or `COMPLETED`.
- `source` constrained to `MANUAL` or `AI_SUGGESTION`. Day 3 API creation always assigns `MANUAL` server-side.
- `created_at`, `updated_at` required.

Indexes: `(user_id, status)`, `(user_id, due_at)`, `(user_id, priority)`. Deleting a user cascades to tasks.

## `planning_preferences`

- `user_id` is both the primary key and a foreign key to `users` with cascade delete, enforcing one record per user.
- `available_weekdays` stores the validated, sorted weekday numbers `0` (Monday) through `6` (Sunday).
- `daily_start_time` and `daily_end_time` define the local working window.
- `daily_capacity_minutes` is positive, at most 1,440, and must not exceed the working-window length.
- `timezone` is a validated IANA timezone identifier.
- `created_at` and `updated_at` are UTC timestamps.

When no row exists, the API returns documented defaults without writing to the database: Monday–Friday, 09:00–17:00, 480 minutes, and UTC.

## `schedules`

- `id` UUID string primary key; `user_id` references `users` with cascade delete.
- `confirmation_key` is a globally unique preview token used to make repeated confirmation idempotent.
- `start_date` and `end_date` contain the inclusive local planning range.
- `status` is constrained to `CONFIRMED`; previews are never stored as draft schedules.
- `created_at` is a UTC timestamp.

Index: `(user_id, created_at)`. The date range is constrained so start does not follow end.

## `schedule_items`

- `id` UUID string primary key; `schedule_id` references `schedules` with cascade delete.
- `task_id` references `tasks`; deleting a task cascades its confirmed schedule items for the current MVP.
- `start_at` and `end_at` are UTC timestamps; `end_at` must follow `start_at`.
- `position` is non-negative and preserves reviewed display order.

Constraints prevent duplicate `(schedule_id, task_id)` and `(schedule_id, position)` pairs. Indexes support schedule/start-time and task lookups.

## `task_time_entries`

Feedback adds `source` (existing entries default to TIMED), nullable `corrected_seconds` and nullable `note`. Original timestamps and duration remain intact. The task total uses the correction when present. The `tasks.completed_at` column is nullable and is populated for new completions only.

Each row stores a session UUID, task and user foreign keys, server UTC start and optional stop, recorded whole seconds, and an estimate snapshot taken at start. A partial unique index permits one open entry per user. Closed entries require an ordered stop and nonnegative duration. Task or user deletion cascades to its entries.

## `pilot_runs`

One row per account keyed by `user_id` with cascading account deletion. Stores the pseudonym and frozen JSON training snapshot, workload manifest, and testing snapshot. Workload and testing start null. Saved artifacts are independent of later changes or deletions to their source tasks.

## Future schema (not implemented)

The following entities remain design notes for later MVP days and do not exist in the current migration history.

### `task_extractions`

- `id` primary key; `user_id` required foreign key.
- `note_text` required and bounded; consider retention minimization after the academic demo.
- `provider_name` optional; `status` required (`completed`, `failed`, `decided`).
- `created_at`, `decided_at` optional.

Index: `(user_id, created_at)`. No provider credential or raw secret is stored.

### `task_suggestions`

- `id` primary key; `extraction_id` required foreign key.
- Suggested task fields matching the validated extraction schema.
- `rationale` required and bounded; `warnings_json` optional JSON text.
- `decision` nullable (`accepted`, `rejected`); `accepted_task_id` nullable foreign key.
- `created_at`, `decided_at` optional.

Constraints: one decision per suggestion; accepted decision requires `accepted_task_id`; rejected decision forbids it. Index `(extraction_id, decision)`.

## Relationships and transactions

A user owns authentication sessions, tasks, planning preferences, and confirmed schedules. A schedule owns its items, and each item references one owned task. Confirmation validates the complete submitted set before one transaction inserts the schedule and all items. Query owned resources using both IDs and the authenticated user, never a client-supplied user ID.

Hosted deployments can use PostgreSQL (Neon) through the same SQLAlchemy models and Alembic migrations. SQLite remains the local default.
