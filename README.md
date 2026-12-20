# FocusFlow AI

For a cloud-hosted reviewer demo with AI Notes, see [the deployment guide](deploy/README.md).

**Turn scattered thoughts into an achievable plan.**

FocusFlow AI is an MCA AI & ML minor project for converting natural-language notes into user-reviewed tasks and a feasible weekly plan. The completed MVP includes secure session authentication, ownership-scoped task management, optional local AI extraction, and a deterministic schedule saved only after explicit confirmation.

See `docs/submission-overview.md` for an evaluator-oriented explanation and `docs/demo-guide.md` for the presentation sequence.

The [AI/ML upgrade roadmap](docs/ai-ml-upgrade-roadmap.md) tracks the work after the MVP. Task timers require `python -m alembic upgrade head` from `backend/` before starting the API. Start and stop the timer on a task card to record multiple sessions. Completing the task stops its timer automatically.

## Prerequisites

- Windows PowerShell 5.1 or PowerShell 7
- Git 2.37+
- Python 3.11+ (verified with Python 3.13)
- Node.js 22 LTS+ and npm 11+
- Ollama only for a live AI-extraction demonstration

## Clean local setup on Windows

Run these commands from the root of your local FocusFlow clone. Open the frontend terminal at the clone root as well.

### Backend

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If activation is blocked, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and retry. The API is at `http://127.0.0.1:8000`, health at `/api/health`, and OpenAPI UI at `/docs`.

The default database is `backend/focusflow.db`. Alembic owns schema changes; do not replace `python -m alembic upgrade head` with `create_all()`.

### Frontend

Open a second PowerShell terminal:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to port 8000, keeping cookies same-site. Do not set `VITE_API_URL` for this standard setup.

## Optional local AI setup

Manual tasks and scheduling work without AI. For local extraction:

```powershell
winget install --id Ollama.Ollama -e
ollama pull qwen2.5:3b
ollama serve
```

Set these values in `backend/.env`, then restart the backend:

```dotenv
FOCUSFLOW_AI_PROVIDER=ollama
FOCUSFLOW_OLLAMA_BASE_URL=http://127.0.0.1:11434
FOCUSFLOW_OLLAMA_MODEL=qwen2.5:3b
```

If Ollama is disabled, stopped, times out, or returns invalid data, extraction shows an unavailable/error state. It saves nothing and does not interrupt authentication, manual tasks, or scheduling. The demo guide contains a no-Ollama fallback.

## Environment configuration

`backend/.env.example` documents all defaults. Never commit `.env` or credentials.

- `FOCUSFLOW_DATABASE_URL`: SQLAlchemy URL; default `sqlite:///./focusflow.db`.
- `FOCUSFLOW_ENV`: `development`, `test`, or `production`.
- `FOCUSFLOW_CORS_ORIGINS`: comma-separated allowed browser origins.
- `FOCUSFLOW_SESSION_LIFETIME_SECONDS`: server-side session lifetime.
- `FOCUSFLOW_COOKIE_SECURE` and `FOCUSFLOW_COOKIE_SAMESITE`: environment-aware cookie policy.
- `FOCUSFLOW_MAX_REQUEST_BODY_BYTES`: global request-body ceiling.
- `FOCUSFLOW_AUTH_RATE_LIMIT_ATTEMPTS` and `FOCUSFLOW_AUTH_RATE_LIMIT_WINDOW_SECONDS`: local auth throttling.
- `FOCUSFLOW_AI_PROVIDER`: `disabled` or `ollama`.
- `FOCUSFLOW_AI_TIMEOUT_SECONDS`, `FOCUSFLOW_AI_RATE_LIMIT_REQUESTS`, and `FOCUSFLOW_AI_RATE_LIMIT_WINDOW_SECONDS`: AI reliability/abuse limits.
- `FOCUSFLOW_OLLAMA_BASE_URL` and `FOCUSFLOW_OLLAMA_MODEL`: provider settings.
- `FOCUSFLOW_PLANNING_TOKEN_SECRET`: HMAC secret; production requires at least 32 characters.
- `FOCUSFLOW_PLANNING_TOKEN_LIFETIME_SECONDS`: signed preview lifetime.

Development may use an ephemeral planning secret. Production requires a stable private value so previews survive process restarts.

## Verification commands

From `backend/` with the virtual environment active:

```powershell
python -m pytest -q
python -m pip check
python -m alembic current
python -m alembic check
```

From `frontend/`:

```powershell
npm test
npm run lint
npm run build
```

Day 7 results are recorded in `docs/submission-overview.md`. Fresh migration verification uses a separate temporary SQLite URL and never alters the developer database.

## Implemented safeguards and behavior

- Authentication uses opaque tokens in an HttpOnly cookie; only token hashes are stored. Authenticated writes require the CSRF cookie value in `X-CSRF-Token`.
- Every task, preference, preview, and schedule is scoped to the authenticated user; client-supplied identity is not trusted.
- AI output is untrusted, strictly validated, editable, and persisted only when an individual suggestion is accepted.
- Scheduling uses the saved IANA timezone, continuous blocks, a seven-day default horizon, and 15-minute breaks. It is deterministic and constraint-valid, not mathematically optimal.
- Preview is transient and signed. Confirmation revalidates ownership, task state, times, capacity, overlaps, deadlines, and token binding in one transaction.

## Project references

- Product/scope: `PROJECT.md`, `MVP_SCOPE.md`
- Architecture/roadmap: `ARCHITECTURE.md`, `TASKS.md`
- Contracts/rules: `docs/api-contracts.md`, `docs/database-schema.md`, `docs/business-rules.md`
- Decisions/audit: `docs/decisions.md`, `docs/day6-audit.md`
- Submission/demo: `docs/submission-overview.md`, `docs/demo-guide.md`, `docs/mca-viva-questions.md`

Read `AGENTS.md` before significant changes. Docker, Redis, PostgreSQL, Celery, microservices, calendar integration, notifications, and native mobile apps are outside this MVP.

For free managed hosting, see [Render, Neon and Gemini deployment](deploy/RENDER.md).
