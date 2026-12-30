# Environment

The solve environment is the root `Dockerfile` on the pinned
`python:3.12.8-slim-bookworm` base image, built by
`docker-compose.yml` as the `solve` service. Compose also runs
`postgres:16-alpine` and `redis:7.2-alpine` with healthchecks on an
internal network with no published ports; the solve service waits for
both to report healthy. Postgres initializes from the schema, seed
and view scripts mounted from `db/init/`.

The solve image contains the dispatch workspace, database scripts,
the seeded fixture and the task instructions. Tests, solutions,
checkpoints, milestones and verification artifacts are excluded by
both the Dockerfile copy list and `.dockerignore`, so a solver inside
the image cannot read the grading material.

Runtime is pure Python standard library. The seeded fixture in
`fixtures/day_seed_16935.json` is generated locally by
`src/grid_dispatch/fixtures.py`; regeneration steps are in
`SOURCES.md`. Resource caps are 2 vCPU and 4 GB RAM for the solve
service, with smaller caps on the database and cache services.
