# Checkpoint M3

Settlement reconciles in integer units, v1 checkpoints replay under v2, behavior suite is complete.

State snapshot: `checkpoint.json` in this directory. The M1 snapshot is a schema v1 checkpoint and must replay under schema v2; later snapshots are schema v2. Replay is proven by `verification/check_milestones.py` against the reference implementation.

Evidence:

- `tests/test_dispatch_behaviors.py`
- `verification/reference_pass.log`
