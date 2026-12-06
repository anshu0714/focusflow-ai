# Seven-Day Implementation Roadmap

The AI/ML upgrade continues in [the six-week upgrade roadmap](docs/ai-ml-upgrade-roadmap.md).

Each task is independently verifiable and should be completed before starting a dependent task.

## Day 1 — Project foundation

Status: completed and regression-tested through Day 7.

- Initialize Git and confirm repository instructions are discovered.
- Scaffold FastAPI and React/Vite/TypeScript applications without feature code.
- Configure formatting, linting, environment examples, and local run commands.
- Add health endpoint and frontend shell; verify both start locally.
- Establish backend and frontend test runners with one meaningful smoke test each.

## Day 2 — Database and authentication

Status: completed and regression-tested through Day 7.

- Configure SQLite, foreign keys, SQLAlchemy session lifecycle, and initial migrations.
- Implement the user model and secure password hashing.
- Implement registration, login, logout, and current-user endpoints.
- Protect a sample route and verify unauthenticated rejection.
- Test duplicate registration, invalid credentials, session expiry, and user isolation.

## Day 3 — Task management and dashboard

Status: completed. The current implementation includes the task migration, ownership-scoped API, authenticated responsive dashboard, frontend API integration, and backend/frontend automated coverage.

- Implement task schema, migration, repository queries, and ownership-scoped CRUD.
- Implement task API validation, filtering needed by the MVP, and error behavior.
- Build task list, create/edit form, completion control, and dashboard summary.
- Cover loading, empty, validation, server-error, and success states.
- Test CRUD, IDOR resistance, validation boundaries, and primary UI interactions.

## Day 4 — AI task extraction

Status: completed. The implementation includes the optional local Ollama adapter, strict provider-output validation, authenticated rate-limited extraction, editable frontend review, and explicit per-suggestion acceptance through task creation.

- Define provider interface, configuration, strict suggestion schemas, and limits.
- Implement one configurable provider adapter and a provider-unavailable fallback.
- Implement extraction endpoint without direct task persistence.
- Build suggestion review with edit, accept, reject, and clear AI labels.
- Test malformed output, prompt-like input, provider failure, and approval-gated persistence.

## Day 5 — Scheduling engine

Status: completed. The implementation includes owned planning preferences, deterministic continuous-block scheduling, transient preview, editable slot removal, server-revalidated transactional confirmation, and responsive frontend review.

- Finalize scheduling inputs, stable ordering, capacity, deadline, and split rules.
- Implement the scheduler as deterministic domain logic with no LLM dependency.
- Implement proposal endpoint, conflict explanations, confirmation validation, and persistence.
- Build availability form, schedule preview/editor, conflict display, and confirmation.
- Test deterministic output, exact capacity, overflow, impossible deadlines, and edited proposals.

## Day 6 — Integration, regression, and security

Status: completed. The full isolated user journey, regression audit, security audit, scheduling-integrity review, fresh migration, dependency checks, frontend checks, and targeted remediation were executed. Signed user-bound previews, DST-safe scheduling boundaries, authentication throttling, and logout-state handling were verified.

- Run the complete primary journey against a fresh database.
- Resolve API-contract and frontend/backend integration mismatches.
- Run backend and frontend test suites plus targeted edge cases.
- Run independent regression and security audits; triage every finding by severity.
- Fix all P0/P1 issues and record justified deferrals for lower-severity findings.

## Day 7 — Final verification and MCA demonstration

Status: completed. Submission documentation, reproducible setup instructions, demonstration guidance, focused usability corrections, 79 backend tests, 14 frontend tests, lint, production build, dependency validation, and isolated fresh-migration/schema-drift verification all passed.

- Verify setup from a clean checkout using documented commands.
- Prepare realistic demo data through normal UI flows.
- Rehearse registration, extraction, approval, scheduling, confirmation, and completion.
- Capture architecture, AI/ML rationale, limitations, and deterministic scheduling explanation.
- Run final tests and security checks, record actual results, and freeze MVP scope.
