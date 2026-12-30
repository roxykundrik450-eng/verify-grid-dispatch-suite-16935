FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY src/ /app/src/
COPY db/init/ /app/db/init/
COPY fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
CMD ["python3", "-m", "grid_dispatch", "plan", "/app/fixtures/day_seed_16935.json", "--totals-only"]
