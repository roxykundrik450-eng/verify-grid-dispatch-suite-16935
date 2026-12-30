# Milestone plan

Total estimate 52 hours across four checkpoints. Each checkpoint
directory carries an executable `verify.py` and a `verify.sh`
wrapper that preserves the exit status and writes nothing into the
tree.

1. M1, 12 hours: fixture generator, dispatch platform modules and
   constraint checker. Checkpoint `checkpoints/m1` holds a schema v1
   state snapshot that must keep replaying after the evolution.
2. M2, 16 hours: schema v2 evolution. Ingestion upgrades v1 days, the
   planner absorbs the demand-response window and carbon cap, replan
   becomes idempotent. Checkpoint `checkpoints/m2`.
3. M3, 14 hours: settlement reconciliation in integer units, v1
   checkpoint replay under v2, and the full behavior and platform
   suites with oracle and empty-submission contrast. Checkpoint
   `checkpoints/m3`.
4. M4, 10 hours: mutation runner, negative controls, live Postgres,
   Redis and HTTP checks, anti-cheating audit, SPDX scan, compose
   topology and packaging with checksums. Checkpoint
   `checkpoints/m4`.

Each milestone depends on the previous one; see `DAG.json` for the
machine-readable graph and `dependency_graph.md` for the readable
one. Every checkpoint field in the DAG points at a directory.
`verification/check_milestones.py` proves the graph is acyclic,
every checkpoint and verify script exists, and the M1 schema v1
snapshot replays under the schema v2 reference implementation.
