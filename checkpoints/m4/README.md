# Checkpoint M4

Mutation run, negative controls, isolated replay, anti-cheat audit, SPDX scan, compose topology and checksums recorded.

State snapshot: `checkpoint.json` in this directory. Run
`python3 checkpoints/m4/verify.py` from the repository root to
replay this checkpoint check. The M1 snapshot is a schema v1
checkpoint and must replay under schema v2; later snapshots are
schema v2. Replay is proven by `verification/check_milestones.py`
against the reference implementation.

Evidence:

- `verification/mutation_report.json`
- `verification/anti_cheat_audit.md`
- `docker-compose.yml`
- `db/init/001_schema.sql`
- `verification/SHA256SUMS`
- `checkpoints/m4/verify.py`
