# Basic validation and security audit

Scope: authentication and sessions, tasks, timer feedback, AI extraction, planning, Pilot exports, browser requests and deployment configuration. The live professor account is independent of these local changes.

## Findings and remediation

| Severity | Finding | Remediation |
| --- | --- | --- |
| High | Public AI endpoint requires authentication but previously accepted obvious nonsense, and account-level throttling alone allowed multiple accounts to consume the shared Gemini quota. | Validate notes before invoking the provider; add a configurable process-wide 24-hour Gemini request budget (20 by default), preserve per-user throttling, and cap Gemini output tokens. Allow an empty suggestion list when there are no tasks. |
| High | PATCH accepted explicit null for required task estimate, priority and status, potentially causing database integrity errors. | Reject explicit null on these fields with 422; tighten numeric input types. |
| Medium | Planning preview read all unfinished tasks even though confirmation accepts at most 100 slots. Extreme start dates could overflow the default horizon. | Bound the preview query and return a clear error above 100 unfinished tasks; validate supported date years. |
| Medium | Auth UI lacked server-aligned length attributes and task/AI forms accepted obvious placeholder text. | Add shared client checks, authoritative server text checks, auth field limits and clearer validation messages. |
| Medium | Auth and AI limiter dictionaries retained expired keys indefinitely. | Remove expired keys and synchronize AI budget updates. |
| Medium | API responses did not consistently prevent caching; browser responses lacked basic anti-framing and MIME sniffing headers. | Apply no-store to API responses, deny framing, nosniff, and a referrer policy. |
| Medium | Registration remains enabled on the public demo by default. | Existing registration setting can be disabled in Render after accounts are created. This is an operator choice because it prevents all new signups. |
| Medium | Free AI budget and auth throttling are process-local and reset on restart. | Current single-instance limiter constrains normal demo traffic; a durable shared counter would be needed for stronger guarantees across restarts or workers. |
| Low | Pilot intentionally excludes manual or corrected duration entries; it validates participant IDs, ownership, task state and snapshot ordering. | Retain existing rules. No new issue confirmed. |

Existing safeguards verified by code inspection: Argon2id password hashing, opaque hashed sessions, server-side resource ownership, CSRF checks, production Secure cookies, explicit CORS, bounded request bodies, parameterized SQL, signed scheduling previews, strict AI output validation and approval before persistence.

The local text heuristics cover obvious keyboard mashes, repeated strings, symbol-only input and common non-task placeholders. They cannot determine whether every possible natural-language note is meaningful. Do not treat them as semantic classification. Existing users and saved tasks can still be read; validation applies to new or edited fields. Gemini can still return no tasks for a legitimate but non-actionable note.
