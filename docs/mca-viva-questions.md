# FocusFlow AI — MCA Viva Questions and Answers

## Five written practice answers

The portal supplies the actual questions. Adapt these answers to the wording shown there and use the measured results where relevant.

### 1. What problem did you investigate, and what did the project contribute?

Student notes often mix several actions with incomplete information about deadlines and effort. I built FocusFlow to convert notes into editable task suggestions and to schedule accepted tasks under explicit constraints. I then measured how accurately the model preserved the intended actions and scheduling fields, and compared three ordering policies under the same placement rules. This let me assess AI extraction and scheduling separately. The project’s contribution is a working prototype and a reproducible comparison of where each stage succeeds or fails.

### 2. What did the AI experiment show, and why is user review necessary?

I ran 28 synthetic notes through the local Qwen2.5 3B model. All responses matched the schema and contained the expected number of suggestions. Manual review matched 37 of 39 intended actions, but the model omitted all four explicit deadlines. A missing date is valid in the schema, so a format check cannot catch that omission by itself. The review interface lets the student repair the deadline, correct the duration or priority, or reject the suggestion before saving it. The experiment measured extraction errors. It did not measure how often students catch them.

### 3. How did you make the scheduling comparison fair?

FocusFlow, FIFO, and earliest-deadline-first used the same tasks, availability, capacity, breaks, and placement rules. I changed only how tasks were ordered. All 30 proposals passed validation and repeated identically. FocusFlow and earliest-deadline-first each placed two of four eligible dated tasks on time, compared with one for FIFO. Earliest-deadline-first placed 915 minutes of work, 30 more than FocusFlow. The ten scenarios illustrate ordering trade-offs under controlled inputs. They are too small to rank the methods for everyday student workloads.

### 4. How do you protect task and schedule data?

The server identifies the current user from an authenticated session and scopes task and schedule queries to that user. It checks a session-bound CSRF token for authenticated writes. Model output enters the interface as a temporary suggestion. Only explicit acceptance sends a task-creation request. The preview token binds the proposed slots to the user, and confirmation reloads the current tasks and preferences and rechecks the selected slots before saving a schedule.

### 5. What would you improve, and how would you evaluate it?

My first improvement would be to extract explicit timestamps using deterministic parsing alongside the language model. I would test whether the timestamp is attached to the right action, whether explicit deadlines are recovered, and how often the system incorrectly assigns a deadline to an ambiguous note. I would compare both approaches on the same fixtures, then repeat the evaluation on a larger held-out set with independent reviewers. The current study used one local model, 28 synthetic notes, ten scheduling scenarios, and one manual reviewer.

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
