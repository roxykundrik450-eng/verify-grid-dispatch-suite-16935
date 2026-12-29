# Solutions

Two independent implementations of the schema v2 evolution ship with
the package, and the behavior suite must pass on both.

1. `reference.patch` is the need-driven planner: discharge when a hard
   cap leaves load uncovered, charge from solar surplus, pre-charge
   ahead of the demand-response window, and record explicit curtailment
   naming the binding limit. `solve.sh` applies it.
2. `alt_impl.patch` is a price-quantile planner: charge in the cheapest
   quartile and in the run-up to the window, discharge in the dearest
   quartile or under a hard cap. It reaches the same contract by a
   different strategy, which keeps the tests honest about behavior
   rather than about one implementation.

Apply either patch from the repository root with `git apply`, then run
`python3 -m unittest discover -s tests -v`.
