# verify-grid-dispatch-suite

A Harbor task package for cross-module evolution in energy dispatch.
A day-ahead microgrid dispatcher plans 96 quarter-hour intervals on a
production shaped platform: forecast ingestion, battery state with
reserve and degradation accounting, feeder and demand-response caps,
carbon pacing, a curtailment ledger, independent checking, milli-unit
settlement, checkpoint replay, a hash-chained audit trail, Postgres
persistence, a plan cache and operator metrics. When a
demand-response event and a carbon cap arrive mid-horizon, the solver
must evolve ingestion, planner, checker, settlement and checkpoint
replay together so every limit holds at once and any infeasible
interval yields an explicit curtailment record instead of a quietly
invalid plan.

## Verify offline

    ./verify.sh

That runs `verification/run_all.sh`: the empty submission must fail,
the reference and alternative implementations must pass, four
cheating controls must be rejected, the mutation suite must clear its
kill threshold, milestones and checkpoints must replay, the SPDX scan
must be clean, the isolated replay must show the same contrast, and
`sha256sum -c verification/SHA256SUMS` must verify. Add
`--write-logs` to refresh the recorded evidence.

Container path:

    docker compose build solve
    docker compose up solve

Compose runs postgres:16-alpine and redis:7.2-alpine with
healthchecks beside the solve service on an internal network. The
database initializes from the SQL scripts in `db/init/`. The solve
image contains only the dispatch workspace, database scripts, fixture
and instructions. Tests, solutions, checkpoints and verification
artifacts are excluded from the image.

## Layout

1. `task.yaml`, `task.toml` and `instruction.md` define the Harbor
   task. `tests/test.sh` is the verifier entrypoint with binary
   reward.
2. `src/grid_dispatch/` is the dispatch platform: core pipeline
   modules plus config, forecast, storage, feeder, demand response,
   carbon, curtailment, audit, Postgres adapter, cache, metrics,
   serialization and a JSON command line interface.
3. `db/init/` holds the Postgres schema, seed and view scripts.
4. `environment/fixtures/` holds the seeded synthetic day.
5. `solution/` holds `solve.sh`, a pure standard library patch
   applier, the reference patch and a distinct alternative
   implementation patch. Both must pass, with no argument or with a
   target path argument, and the alternative is selected with ALT=1.
6. `tests/` holds the behavior suite, platform module tests and
   anti-cheating checks.
7. `milestones/` and `checkpoints/` hold the M1 to M4 plan,
   dependency graph, trace and per-milestone snapshots, each
   checkpoint directory carrying its own executable verify script.
8. `verification/` holds the runners, real logs, mutation report,
   milestone report, isolated replay record, anti-cheat audit, SPDX
   inventory and checksum manifest.
9. `PROVENANCE.md`, `SOURCES.md` and `LICENSE` carry origin and the
   MIT grant including AI training and evaluation use.

## Verified evidence

Recorded by `verification/run_all.sh --write-logs` in this sandbox:
baseline exit 1 with 27 of 89 tests failing, reference and
alternative exit 0 across all 89 tests, 4 of 4 negative controls
rejected, 49 of 49 mutants killed (100 percent), milestone replay,
SPDX scan and container contract check passing, and the checksum
manifest verified over 100 files. The suite includes seeded sweeps over twenty
days, load factors, carbon caps, demand-response caps and forecast
revisions; see docs/design.md for why the constraints interact.
Exact figures live in the `verification/` logs and reports.
