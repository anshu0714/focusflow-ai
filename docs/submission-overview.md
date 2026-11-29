# FocusFlow AI — MCA Submission Overview

## Problem, objective, and solution

Students and professionals often capture work as scattered notes, then struggle to turn them into prioritized tasks that fit real deadlines and available time. FocusFlow AI provides a review-first workflow: AI may suggest structure, but the user controls what is saved and when a schedule becomes permanent.

The project demonstrates practical full-stack engineering, safe generative-AI integration, deterministic constraint handling, and per-user security in a reproducible MVP. It is not merely a chatbot: AI interprets notes, while validated conventional software owns persistence and scheduling.

## Features and workflow

1. Register or log in.
2. Create, edit, complete, and delete personal tasks.
3. Optionally submit a note to local Ollama.
4. Edit, accept, or reject each transient suggestion.
5. Configure weekdays, work hours, capacity, and IANA timezone.
6. Generate a transient weekly proposal.
7. Remove unwanted slots and review unscheduled reasons.
8. Explicitly confirm the revised proposal.
9. Update task progress and log out safely.

The responsive UI covers loading, empty, success, validation, provider-unavailable, and API-error states.

## Stack and architecture

The frontend uses React, Vite, TypeScript, and Tailwind CSS. It calls a FastAPI REST backend through a typed API client. FastAPI uses Pydantic for boundary validation, SQLAlchemy 2.x for persistence, Alembic for migrations, and SQLite for a zero-cost local database.

The backend is a modular monolith: routers handle HTTP; reusable dependencies establish identity; ORM sessions handle transactions; an AI adapter isolates provider communication; and the scheduler remains independent of HTTP and LLM behavior. This is testable without the operational cost of microservices.

## Data model

- `users`: unique normalized email, Argon2id password hash, name, timestamps.
- `sessions`: hashed opaque token, CSRF token, expiry, and user relationship.
- `tasks`: owned description, due time, estimate, priority, status, source, and timestamps.
- `planning_preferences`: one owned work-window/capacity/timezone record per user.
- `schedules`: an owned confirmed date range.
- `schedule_items`: ordered, unique-per-schedule task slots.

Foreign keys, indexes, checks, and cascades are detailed in `database-schema.md`. SQLite foreign keys are enabled per connection. Two Alembic revisions reproduce the schema; startup does not call `create_all()`.

## API modules

- `GET /api/health`
- `/api/auth`: register, login, logout, current user
- `/api/tasks`: authenticated CRUD, filtering, bounded pagination
- `POST /api/ai/extract-tasks`: authenticated, rate-limited extraction
- `/api/planning`: owned preferences, preview, confirmation

`api-contracts.md` contains exact structures. Errors do not expose passwords, tokens, prompts, or provider internals.

## AI extraction

`TaskExtractionProvider` separates provider details from extraction rules. The implementation calls local Ollama; tests inject a deterministic mock. Notes are bounded, authenticated, and rate-limited. JSON output is parsed into strict Pydantic schemas covering title, description, duration, priority, optional due date, explanation, and optional confidence.

The model has no authorization, persistence, tool, or scheduling authority. Suggestions remain transient until accepted through the task API; vague dates remain unset. An unavailable or invalid provider fails safely while manual workflows continue. Limitations include model-dependent quality, uncalibrated confidence, and no custom training dataset. FocusFlow does not store raw notes, although a remotely configured Ollama host would receive them.

## Deterministic scheduling

The service receives owned incomplete tasks, preferences, and a validated date range. It sorts deterministically by deadline category, due time, priority, creation time, and ID, then places each full task in the earliest valid slot.

It excludes completed/duplicate tasks, unavailable weekdays, overlaps, out-of-hours work, and capacity overflow. It uses continuous blocks, fixed 15-minute breaks, and no silent duration changes. Deadlines are boundaries; overdue tasks may be rescheduled with a visible label. Unplaceable tasks receive reasons. The default horizon is seven days. The algorithm is constraint-valid, not mathematically optimal.

Preview writes nothing. A short-lived HMAC token binds the user to the exact proposal. Clients may remove slots but not add, move, or edit them. Confirmation verifies the token, reloads tasks/preferences, rechecks constraints, and commits schedule/items transactionally.

## Authentication and security

- Argon2id password hashes are never returned.
- Cryptographically random session tokens use an HttpOnly cookie; only SHA-256 token hashes are stored.
- Double-submit CSRF checks protect authenticated writes; SameSite/Secure cookies and CORS are environment-aware.
- Expiry/logout are server-enforced, and all resource queries are owner-scoped.
- Bodies, fields, enums, dates, ranges, timezones, and AI output are bounded and validated.
- Auth and AI endpoints have single-process rate limits appropriate to this MVP.
- Signed previews and transactional confirmation protect schedule integrity.

SQLite concurrency and process-local throttling are accepted single-machine MVP trade-offs, not production guarantees.

## Setup and verification

The repository `README.md` contains exact Windows PowerShell setup, environment, migration, execution, Ollama, and test commands. Standard development runs FastAPI on port 8000 and Vite on port 5173, with no paid service.

Backend testing covers health, migrations, auth/CSRF, ownership, CRUD, AI failures/limits, scheduling/DST, signed previews, transactions, and the isolated user journey. Frontend testing covers authentication, tasks, AI review, planning, confirmation, logout errors, and API errors. Lint, production build, dependency checks, and fresh-database migration verification supplement the suites.

**Day 7 verification (29 November 2026):** 79 backend tests passed in 12.65 seconds with three dependency deprecation warnings; 14 frontend tests passed; frontend lint and production build passed; `pip check` found no broken requirements. A fresh temporary SQLite database upgraded through all revisions to `20261129_0002`, contained the seven expected tables, and `alembic check` reported no new upgrade operations. The temporary database was removed; the developer database was not accessed by this verification.

The warnings are non-failing upstream compatibility notices: one Starlette reference to a deprecated AnyIO alias and two uses of Python's deprecated default SQLite datetime adapter in a migration-constraint test. They are recorded as follow-up maintenance rather than hidden or treated as failures.

## Limitations and future scope

- SQLite and in-memory throttling target a single-machine demonstration.
- There is no separate confirmed-schedule history screen.
- Ollama/model installation is required only for live extraction.
- Tasks are not split; breaks are fixed; the greedy scheduler does not optimize preferences.
- No calendar sync, notifications, teams, payments, voice, mobile app, autonomous execution, or advanced analytics exists.

Possible future work includes PostgreSQL, distributed throttling, hardened HTTPS deployment, observability, evaluated extraction datasets, schedule lifecycle controls, and calendar export. These are proposals, not implemented capabilities.
