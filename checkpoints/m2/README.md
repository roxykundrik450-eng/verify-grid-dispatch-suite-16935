# Checkpoint M2

Schema v2 planner respects demand-response cap, reserve, ramp and carbon cap; replan is idempotent.

State snapshot: `checkpoint.json` in this directory. Run
`python3 checkpoints/m2/verify.py` from the repository root to
replay this checkpoint check. The M1 snapshot is a schema v1
checkpoint and must replay under schema v2; later snapshots are
schema v2. Replay is proven by `verification/check_milestones.py`
against the reference implementation.

Evidence:

- `solution/reference.patch`
- `solution/alt_impl.patch`
- `checkpoints/m2/verify.py`
