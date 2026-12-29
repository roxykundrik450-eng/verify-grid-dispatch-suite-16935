# Examples

1. `checkpoint_v1.json` is a schema v1 checkpoint taken at the start of
   the demand-response window. Replay it under schema v2 with
   `PYTHONPATH=src python3 -m grid_dispatch replay examples/checkpoint_v1.json environment/fixtures/day_seed_16935.json`.
2. `forecast_revision.json` describes an evening load revision for the
   idempotent replan behavior. The sweep tests apply revisions in both
   directions and assert validity plus idempotence.
3. Plan the seeded day with
   `PYTHONPATH=src python3 -m grid_dispatch plan environment/fixtures/day_seed_16935.json --totals-only`.
