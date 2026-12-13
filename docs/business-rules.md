# Business Rules

## Accounts and ownership

- Email identity is unique after normalization.
- Normalize email by trimming surrounding whitespace and applying Unicode case folding after validation.
- Passwords are hashed with Argon2id; plaintext passwords are never stored or returned.
- Authentication uses a random opaque session token. Store only its SHA-256 digest and reject missing, unknown, or expired sessions.
- State-changing authenticated requests require a separate CSRF cookie and matching `X-CSRF-Token` whose digest matches the server-side session.
- Registration creates an authenticated session. Login failures use one generic response regardless of whether the email exists.
- Logout deletes the server-side session and clears both authentication cookies.
- Development permits non-Secure cookies for local HTTP. Production defaults to Secure cookies and must use explicit credentialed CORS origins.
- Every task, extraction, availability entry, proposal, and saved schedule belongs to one authenticated user.
- Authorization is server-side. Unknown and unowned resource IDs return the same not-found behavior.

## Tasks

- A task requires a trimmed 1–200 character title, an optional description of at most 2,000 characters, a duration from 1–1,440 minutes, and valid priority and status values.
- Task creation derives `user_id` from the authenticated session and assigns `MANUAL`; clients cannot set ownership, source, IDs, or timestamps.
- Every lookup and mutation filters by both task ID and authenticated user ID. Another user's task returns the same `404` as a missing task.
- Deadlines are optional; when present they inform ordering and conflicts but do not justify exceeding capacity.
- Due timestamps require an explicit timezone offset, are normalized to UTC by the API, and are displayed and grouped in the browser's local timezone. A task is overdue before local midnight, due today from local midnight to the next local midnight, and upcoming after that; undated active tasks are included as upcoming work.
- Task status may be `TODO`, `IN_PROGRESS`, or `COMPLETED`. A new completion records server UTC time. Reopening clears that timestamp and retains time entries. Legacy completed tasks may lack a timestamp.
- Deletion requires an explicit confirmation in the frontend.
- Duration-splitting policy is an open decision. Until decided, the scheduler must not split a task silently.

## Task timers

- One timer may run per account on an owned, incomplete task. Starting or stopping a timer leaves task status unchanged.
- The server records start and stop instants. The task total sums closed sessions and the interface also shows the running session's elapsed time. Reloading the page or signing out does not stop the timer.
- Completing a task stops its active session atomically. A task completed without tracking has no duration observation.
- Sessions measure elapsed time while the timer is running. Pause by stopping the timer before interruptions and start a new session when work resumes.
- A manual entry records a reported duration and its logging time. Corrections apply only to closed entries, preserve the original duration and timestamps, and replace the duration used in totals. Notes are optional and limited to 500 characters.

## AI suggestions and approval

- Note text, provider responses, rationales, and suggested fields are untrusted input.
- Provider output must match strict structured JSON and pass Pydantic validation before display.
- Suggestions may recommend priority and duration and must provide a short rationale.
- Notes must contain 1–5,000 trimmed characters. Extraction accepts no client-supplied user ID and is authenticated, CSRF-protected, request-size bounded, and rate-limited per authenticated user.
- A deadline is returned only when the note provides a clear date and time with an explicit timezone offset. Vague or uncertain dates remain `null` for user review.
- Provider confidence is optional, uncalibrated model output and must be presented only as an indicator, never as a guarantee.
- A suggestion is temporary review data. It becomes a normal task only after the authenticated user explicitly accepts it, with any edits revalidated.
- Rejecting or leaving a suggestion undecided never creates a task.
- Provider failure must preserve manual task creation and return an actionable error.
- Prompt content cannot change authorization, approval, persistence, or scheduling rules.
- Notes and raw provider responses are processed transiently and are not stored by FocusFlow. A remotely configured Ollama endpoint can still receive note content, so users must trust the configured host.
- The MVP limiter is held in process memory. It resets on restart and applies independently per backend worker; this is suitable only for the single-process local demonstration.

## Pilot

- Freeze training, then save the workload before starting any selected task, then freeze testing after all planned tasks have completed. A pilot uses only the signed-in account's data.
- Each artifact is immutable after its first successful save. Pilot capture does not create or confirm an application schedule.

## Scheduling

- The scheduler uses authenticated-user tasks and current validated planning preferences. Completed tasks are always excluded; TODO and IN_PROGRESS tasks use their full current estimate.
- Tasks are continuous blocks and never split across days or silently shortened. A 15-minute break is required between consecutive slots on the same day; breaks do not count toward work capacity but must fit within working hours.
- The default planning horizon is seven local calendar days beginning today in the configured timezone. Explicit inclusive ranges may contain 1–31 days.
- Tasks with deadlines are ordered first by overdue status and earliest UTC deadline, then HIGH/MEDIUM/LOW priority, creation time, and UUID. Undated tasks follow, ordered by priority, creation time, and UUID.
- An overdue task remains eligible for the earliest feasible slot and is explicitly marked overdue. A non-overdue task is never placed so that its block ends after its deadline.
- The same task appears at most once. Slots use only available weekdays, remain within the local working window, never overlap, and never exceed daily work capacity.
- Work that cannot fit remains unscheduled with a stable reason code and explanation. The deterministic heuristic produces a valid proposal; it does not claim mathematical optimality.
- Preview is transient and writes neither schedules nor task changes. Users may remove proposed slots before confirmation.
- Confirmation reloads owned tasks and current preferences, then validates the entire reviewed slot set on the server. Invalid ownership, completed tasks, changed duration, range, availability, capacity, deadline, overlap, or break rules reject the full transaction.
- Confirmation also requires a valid short-lived signed preview token bound to the authenticated user, date range, and exact proposed task/time slots. Users may submit a subset after removals but cannot invent or reposition slots.
- Only confirmed schedules and items are persisted. A unique confirmation key makes repeated or concurrent confirmation idempotent and database uniqueness prevents duplicate task entries.
- Nonexistent local working times during daylight-saving gaps make that day unavailable. Ambiguous fall-back times deterministically use the earlier `fold=0` occurrence; all final comparisons use UTC instants.

## Interface behavior

- All asynchronous workflows expose loading, empty, error, and success states.
- AI-generated content is clearly labeled as a suggestion.
- Destructive actions require an intentional user action and appropriate confirmation proportional to impact.
- Core workflows support keyboard use and mobile-to-desktop layouts.
