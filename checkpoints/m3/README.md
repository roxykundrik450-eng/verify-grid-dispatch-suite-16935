# Checkpoint M3

Settlement reconciles in integer units, v1 checkpoints replay under v2, behavior and platform suites are complete.

State snapshot: `checkpoint.json` in this directory. Run
`python3 checkpoints/m3/verify.py` from the repository root to
replay this checkpoint check. The M1 snapshot is a schema v1
checkpoint and must replay under schema v2; later snapshots are
schema v2. Replay is proven by `verification/check_milestones.py`
against the reference implementation.

Evidence:

- `tests/test_dispatch_behaviors.py`
- `tests/test_platform_modules.py`
- `verification/reference_pass.log`
- `checkpoints/m3/verify.py`
