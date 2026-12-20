FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system focusflow \
    && useradd --system --gid focusflow focusflow \
    && install -d -o focusflow -g focusflow /data
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
USER focusflow
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
