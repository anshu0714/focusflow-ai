# FocusFlow AI — MCA Viva Questions and Answers

## 1. Why a modular monolith rather than microservices?

One developer, a short deadline, and modest scale favor one deployable FastAPI service. Modules still separate HTTP, authentication, AI, scheduling, and persistence without adding distributed failure modes.

## 2. What belongs to React and what belongs to FastAPI?

React manages forms, transient review state, responsive presentation, and feedback. FastAPI is authoritative for validation, identity, ownership, persistence, AI boundaries, and schedule confirmation.

## 3. Why TypeScript?

It catches mismatched API shapes and invalid UI state during development. Runtime security still belongs to server validation rather than frontend types.

## 4. Why SQLAlchemy 2.x?

It provides explicit mappings, parameterized queries, relationships, and transactions while keeping a later move from SQLite to PostgreSQL practical.

## 5. Why Alembic instead of `create_all()`?

Alembic records ordered schema revisions and reproduces them from an empty database. `create_all()` has no upgrade history or controlled evolution.

## 6. How are passwords protected?

Bounded passwords are hashed with Argon2id. Hashes are never returned, and login uses a generic invalid-credentials response to reduce account discovery.

## 7. Why opaque sessions instead of JWTs?

Server-side sessions allow immediate logout and expiry. A random raw token stays in an HttpOnly cookie while only its SHA-256 hash is stored in SQLite.

## 8. How does CSRF protection work?

For authenticated writes, the frontend copies the readable CSRF cookie into `X-CSRF-Token`; the backend checks it against the session. SameSite/Secure cookies and restricted CORS add defense in depth.

## 9. How is IDOR/BOLA prevented?

The backend derives identity from the session and includes that user in every owned-resource query. It never trusts a submitted user ID. Foreign resources are not exposed.

## 10. Why is this more than a chatbot?

AI creates strict, editable task suggestions. Normal APIs persist user-approved tasks, and deterministic code schedules them. The model is neither an authority nor an autonomous agent.

## 11. Why an Ollama provider abstraction?

Business logic depends on a small interface rather than provider-specific HTTP. Tests inject a mock, and a future provider can be substituted without rewriting validation and approval rules.

## 12. How is model output handled safely?

JSON is parsed into strict Pydantic schemas with enum, length, duration, and date constraints. Invalid responses fail safely; valid suggestions remain transient until individually accepted.

## 13. How is prompt injection limited?

The note is labeled untrusted and requested in a fixed schema. Crucially, the model has no tools, secrets, authorization, persistence, or final scheduling authority; limits and validation bound its effect.

## 14. Why not train a custom model?

No suitable labeled dataset or evaluation budget exists for this MVP. Local inference plus strict validation is more honest and demonstrable than unsupported training claims.

## 15. How does scheduling work?

Incomplete tasks are deterministically ordered by deadline category, due time, priority, creation time, and ID. Each full task is placed into the earliest slot satisfying hours, capacity, breaks, overlap, and deadline rules.

## 16. Is the schedule optimal?

No. It is reproducible and constraint-valid for documented greedy rules. Optimality would require a formal objective and a different verified algorithm.

## 17. Why IANA timezones?

Names such as `Asia/Kolkata` carry historical/DST rules unlike fixed offsets. Local planning boundaries are converted to UTC for storage and formatted back in the saved zone.

## 18. What happens at DST transitions?

Nonexistent spring-forward wall times make that day unavailable rather than silently moving it. Ambiguous fall-back times use a documented earlier occurrence; targeted tests cover both.

## 19. How is preview tampering prevented?

A short-lived HMAC token binds the user and exact proposal. The client may submit only an unchanged subset. Confirmation reloads current data, revalidates constraints, and writes all rows in one transaction.

## 20. What is the testing strategy?

Pytest/HTTPX cover backend units, APIs, migrations, authentication, ownership, AI failures, scheduler/DST, transactions, and an isolated journey. Vitest/Testing Library cover UI flows; lint, build, dependency, and migration checks supplement them.

## 21. What are the current limitations?

SQLite and process-local rate limits suit one machine; Ollama needs local setup; confidence is uncalibrated; tasks are not split; and no schedule-history UI, calendar integration, notifications, collaboration, or mobile app exists.

## 22. What would change for production?

After measuring usage: PostgreSQL, centralized throttling, hardened HTTPS/secret management, safe observability, load testing, a curated model-evaluation dataset, and richer schedule lifecycle controls.
