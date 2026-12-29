# Model trial transcript

This records the isolated trial iterations honestly, including the
failures. The trial ran headless in disposable copies of the package
with no network. The solver side received only the task instruction
and the starter workspace; grading used the shipped behavior suite.

## Iteration 0: empty submission

The untouched schema v1 starter faced the suite first. It failed
because it ignores the demand-response window, never uses the
battery, has no reserve, ramp or carbon logic, trusts plan totals in
settlement and returns checkpoints unchanged. This is the contrast
the task is graded on, recorded in `baseline_fail.log`.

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
and forecast revision deltas in both directions.

## Final trial state

Empty submission fails, both evolutions pass the full suite, and the
measured timings and token estimates are in
`model_trial_log.jsonl` and `model_trial_report.md`. Token figures
are character based estimates of instruction and patch sizes, labeled
as estimates wherever they appear.
