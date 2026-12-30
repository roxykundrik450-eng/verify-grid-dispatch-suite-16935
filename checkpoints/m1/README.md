# Checkpoint M1

Seeded 96-interval fixture, dispatch platform modules and the first checker slice are in place.

State snapshot: `checkpoint.json` in this directory. Run
`python3 checkpoints/m1/verify.py` from the repository root to
replay this checkpoint check. The M1 snapshot is a schema v1
checkpoint and must replay under schema v2; later snapshots are
schema v2. Replay is proven by `verification/check_milestones.py`
against the reference implementation.

Evidence:

- `environment/fixtures/day_seed_16935.json`
- `src/grid_dispatch/fixtures.py`
- `checkpoints/m1/verify.py`
