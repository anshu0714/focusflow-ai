# Architecture

## Technology stack

- React, Vite, TypeScript, and Tailwind CSS for the responsive web client.
- FastAPI, Pydantic, and SQLAlchemy for a typed REST backend.
- SQLite for the local MVP database, with Alembic managing schema migrations.
- Pytest and HTTPX for backend tests; Vitest and React Testing Library for frontend tests.

Exact dependency versions are pinned by the backend and frontend dependency files. Authentication uses hashed opaque server-side sessions in an HttpOnly cookie with double-submit CSRF protection, as recorded in `docs/decisions.md`.

## System architecture

A modular monolith serves a JSON REST API to a single-page application. Backend modules should separate transport, application services, persistence, AI-provider adaptation, and deterministic scheduling without creating framework-heavy layers. The browser never accesses the database or AI provider directly.

## Component responsibilities

- **Frontend:** authentication screens, task management, suggestion review, availability input, schedule editing, confirmation, and progress display.
- **API routes:** authentication boundary, request validation, response mapping, and status codes.
- **Application services:** use-case orchestration, ownership checks, transactions, and domain-rule enforcement.
- **Persistence:** SQLAlchemy models, queries scoped by user, and SQLite transaction handling.
- **AI adapter:** provider-neutral extraction request and normalized structured response.
- **Scheduler:** pure, deterministic placement logic and explicit conflict output.

## API architecture

Use JSON REST routes under `/api`; introducing versioned routes later is a breaking compatibility decision. Authenticate every protected request and resolve owned records with both resource ID and authenticated user ID. Use Pydantic request and response models, stable error envelopes, explicit pagination where lists can grow, and transactions for multi-record writes. See `docs/api-contracts.md`.

## Database approach

SQLite is sufficient for a single-node academic MVP. Store UTC timestamps and date/time planning values with an explicit user time-zone assumption at the API boundary. Enforce foreign keys, uniqueness, useful indexes, and cascade behavior deliberately. Keep queries portable enough for a later PostgreSQL migration. See `docs/database-schema.md`.

## AI integration

Define a small provider interface that accepts note text and returns candidate task data. Provider credentials come from environment configuration. Require strict structured output, then validate again with Pydantic; reject unknown or malformed data. Treat note content as untrusted and ensure it cannot override system rules. Return a provider-unavailable result that lets users enter tasks manually. Do not persist provider output directly.

AI supports extraction, priority and duration suggestions, and short explanations. It does not authorize data access, confirm tasks, or enforce schedule feasibility. No custom model or vector database is justified without a suitable dataset or measured retrieval need.

## Scheduling strategy

The implemented deterministic heuristic validates inputs, orders tasks by deadline category, deadline, priority, and stable tie-breakers, and allocates each task as one continuous block within eligible daily capacity. It does not split tasks. It returns scheduled blocks, unscheduled tasks, and human-readable reasons. Removed slots and all remaining constraints are revalidated before confirmation. Results are proposals, never mathematically optimal schedules.

## Security

Hash passwords with a current password-hashing library; never store plaintext credentials. Choose secure cookie-based sessions or bearer tokens during scaffolding and document CSRF implications. Apply server-side ownership checks, input limits, safe error messages, secret-free logs, AI request limits, and rate limiting on authentication and AI endpoints. Never interpolate user input into SQL or prompts that grant authority.

## Future scalability

If measured usage requires it, SQLite can move to PostgreSQL, AI requests can use a background job queue, and static assets can be deployed separately. Preserve service interfaces and portable queries to make these changes possible. Do not add these systems during the MVP.
