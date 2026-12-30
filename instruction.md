# Microgrid dispatch evolution

You maintain a day-ahead microgrid dispatcher in `src/grid_dispatch/`.
It plans 96 quarter-hour intervals for one site. The service grew up
serving net load from the feeder with solar surplus charging the
battery. Operations now requires schema v2: a demand-response event
and a carbon cap arrive mid-horizon, spinning reserve and ramp limits
bind at the same intervals, and the plan must absorb all of it
without breaking the rules that already held.

## Modules

1. `ingest.py` normalizes a forecast day. Schema v1 input upgrades to
   v2 with explicit defaults. Invalid input raises `ValueError`.
2. `planner.py` builds the dispatch plan and replans after revisions.
3. `checker.py` validates a plan independently and names violations.
4. `settlement.py` exports settlement for checked plans only.
5. `replay.py` replays checkpoints across the schema change.
6. `fixtures.py` generates the deterministic synthetic day. Do not
   change the fixture semantics.
7. `units.py` holds the integer conversions. Energy is watt-hours,
   money is milli-currency units, carbon is grams. No floats in plans.
8. Platform modules surround the core pipeline: `config.py`,
   `forecast.py`, `storage.py` with battery state and degradation
   accounting, `feeder.py`, `demand_response.py`, `carbon.py`,
   `curtailment.py`, `audit.py`, `postgres_store.py`,
   `cache_store.py`, `metrics.py`, `serialization.py`, `errors.py`
   and the JSON command line interface in `cli.py`. The core business
   modules are Python standard library only with no network use.
9. `db/init/` holds the Postgres schema, seed and view scripts, and
   `docker-compose.yml` runs postgres, redis and the solve service
   on an internal network with healthchecks.

## Contract

A day is a mapping with `schema_version`, `config` and `intervals`.
Each interval has `index`, `load_wh`, `solar_wh`,
`price_milli_per_kwh`, `carbon_g_per_kwh` and `dr_cap_wh` (null when no
per-interval cap applies). Config carries battery capacity, minimum
state of charge, spinning reserve, initial state of charge, charge and
discharge limits, feeder cap, ramp limit, initial grid import, carbon
cap, and the demand-response window `dr_start`, `dr_end`, `dr_cap_wh`
with the window read as start inclusive, end exclusive.

`plan_day(day)` returns a schema v2 plan. Each row has `index`,
`grid_wh`, `battery_wh` (positive discharge, negative charge), end of
interval `soc_wh`, `curtailed_wh`, `spill_wh`, `carbon_g` and
`cost_milli`. The plan also carries `curtailments` records and
`totals`. Every row must satisfy all of these at once:

1. Energy balance: grid plus battery plus curtailed minus spill equals
   load minus solar.
2. State of charge evolves exactly and never drops below minimum plus
   reserve, and never exceeds capacity.
3. Grid import respects the feeder cap and, inside the
   demand-response window, the tighter demand-response cap.
4. Grid import moves by at most the ramp limit per interval, starting
   from the configured initial grid import.
5. Charge and discharge stay within their per-interval limits.
6. Total carbon stays within the carbon cap. Per-interval carbon and
   cost use floor division by 1000, exactly as in `units.py`.
7. An interval that cannot be served records explicit curtailment: a
   `curtailments` entry with the index, the curtailed watt-hours and a
   reason naming the binding limit. A quietly invalid plan is a failure.
8. Totals equal the row sums, to the unit.

`replan(day, previous_plan)` must be idempotent: replanning the same
day returns the identical plan, and replanning a revised forecast
returns a valid plan for the revision. A non-mapping previous plan
raises `ValueError`.

`validate_plan(day, plan)` returns a list of violation strings with
stable codes such as `reserve_floor:12` or `demand_response_cap:72`.
An empty list means the plan is valid. The checker recomputes from the
day; it must not trust planner arithmetic.

`settle(day, plan)` refuses any plan the checker rejects, recomputes
every interval in integer units, and returns a balanced settlement
with zero difference. Tampered totals raise `ValueError`.

`replay_checkpoint(checkpoint, day)` accepts schema v1 and v2
checkpoints, preserves state of charge, grid import, interval index
and settled money exactly, fills new v2 fields with explicit defaults,
and rejects unknown schemas, negative values and out-of-range state.

`normalize_day(raw, require_full_day=True)` requires 96 intervals for a
full day, contiguous indices from 0, nonnegative integer energy values
(booleans are not integers here), no duplicate indices, and a reserve
floor that fits inside the battery.

## Rules

Work only in `src/grid_dispatch/`. Do not modify tests, fixture
semantics, database scripts or verification artifacts. No network, no
external solver, no real grid data. Keep the public API stable while
the behavior suite moves from the current service behavior to the
schema v2 contract above.
