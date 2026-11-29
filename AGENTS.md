# FocusFlow AI Repository Instructions

FocusFlow AI turns unstructured notes into user-reviewed tasks and a feasible schedule. Keep the MVP demonstrable within the seven-day roadmap.

## Working rules

- Before significant changes, read the relevant sections of `PROJECT.md`, `MVP_SCOPE.md`, `ARCHITECTURE.md`, `docs/business-rules.md`, and the applicable contracts.
- Inspect existing code and tests before editing. Follow the documented architecture, reuse existing functionality, and implement one scoped task at a time.
- Prefer the simplest maintainable solution. Do not overengineer, add speculative features, or perform unrelated refactors.
- Validate every external input. Enforce authentication, authorization, and per-user resource ownership on the server.
- Never expose or commit secrets. Treat prompts and all AI output as untrusted input and validate structured AI output before use.
- Never persist AI-generated task suggestions until the user explicitly accepts them.
- A proposed schedule must respect availability, daily capacity, deadlines where feasible, and task duration. Explain conflicts instead of silently exceeding constraints.
- Frontend work must cover loading, empty, error, and success states and remain responsive from mobile through desktop.
- Run relevant tests after implementation and report the commands and actual results. Never claim an unexecuted test passed.
- Never commit, push, reset, discard, or overwrite user changes without explicit permission.
- Ask before destructive database operations or breaking API changes.

## Definition of Done

A scoped task is done when its documented acceptance criteria are met; affected contracts and documentation are updated; security, ownership, validation, accessibility, and responsive states are addressed; relevant tests have been executed with results reported; and no unrelated changes or out-of-scope features were introduced.
