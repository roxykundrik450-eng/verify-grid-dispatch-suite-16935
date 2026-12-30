# Solutions

Two independent implementations of the schema v2 evolution ship with
the package, and the behavior suite must pass on both.

1. `reference.patch` is the need-driven planner: discharge when a hard
   cap leaves load uncovered, charge from solar surplus, pre-charge
   ahead of the demand-response window, pace carbon spend, and record
   explicit curtailment naming the binding limit. Its checker walks
   the rows once, settlement recomputes lines and seals an audit
   entry, and replay validates the migrated state directly.
2. `alt_impl.patch` is a price-quantile planner with backward ceiling
   propagation and suffix demand-response need tables. Its ingestion
   is table-driven, its checker is a rule registry, settlement posts
   to a running ledger with a checksum chain, and replay runs an
   explicit migration chain. It reaches the same contract by a
   different architecture, which keeps the tests honest about
   behavior rather than about one implementation.

Apply either patch from the repository root:

    bash solution/solve.sh
    ALT=1 bash solution/solve.sh
    bash solution/solve.sh /path/to/workspace
    ALT=1 bash solution/solve.sh /path/to/workspace

`apply_patch.py` is a pure standard library unified diff applier, so
the slim grading image needs no version control or patch binaries.
Then run `python3 -m unittest discover -s tests -v`.
