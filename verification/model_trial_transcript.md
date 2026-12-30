# Isolated replay transcript

This records the isolated replay iterations honestly, including the
failures. The replay ran headless in disposable copies of the package
with no network. The solver side received only the task instruction
and the dispatch workspace; grading used the shipped behavior,
platform and anti-cheating suites.

## Iteration 0: empty submission

The untouched workspace faced the suite first. The platform modules,
fixture, solar charging, feeder curtailment records and the partial
checker pass, while the schema v2 behaviors fail: ingestion does not
upgrade or validate strictly, the planner ignores the
demand-response window, reserve floor, ramp limit and carbon cap,
the checker does not name those violations, settlement trusts plan
totals, and checkpoint replay does not migrate or validate state.
That gradient is the contrast the task is graded on, recorded in
`baseline_fail.log`.

## Iteration 1: first evolutions

The need-driven reference and the price-quantile alternative were
implemented against the contract. The first full run exposed real
defects, not cosmetic ones. Two test fixtures had wrong hand-computed
settlement arithmetic, which the checker caught as cost value
violations. The alternative planner broke the ramp limit under a
tight carbon cap because it spent the carbon budget early and then
cliff-edged grid import, and it curtailed energy after the
demand-response window because it discharged down to the reserve
floor during dear-price intervals and left nothing to cover the
following ramp gap.

## Iteration 2: fixes

The fixture arithmetic was corrected to the integer contract. The
alternative gained carbon pacing at twice the fair share for the
remaining horizon and a buffer above the reserve floor for
price-driven discharge. A later sweep then showed the reference had
the same carbon cliff under extreme caps and load factors, so it
gained the same pacing discipline in its own need-driven form, and
the sweep tests were added to the suite so the envelope stays
pinned: twenty seeds, load factors 70 to 130 percent, carbon caps
60000 to 205000 grams, demand-response caps 2500 to 6000 watt-hours
and forecast revision deltas in both directions. The platform
expansion then moved the shared ceilings, ledger, audit, cache and
persistence into their own modules with their own tests and mutants,
and patch application moved to a pure standard library applier so
the slim grading image needs no extra binaries.

## Final replay state

Empty submission fails on the v2 behaviors, both evolutions pass the
full suite, and the measured timings and token estimates are in
`model_trial_log.jsonl` and `model_trial_report.md`. Token figures
are character based estimates of instruction and patch sizes, labeled
as estimates wherever they appear.
