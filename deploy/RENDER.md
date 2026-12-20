# Deploy FocusFlow on free Render, Neon and Gemini

The Docker web service serves the React build and FastAPI on one HTTPS origin. Neon stores accounts, tasks, timer entries and plans across restarts. Local SQLite and Ollama remain supported. The image also installs the existing optional CP-SAT dependency.

1. In Neon, create a Free project, choose a nearby region, and copy the connection string from Connect (direct connection recommended; keep SSL enabled). Use a new database for the review deployment.
2. In Google AI Studio (https://aistudio.google.com/apikey), create an API key on a free-tier project. Check that the selected Gemini model is available on its free tier. Do not enable billing. Keep the key and database URL private.
3. Commit and push the reviewed deployment changes to GitHub. Never include local .env files, databases, or Word reports.
4. On Render, choose New > Blueprint, connect the GitHub repository, select the branch containing render.yaml, and enter FOCUSFLOW_DATABASE_URL and FOCUSFLOW_GEMINI_API_KEY when prompted. The blueprint creates a Free Docker web service and a generated planning secret. Set FOCUSFLOW_GEMINI_MODEL to an available free-tier model if necessary.
5. Wait for the build and migration logs to complete. Open the assigned HTTPS URL and /api/health. Register your reviewer account using fictional data; share the credentials privately with your professor. Then set FOCUSFLOW_REGISTRATION_ENABLED=false in Render Environment and redeploy to disable open registration.
6. Sign in, create a task, start/stop its timer, try AI Notes with fictional text, review and accept suggestions, generate a schedule, and check the Pilot workspace. After a restart, verify your account and data persist. Cold starts may take about one minute. Free plans have quotas and no guaranteed availability.

The hosted Gemini provider sends notes to Google; use fictional or non-sensitive review notes. If AI quota is exhausted, manual task entry remains available. Keep the API key exclusively in Render's environment settings. The hosted demo uses a fresh database; local data is never copied automatically.

## Optional Groq fallback
Create an API key in a Groq free-tier account (https://console.groq.com/keys) and add FOCUSFLOW_GROQ_API_KEY as a secret in Render Environment. The default Groq model is openai/gpt-oss-20b; override using FOCUSFLOW_GROQ_MODEL if needed. Keep billing disabled. Notes may be sent to Groq if Gemini fails. Gemini retries once for connection/timeout/5xx errors, while quota or configuration errors skip straight to the fallback. The existing daily request budget also applies to actual attempts separately per provider. No key is required for deployments using Gemini alone.
