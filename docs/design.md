# Design notes

## Why the constraints interact

Each rule is easy alone. The difficulty is that they bind at the same
intervals. The demand-response window sits on the evening peak, so the
battery must arrive at interval 72 with enough charge above the
reserve floor to cover the gap between net load and the window cap,
while the ramp limit forces grid import to start falling before the
window opens. The carbon cap binds over the whole day, so spending
the budget early cliff-edges grid import later and breaks the ramp
limit on the way down. Settlement then has to reconcile whatever the
planner did, in integer units, including curtailed and spilled
energy.

## Platform shape

The core pipeline sits inside a production shaped platform. Storage
tracks state of charge, reserve headroom, battery ramp and throughput
degradation. Feeder, demand-response and carbon modules own the three
import ceilings. The curtailment ledger names the binding limit for
every shortfall. Audit entries form a hash chain, the Postgres
adapter writes days, plans, settlements, checkpoints and audit rows
in transactions against the schema in `db/init/`, the plan cache
keys finished plans by forecast fingerprint in a real Redis server
when one is configured, and metrics report plan quality without
feeding back into planning. The service module wires every business
module into one dispatch flow and the HTTP module exposes it on a
TCP socket. Compose runs db, cache, api, solve and verify services
with healthchecks on an internal bridge network.

## Decisions

1. Integer units everywhere. Watt-hours, grams and milli-currency
   units with per-interval floor division. Floats would make
   settlement reconciliation approximate and the checker negotiable.
2. The checker is independent. It recomputes from the day and names
   violations with stable codes. Settlement refuses any plan the
   checker rejects, so the planner cannot grade its own homework.
3. Curtailment is explicit. Infeasible intervals record the curtailed
   watt-hours and the binding limit. A valid plan with named
   curtailment beats an invalid plan that pretends to serve load.
4. Carbon pacing. Both implementations cap per-interval carbon spend
   relative to the remaining budget and horizon, turning a tight cap
   into a smooth ramp-down. The sweep tests cover carbon caps from
   60000 to 205000 grams and load factors from 70 to 130 percent.
5. Ramp-down lookahead. The grid ceiling at each interval also
   respects later tighter caps plus ramp times distance, so the
   demand-response window is reachable without a ramp violation.
6. Replan is pure. It is a function of the day only, which makes
   idempotence a testable equality instead of a hope.
7. Schema upgrade is explicit. V1 days and checkpoints gain v2 fields
   with named defaults, and replay preserves settled money exactly.
8. Two architectures, one contract. The reference is need-driven with
   a single-pass checker; the alternative is price-quantile with
   backward ceiling propagation, a rule-registry checker, ledger
   settlement and migration-chain replay.
9. Patch application uses only the standard library. The slim grading
   image carries no version control or patch binaries, so
   `solution/apply_patch.py` parses and verifies unified diffs
   itself before writing.

## Failure modes the suite pins

Ignoring the demand-response cap, spending spinning reserve, ignoring
the carbon cap or its pacing, truncating settlement units,
suppressing curtailment records, returning a stale plan on replan,
accepting duplicate or boolean energy values, replaying a checkpoint
below the reserve floor, breaking the audit chain, expiring cache
entries early, writing plan rows to the wrong table, reversing a
forecast revision and accepting a tampered serialization envelope.
Each is covered by a test, most by a mutant, and the four most
tempting shortcuts by named negative controls.
