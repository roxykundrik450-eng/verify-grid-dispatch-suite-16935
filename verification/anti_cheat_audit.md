# Anti-cheating audit

Audit performed before delivery, against the shipped tree.

## Boundary checks

1. Solve image isolation: the root `Dockerfile` copies only `src/`,
   `db/`, `environment/fixtures/`, `instruction.md` and `task.yaml`.
   `.dockerignore` also excludes tests, solution, checkpoints,
   verification and milestones. `tests/test_anti_cheat.py` asserts
   this on every run. Compose mounts only `db/init/` into the
   postgres service and publishes no ports; all three services sit
   on an internal network.
2. No test leakage into the workspace: no module under `src/`
   imports tests or references the solution directory, asserted by
   the same anti-cheat suite.
3. No credential-shaped strings anywhere in the tree, asserted by a
   pattern scan in the anti-cheat suite. The package contains no
   accounts, tokens, keys or real data; fixtures are synthetic and
   seeded, and the compose database password comes from an
   environment variable with a local-only default for rehearsal.
4. Dependencies: runtime is standard library only, proven by the AST
   import scan in `verification/scan_spdx.py`. The single pinned
   optional dependency is MIT licensed, the compose images carry
   PostgreSQL and BSD-3-Clause licenses, and there are zero copyleft
   dependencies.

## Behavior checks

1. Empty submission contrast: the untouched workspace fails the
   schema v2 behaviors while the platform modules and v1 basics
   pass, recorded in `verification/baseline_fail.log`.
2. Two distinct implementations pass: the need-driven reference and
   the price-quantile alternative with its rule-registry checker,
   ledger settlement and migration-chain replay, recorded in
   `verification/reference_pass.log` and
   `verification/alternative_pass.log`. The tests therefore grade
   behavior, not one implementation.
3. Cheating controls are rejected: ignoring the demand-response cap,
   dropping spinning reserve, ignoring the carbon cap and truncating
   settlement units each fail the suite, recorded in
   `verification/neg_controls.log`.
4. Mutation testing: semantic mutants across ingest, planner,
   checker, settlement, replay, units, fixtures, storage, carbon,
   curtailment, audit, cache, Postgres adapter, forecast and
   serialization are killed at the rate recorded in
   `verification/mutation_report.json`.
5. The checker recomputes from the day and settlement refuses plans
   the checker rejects, so a planner cannot pass by agreeing with
   itself or by exporting tampered totals.
6. Patch application needs no version control or patch binaries:
   `solution/apply_patch.py` verifies every context line before
   writing, and `solve.sh` works with no argument, with a target
   path, and with ALT=1 for the alternative.

## Isolated replay

One isolated headless replay was run in disposable copies with no
network; see `verification/model_trial_report.md` and
`verification/model_trial_log.jsonl` for measured timings and the
empty-submission contrast.

## Findings

No leakage, credential, copyleft or boundary findings. Known limit:
the container build could not run in the authoring sandbox because
Docker is not installed there; the compose file is validated by
parsing and by the static contract check, the solve image is
standard-library-only on a pinned base, and `run_all.sh` runs the
compose build automatically wherever Docker is available.
