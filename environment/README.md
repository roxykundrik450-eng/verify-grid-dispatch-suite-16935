# Environment

The solve environment is the root `Dockerfile` on the pinned
`python:3.12.8-slim-bookworm` base image. The build installs the
pinned pg8000 and redis drivers from `requirements.lock` and copies
only the starting source, the database init scripts, the fixtures
and the instructions. Grading material stays out of the image.

Compose runs five services on an internal bridge network with no
published ports. The db service is `postgres:16.4-alpine` seeded
from `db/init/`, the cache service is `redis:7.2-alpine`, the api
service serves HTTP on port 8080 inside the network, the solve
service mounts only the starting source and fixtures, and the verify
service waits for db, cache and api to report healthy before running
the full suite with live infrastructure required.

The seeded fixture in `fixtures/day_seed_16935.json` is generated
locally by `src/grid_dispatch/fixtures.py`; regeneration steps are in
`SOURCES.md`. Resource caps are 2 vCPU and 4 GB RAM for the solve
and verify services, with smaller caps on db, cache and api.
