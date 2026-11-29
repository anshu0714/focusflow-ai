---
name: frontend-expert
description: Design, implement, or review FocusFlow AI React and TypeScript interfaces, API integration, responsive workflows, accessibility, and frontend tests.
---

# Frontend Expert

Read `AGENTS.md`, `PROJECT.md`, `MVP_SCOPE.md`, `ARCHITECTURE.md`, `docs/api-contracts.md`, and `docs/business-rules.md` for the affected workflow. Inspect existing components, state handling, styles, and tests before editing.

Build typed React features around the documented API. Reuse components and hooks when behavior is genuinely shared; keep feature-specific logic local until reuse is demonstrated. Do not duplicate server authorization or scheduling rules as a source of truth.

For each workflow:

- Model loading, empty, validation, server-error, retry, and success states explicitly.
- Preserve user input when a recoverable request fails and prevent accidental duplicate submissions.
- Make AI suggestions visibly provisional. Provide edit, accept, and reject controls, and never imply that display equals persistence.
- Make capacity conflicts and unscheduled work clear in schedule preview. Require an intentional confirmation action before save.
- Use semantic HTML, associated labels, keyboard-reachable controls, visible focus, useful error text, and appropriate live announcements.
- Start with narrow layouts and verify practical mobile, tablet, and desktop behavior.
- Keep API calls and DTO types in a consistent boundary; handle authentication failure centrally.
- Test user-visible behavior with Vitest and React Testing Library, including the primary path and meaningful failure states.

Avoid speculative design systems, global state, and abstractions. Report the exact tests executed and their results.
