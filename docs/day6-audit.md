# Day 6 Regression and Security Audit

## Initial confirmed findings

- **P1 — Unbound schedule preview tokens:** confirmation accepted any UUID plus arbitrary constraint-valid owned slots. Fixed with signed, expiring, user/range/slot-bound tokens and subset-only confirmation.
- **P2 — Unsafe daylight-saving gaps:** direct `ZoneInfo` attachment allowed nonexistent local working times to shift on UTC round-trip. Fixed by validating boundaries through UTC and treating invalid days as unavailable; ambiguous times use deterministic `fold=0`.
- **P2 — No authentication throttling:** login and registration had no abuse limiter around Argon2 work. Fixed with per-client and per-identity in-memory limits.
- **P2 — Failed logout cleared only frontend state:** a rejected server logout still displayed the login screen while the session remained valid. Fixed by preserving authenticated UI and reporting the error unless logout succeeds or authentication is already invalid.

No P0 issue was found. Ownership-scoped task queries, preferences, schedule task reloads, CSRF validation, opaque session hashing, Argon2id password storage, strict AI validation, request size limits, parameterized SQLAlchemy queries, credentialed CORS allowlists, and secret-free provider configuration had no confirmed bypass.

## Remaining production risks

- **P3 — Process-local rate limits:** authentication and AI limiters reset on restart and do not coordinate across multiple workers. Acceptable for the documented single-process MCA demonstration; production requires a shared limiter.
- **P3 — Reverse-proxy client identity:** authentication throttling uses the direct peer address and intentionally does not trust forwarded headers. A production proxy deployment must establish a trusted proxy policy.
- **P3 — Ephemeral development signing secret:** previews become invalid after a development backend restart. Production must configure `FOCUSFLOW_PLANNING_TOKEN_SECRET` with at least 32 characters.
- **P3 — Schedule history after task deletion:** deleting a task cascades its confirmed schedule items. This preserves current task CRUD but does not provide immutable historical schedules.
- **P3 — Greedy scheduler:** output is deterministic and constraint-valid but may leave work unscheduled when a different global arrangement could fit.
- **P3 — Local AI model quality:** Ollama extraction depends on the selected model and hardware; provider confidence is not calibrated.

These are documented production limitations, not unresolved P0/P1/P2 defects in the local MVP workflow.
