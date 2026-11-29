# MVP Scope

## Must-have

- Account registration, login, logout, and protected application routes.
- Server-enforced ownership for every user resource.
- Task CRUD with title, optional description and deadline, priority, estimated duration, and status.
- Natural-language note submission and validated AI task suggestions.
- Per-suggestion edit, accept, and reject controls; only accepted suggestions become tasks.
- Configurable planning horizon, available days, and daily capacity.
- Deterministic schedule generation with capacity enforcement and conflict explanations.
- Editable schedule preview followed by explicit confirmation and persistence.
- Task completion tracking and a small dashboard summary.
- Responsive, accessible loading, empty, error, and success states.
- Provider-unavailable fallback that preserves manual task creation and scheduling.

## Should-have

- Batch accept or reject after individual suggestions remain reviewable.
- Simple filters for status, priority, and due date.
- A concise explanation for priority, estimate, and schedule placement.
- Seed/demo guidance that uses normal application flows rather than hidden data mutation.

Should-have work starts only after all must-have acceptance criteria pass.

## Explicitly excluded

Google Calendar or other calendar sync, teams, sharing, notifications, payments, voice, native mobile apps, complex analytics, autonomous execution, vector databases, custom-model training, microservices, Kubernetes, and unnecessary deployment infrastructure.

## Acceptance criteria

- Unauthenticated requests to protected endpoints fail.
- A user cannot read or mutate another user's records, including by guessing identifiers.
- Invalid input and invalid AI output produce clear validation errors without partial persistence.
- Accepted suggestions produce ordinary tasks; rejected or unreviewed suggestions do not.
- Given identical tasks and availability, the scheduler produces the same proposal.
- No scheduled block exceeds the configured day or capacity; unschedulable work is reported.
- A proposal is not saved as confirmed until an explicit confirmation request succeeds.
- Primary workflows work at mobile and desktop widths with keyboard-accessible controls.
- Relevant automated tests pass and a local end-to-end demonstration follows the primary journey.

## Completion conditions

The MVP is complete when every must-have item and acceptance criterion is verified, setup and demo instructions are current, regression and security reviews have no unresolved P0/P1 findings, and the MCA demonstration can run locally without paid infrastructure. Should-have items and cosmetic polish cannot delay completion.
