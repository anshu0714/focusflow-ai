# Project Definition

## Vision

FocusFlow AI helps a person move from an anxious, unstructured list of obligations to a plan they understand, control, and can realistically complete.

## Problem

Students and working professionals often capture tasks as scattered notes. They must manually identify actions, infer priorities, estimate effort, reconcile deadlines, and fit work into limited time. Existing chat-style assistance can generate plausible advice without producing validated, editable, user-owned planning data.

## Target audience

- Students balancing classes, assignments, exams, and personal commitments.
- Working professionals planning individual work under deadlines and capacity limits.
- The initial demonstrator is a single-user-at-a-time web experience with private accounts and per-user data isolation.

## Proposed solution

A responsive web application accepts natural-language notes, produces strictly validated task suggestions, lets the user edit and explicitly approve them, then uses a deterministic algorithm to propose a feasible daily or weekly schedule. The user remains in control of every persisted task and final schedule.

## Core workflows

1. Register, sign in, and manage an authenticated session.
2. Create, view, update, complete, and delete owned tasks.
3. Submit notes for AI-assisted extraction of titles, deadlines, priorities, duration estimates, and short rationales.
4. Review, edit, accept, or reject each suggestion before persistence.
5. Configure planning days and per-day capacity.
6. Generate, inspect, and edit a schedule proposal with conflict explanations.
7. Explicitly confirm and save the schedule.
8. Record completion and view simple progress indicators.

## Product principles

- User approval precedes persistence.
- Feasibility rules are deterministic and testable.
- AI recommendations are explainable suggestions, not authority.
- Privacy and per-user ownership are server-enforced.
- The MVP favors clarity, reliability, and demonstration value over feature breadth.
- Provider-specific AI code stays behind a replaceable interface.

## MVP success criteria

- A new user can complete the primary journey without manual database changes.
- AI extraction returns valid suggestions or a useful fallback when unavailable.
- No suggestion is saved before explicit acceptance.
- Schedule proposals never silently exceed configured capacity.
- All persisted resources are isolated by authenticated user.
- The application can be demonstrated locally with SQLite and documented setup steps.
- Critical backend rules and primary frontend workflows have automated tests.

## Non-goals

Calendar integrations, collaboration, notifications, payments, voice, native mobile apps, complex analytics, autonomous task execution, custom-model training, vector search, microservices, Kubernetes, and production-scale infrastructure are outside this MVP.
