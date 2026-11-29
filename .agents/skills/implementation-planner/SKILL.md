---
name: implementation-planner
description: Plan a scoped FocusFlow AI feature by inspecting the repository, identifying dependencies, acceptance criteria, tests, and risks while protecting MVP scope.
---

# Implementation Planner

Turn an approved requirement into a small, executable plan. Do not invent product behavior.

Read the relevant project, scope, architecture, contract, schema, business-rule, decision, and roadmap sections. Inspect the current implementation and tests before proposing changes. If a product decision materially changes behavior and is not documented, label it as an open decision rather than choosing silently.

Produce a plan that includes:

- the user-visible outcome and explicit boundaries;
- existing code paths and files likely affected;
- dependencies and ordering between small independently verifiable tasks;
- per-task acceptance criteria and concrete verification;
- API, schema, migration, ownership, AI-validation, and UI-state implications where applicable;
- test scenarios covering the primary path, authorization, invalid input, failures, and relevant boundaries;
- risks, assumptions, and open decisions;
- items explicitly deferred to protect the MVP.

Prefer the smallest vertical slice that can be demonstrated. Avoid speculative abstractions, infrastructure, refactors, and should-have work until must-have behavior passes.
