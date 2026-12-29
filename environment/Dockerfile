FROM python:3.12.8-slim-bookworm

# Same solve image as the root Dockerfile; build context is the
# repository root so COPY paths resolve. Solve image only: starter workspace and instructions. Grading tests,
# solutions, checkpoints and verification artifacts are never copied in.
# The runtime is pure standard library, so the build needs no package
# downloads beyond the pinned base image and runs fully offline.
WORKDIR /app
COPY src/ /app/src/
COPY environment/fixtures/ /app/fixtures/
COPY instruction.md /app/instruction.md
COPY task.yaml /app/task.yaml
ENV PYTHONPATH=/app/src
CMD ["python3", "-c", "from grid_dispatch import generate_day, plan_day; print(plan_day(generate_day())['totals'])"]
