# Checkpoint M4

Mutation run, negative controls, model trial, anti-cheat audit, SPDX scan and checksums recorded.

State snapshot: `checkpoint.json` in this directory. The M1 snapshot is a schema v1 checkpoint and must replay under schema v2; later snapshots are schema v2. Replay is proven by `verification/check_milestones.py` against the reference implementation.

Evidence:

- `verification/mutation_report.json`
- `verification/anti_cheat_audit.md`
- `verification/SHA256SUMS`
