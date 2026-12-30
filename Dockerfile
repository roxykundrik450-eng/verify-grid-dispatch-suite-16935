FROM python:3.12.8-slim-bookworm

# Solve image only: dispatch workspace, database scripts, fixture and
# instructions. Grading material is never copied in. The runtime is
# pure standard library, so the build needs no package downloads
# beyond the pinned base image and runs fully offline.
WORKDIR /app
COPY src/ /app/src/
COPY db/ /app/db/
COPY environment/fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
COPY task.yaml /app/task.yaml
ENV PYTHONPATH=/app/src
CMD ["python3", "-m", "grid_dispatch", "plan", "/app/fixtures/day_seed_16935.json", "--totals-only"]
