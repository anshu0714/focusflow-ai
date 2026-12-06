# FocusFlow AI — 5–7 Minute Demonstration

## Preparation

Start the backend and frontend, optionally start Ollama with `qwen2.5:3b`, and use a new demo email so existing data is untouched. Choose a planning week containing at least two enabled weekdays.

## Sequence

### 0:00–0:45 — Register

- Explain: “FocusFlow converts scattered notes into reviewed tasks and a constraint-valid plan. AI suggests; the user approves.”
- Register as `MCA Demo User` with `mca.demo@example.com` and a valid demo password.
- Expected: registration creates a server-side session and opens an empty dashboard.

### 0:45–1:35 — Manual task

- In **Tasks**, choose **New task**. Create `Prepare machine learning presentation`, description `Create slides and rehearse the explanation`, 90 minutes, High, due later in the planning week.
- Edit its description, then mark it In progress.
- Expected: feedback appears near the form; task and summary update. Explain that ownership comes from the server session, not a client user ID.

### 1:35–2:45 — AI review

Open **AI Notes** and submit:

> Submit the database assignment by Friday at 5 PM; allow 120 minutes and treat it as high priority. Also review FastAPI authentication for 45 minutes and draft the viva introduction for 30 minutes. The authentication review and viva draft do not have confirmed deadlines.

- Expected: loading then multiple editable cards; only the explicit assignment deadline is confirmed.
- Use the pencil to edit one suggestion. Select the assignment and authentication review, then click **Create selected (2)**. Use the trash icon to reject the viva introduction.
- Expected: selected suggestions use normal task creation, while the rejected suggestion is marked as rejected and never persisted.
- Mention strict Pydantic validation and controlled provider failures.

### 2:45–4:15 — Plan

- Open **Schedule**. Select weekdays within the range; set 09:00–17:00, 240-minute capacity, `Asia/Kolkata`; save.
- Generate a seven-day proposal.
- Expected: the scheduled task list and weekly timeline show the same non-overlapping blocks, within working hours and capacity with 15-minute breaks. Conflicts appear with unscheduled reasons, and overdue work is labeled.

### 4:15–5:10 — Modify and confirm

- Remove one proposed slot. Expected: it leaves the proposal; nothing is yet persisted.
- Confirm the remainder. Expected: success reports the saved item count.
- Explain that signed preview data permits removal but prevents invented/repositioned slots; confirmation revalidates current ownership, state, hours, capacity, breaks, overlap, and deadlines in one transaction.

### 5:10–5:45 — Progress and logout

- Return to **Tasks**, complete a task and show the updated count. Log out, then log back in.
- Expected: logout invalidates the old session; persisted personal data returns after a new login.

### 5:45–6:30 — Architecture summary

- React/TypeScript renders the review UI; FastAPI/Pydantic owns validation/security.
- SQLAlchemy plus Alembic provides reproducible SQLite persistence.
- Opaque sessions, CSRF, and owner-scoped queries protect data.
- Ollama is replaceable and advisory; deterministic code owns time slots.
- Signed previews and transactional confirmation protect integrity.

## If Ollama is unavailable

Show the controlled unavailable/error state and explain intentional failure isolation. Continue by manually creating: `Submit database assignment` (120, High, due this week), `Review FastAPI authentication` (45, Medium), and `Draft viva introduction` (30, Medium). Then demonstrate planning normally. The mock-provider automated tests prove multiple extraction, invalid-output rejection, timeout handling, approval gating, and rate limiting without a live model.

## Cautions

- Use no real password or sensitive note.
- Call the schedule deterministic and constraint-valid, never optimal.
- Do not imply rejected suggestions or raw notes are stored.
- If a due date is already past, present it as the intentional overdue example.
