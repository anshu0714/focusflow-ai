FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend/requirements.txt .
COPY evaluation/requirements-cp-sat.txt .
RUN pip install --no-cache-dir -r requirements.txt -r requirements-cp-sat.txt && useradd --system focusflow
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini .
COPY --from=frontend /build/dist ./frontend_dist
USER focusflow
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
