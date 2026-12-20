"""FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.errors import register_error_handlers
from app.middleware import RequestSizeLimitMiddleware
from app.routers.auth import router as auth_router
from app.routers.ai import router as ai_router
from app.routers.tasks import router as tasks_router
from app.routers.planning import router as planning_router
from app.routers.pilot import router as pilot_router

app = FastAPI(title=settings.app_name)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.add_middleware(RequestSizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


register_error_handlers(app)
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(ai_router)
app.include_router(planning_router)
app.include_router(pilot_router)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return a small readiness response for local development."""

    return {"status": "ok", "service": "focusflow-api"}


# The Render image packages the frontend alongside the API.
frontend_dist = Path(__file__).resolve().parent.parent / "frontend_dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
