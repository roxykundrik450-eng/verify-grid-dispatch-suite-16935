# verify-grid-dispatch-suite

A Harbor task package for cross-module evolution in energy dispatch.
A day-ahead microgrid dispatcher plans 96 quarter-hour intervals. When
a demand-response event and a carbon cap arrive mid-horizon, the solver
must evolve ingestion, planner, checker, settlement and checkpoint
replay together: battery state of charge and spinning reserve, ramp
limits, feeder capacity, the demand-response cap and the carbon cap
all hold at once, settlement reconciles to the milli-unit, schema v1
checkpoints replay under v2, replanning is idempotent, and any
infeasible interval yields an explicit curtailment record instead of a
quietly invalid plan.

## Verify offline

    ./verify.sh

That runs `verification/run_all.sh`: empty submission must fail, the
reference and alternative implementations must pass, four cheating
controls must be rejected, the mutation suite must clear its kill
threshold, milestones and checkpoints must replay, the SPDX scan must
be clean, the model trial must show the same contrast, and
`sha256sum -c verification/SHA256SUMS` must verify. Add
`--write-logs` to refresh the recorded evidence.

Container path:

    docker compose build --no-cache
    docker compose run --rm solve

The solve image contains only the starter, fixture and instructions.
Tests, solutions, checkpoints and verification artifacts are excluded.

## Layout

1. `task.yaml`, `task.toml` and `instruction.md` define the Harbor task.
   `tests/test.sh` is the verifier entrypoint with binary reward.
2. `src/grid_dispatch/` is the starter workspace: ingest, planner,
   checker, settlement, replay, fixtures, integer units and a JSON
   command line interface (`python3 -m grid_dispatch plan|settle|check|replay`).
3. `environment/fixtures/` holds the seeded synthetic day.
4. `solution/` holds `solve.sh`, the reference patch and a distinct
   alternative implementation patch. Both must pass.
5. `tests/` holds the behavior suite and anti-cheating checks.
6. `milestones/` and `checkpoints/` hold the M1 to M4 plan, dependency
   graph, trace and per-milestone state snapshots.
7. `verification/` holds the runners, real logs, mutation report,
   milestone report, model trial record, anti-cheat audit, SPDX
   inventory and checksum manifest.
8. `PROVENANCE.md`, `SOURCES.md` and `LICENSE` carry origin and the
   MIT grant including AI training and evaluation use.

## Verified evidence

Recorded by `verification/run_all.sh --write-logs` in this sandbox:
baseline exit 1 with 39 of 64 tests failing, reference and
alternative exit 0 across all 64 tests, 4 of 4 negative
controls rejected, 40 of 40 mutants killed (100 percent), milestone
replay, SPDX scan and container contract check passing, manifest
verified over 77 files. The suite includes seeded sweeps over twenty
days, load factors, carbon caps, demand-response caps and forecast
revisions; see docs/design.md for why the constraints interact. Exact figures live in `verification/` logs and
reports; this paragraph is updated from the same run.
