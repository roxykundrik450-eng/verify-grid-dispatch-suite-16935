# verify-grid-dispatch-suite

A Harbor task package for cross-module evolution in energy dispatch.
A day-ahead microgrid dispatcher plans 96 quarter-hour intervals on a
production shaped platform: forecast ingestion, battery state with
reserve and degradation accounting, feeder and demand-response caps,
carbon pacing, a curtailment ledger, independent checking, milli-unit
settlement, checkpoint replay, a hash-chained audit trail, real
Postgres persistence through pg8000, a real Redis plan cache through
redis-py, an HTTP service on a TCP socket and operator metrics. When
a demand-response event and a carbon cap arrive mid-horizon, the
solver must evolve ingestion, planner, checker, settlement and
checkpoint replay together so every limit holds at once and any
infeasible interval yields an explicit curtailment record instead of
a quietly invalid plan.

## Verify offline

    ./verify.sh

That runs `verification/run_all.sh`: the empty submission must fail,
the reference and alternative implementations must pass, four
cheating controls must be rejected, the mutation suite must clear its
kill threshold, milestones and checkpoints must replay, the SPDX scan
must be clean, and `sha256sum -c verification/SHA256SUMS` must verify.
Add `--write-logs` to refresh the recorded evidence. Live
infrastructure tests skip offline because no server is configured.

## Verify live

    docker compose build
    docker compose run --rm verify

Compose runs db on postgres:16.4-alpine, cache on redis:7.2-alpine,
api serving HTTP inside the network, solve with only the starting
source and fixtures mounted, and verify waiting for db, cache and
api health before running the full suite with
REQUIRE_LIVE_INFRA=1. The live suite reads plan rows back from
Postgres, plan keys and TTLs back from Redis, and plans back over
real HTTP, rechecking reserve, ramp, demand-response and carbon
rules with arithmetic written in the test itself. All five services
sit on an internal bridge network and publish no ports. The database
initializes from the SQL scripts in `db/init/`. The solve image
installs the pinned drivers from `requirements.lock` and contains
only the dispatch workspace, database init scripts, fixtures and
instructions. Tests, solutions, checkpoints, audit and verification
artifacts are excluded from the image.

## Layout

1. `task.yaml`, `task.toml` and `instruction.md` define the Harbor
   task. `tests/test.sh` is the verifier entrypoint with binary
   reward.
2. `src/grid_dispatch/` is the dispatch platform: core pipeline
   modules plus config, forecast, storage, feeder, demand response,
   carbon, curtailment, audit, Postgres store, Redis cache, metrics,
   serialization, service wiring, HTTP service and a JSON command
   line interface. The service entry point calls every module.
3. `db/init/` holds the Postgres schema, seed and view scripts.
4. `fixtures/` holds the seeded synthetic day.
5. `solution/` holds `solve.sh`, a standard library patch applier,
   the reference patch and a distinct alternative implementation
   patch. Both must pass, with no argument or with a target path
   argument, and the alternative is selected with ALT=1.
6. `tests/` holds the behavior suite, platform module tests,
   anti-cheating checks and the live integration suite.
7. `milestones/` and `checkpoints/` hold the M1 to M4 plan,
   dependency graph and per-milestone snapshots, each checkpoint
   directory carrying executable verify scripts.
8. `verification/` holds the runners, real logs, mutation report,
   milestone report, anti-cheat audit, SPDX inventory rendering and
   checksum manifest.
9. `LICENSE_AND_PROVENANCE.md`, `spdx_inventory.json`, `SOURCES.md`
   and `LICENSE` carry origin, dependency licenses and the MIT grant
   including AI training and evaluation use.

## Verified evidence

Exact figures live in the `verification/` logs and reports, recorded
by `verification/run_all.sh --write-logs`: baseline failure count,
reference and alternative pass counts, negative control outcomes,
mutant kill rate, milestone replay, SPDX scan, container contract
check and the checksum manifest size. The suite includes seeded
sweeps over twenty days, load factors, carbon caps, demand-response
caps and forecast revisions; see docs/design.md for why the
constraints interact.
