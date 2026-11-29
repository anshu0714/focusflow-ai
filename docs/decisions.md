# Technical Decision Log

## Accepted decisions

### D001 — Modular monolith

Use one FastAPI backend, one React frontend, and one database. This meets the short deadline and keeps deployment, debugging, and transactions simple.

### D002 — SQLite for the MVP

SQLite supports a local academic demonstration without infrastructure cost. Use SQLAlchemy and portable schema choices to preserve a PostgreSQL migration path.

### D003 — REST under `/api`

The current MVP uses JSON REST routes under `/api`, matching the implemented health, authentication, task, and AI clients. Introducing versioned routes later is a breaking change that requires an explicit compatibility decision. The browser has no direct database or provider access.

### D004 — Provider-neutral AI adapter

AI extraction sits behind a small interface configured through environment variables. This avoids credential hardcoding and permits free, local, or hosted providers without changing domain logic.

### D005 — Strict validation and approval gate

AI output is validated as untrusted structured data and stored only as reviewable suggestions. Explicit user acceptance is required to create tasks.

### D006 — Deterministic scheduling

Scheduling is ordinary testable code. The LLM may suggest task attributes or explanations but cannot enforce capacity or independently save a schedule.

### D007 — No speculative infrastructure

No microservices, job queue, vector database, Kubernetes, or paid managed dependency is introduced until a measured requirement exists.

### D008 — Opaque server-side sessions with CSRF protection

Use cryptographically random opaque session tokens delivered through HttpOnly cookies. Store only SHA-256 token digests in `auth_sessions`, expire sessions server-side, and delete the record on logout. Use a separate random CSRF token: its digest is stored with the session, its raw value is readable in a SameSite cookie, and state-changing authenticated requests must repeat it in `X-CSRF-Token`.

This is simpler to revoke and reason about than refresh-token infrastructure. It adds a database lookup per authenticated request and requires the frontend to send cookies and a CSRF header. Development cookies may use local HTTP; production defaults to Secure cookies. Credentialed CORS accepts only configured origins.

### D009 — UUID identifiers and Alembic-managed schema

Use application-generated UUID strings for users, sessions, and later domain entities. They are safe to expose as opaque identifiers and remain portable beyond SQLite. Alembic is the only schema-management mechanism; runtime code does not call `create_all()`.

### D010 — Optional local Ollama extraction provider

Use Ollama as the Day 4 demonstration provider because it is locally runnable, requires no paid service or API key, supports JSON Schema structured output, and can be called through the existing HTTPX dependency. Provider-specific HTTP and prompt code remains behind the `AIProvider` interface. `FOCUSFLOW_AI_PROVIDER=disabled` is the safe default; enabling `ollama` is an explicit local setup choice.

The default model is `qwen2.5:3b` as a modest local demonstration option, but model availability, speed, extraction quality, and hardware needs vary. The model is not trained or calibrated by FocusFlow. Provider output is validated again with Pydantic, returned only as editable suggestions, and never persisted by extraction. Timeout, connection, status, and invalid-output failures become generic API errors while manual task management remains available.

Ollama structured output accepts the Pydantic JSON schema in the `/api/chat` `format` field. Notes are sent only to the configured Ollama base URL. A non-local URL changes the privacy boundary and must be treated as a third party selected by the operator.

### D011 — Greedy deterministic scheduling with explicit confirmation

Use a pure greedy scheduling service with no LLM dependency. It sorts dated work by overdue status and earliest deadline, uses priority and stable task fields as tie-breakers, then schedules undated work by priority and stable fields. Each task is placed in the earliest complete slot that satisfies weekday, working-hours, 15-minute break, capacity, and deadline constraints. Tasks are not split. This is simple to explain and test within the MVP, but it does not search every possible arrangement or claim optimality.

Planning uses IANA timezone identifiers and converts persisted/API timestamps to UTC. The `tzdata` package supplies IANA data on Windows where the standard library has no system database. Defaults are Monday–Friday, 09:00–17:00, 480 minutes, and UTC; GET exposes them without silently creating a record.

Preview is deliberately stateless. It returns a short-lived HMAC-signed token containing a unique confirmation key and hashes of the user-bound proposed slots. Confirmation accepts removals but rejects invented or repositioned slots, then independently revalidates current ownership, task state, exact estimates, preferences, dates, capacity, deadlines, overlap, and breaks. One transaction saves a `CONFIRMED` schedule and its items. The embedded unique key supplies idempotency for repeated or concurrent submissions. Production requires a separately configured signing secret; development uses an ephemeral process secret, so unconfirmed previews intentionally expire on restart.

Local wall-clock boundaries are round-tripped through UTC. Nonexistent daylight-saving times are rejected for that day, while ambiguous fall-back values use `fold=0` consistently. This preserves deterministic behavior without silently shifting the configured working time.

### D012 — Local authentication abuse throttling

Apply a bounded in-memory limiter to registration and login attempts by client address, with login also keyed by normalized email. This protects the Argon2 verification path and limits basic password guessing without adding Redis or other infrastructure. It resets on restart, assumes a directly connected client rather than a trusted reverse-proxy header, and remains a local-MVP control rather than a production distributed limiter.

## Open decisions for implementation

- Planning granularity: daily ordered blocks are the baseline; exact clock times should be added only if the demonstration requires them.
