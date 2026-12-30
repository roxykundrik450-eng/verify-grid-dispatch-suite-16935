# Anti-cheating audit

Audit performed before delivery, against the shipped tree.

## Boundary checks

1. Solve image isolation: the root `Dockerfile` copies only
   `requirements.lock`, `src/`, `db/init/`, `fixtures/` and
   `instruction.md`, and installs the pinned drivers from the lock
   file. `.dockerignore` also excludes tests, solution, checkpoints,
   audit, verification and milestones. `tests/test_anti_cheat.py`
   asserts the exact copy list on every run. Compose mounts only
   starting source and fixtures into solve, publishes no ports, and
   keeps db, cache, api, solve and verify on an internal bridge
   network.
2. No grading leakage into the workspace: no module under `src/`
   references the tests, solution, audit, checkpoints or
   verification paths, asserted by the anti-cheat suite. Starter
   imports stay inside the standard library catalogue minus a banned
   set, plus pg8000, redis and the application package.
3. No credential-shaped strings anywhere in the tree, asserted by a
   pattern scan in the anti-cheat suite. The package contains no
   accounts, tokens, keys or real data; fixtures are synthetic and
   seeded, and the compose database password is a local-only
   rehearsal value inside the internal network.
4. Dependencies: pg8000 and redis are pinned in
   `requirements.lock` with their transitive dependencies, all under
   permissive licenses recorded in `spdx_inventory.json` and
   `LICENSE_AND_PROVENANCE.md`. The compose images carry PostgreSQL
   and BSD-3-Clause licenses, and there are zero copyleft
   dependencies.

## Behavior checks

1. Empty submission contrast: the untouched workspace fails the
   schema v2 behaviors while the platform modules and v1 basics
   pass, recorded in `verification/baseline_fail.log`.
2. Two distinct implementations pass: the need-driven reference and
   the price-quantile alternative with its rule-registry checker,
   ledger settlement and migration-chain replay, recorded in
   `verification/reference_pass.log` and
   `verification/alternative_pass.log`. Patch similarity is asserted
   below 0.45 by the anti-cheat suite, so the tests grade behavior,
   not one implementation.
3. Cheating controls are rejected: ignoring the demand-response cap,
   dropping spinning reserve, ignoring the carbon cap and truncating
   settlement units each fail the suite, recorded in
   `verification/neg_controls.log`.
4. Mutation testing: semantic mutants across ingest, planner,
   checker, settlement, replay, units, fixtures, storage, carbon,
   curtailment, audit, cache, Postgres store, forecast and
   serialization are killed at the rate recorded in
   `verification/mutation_report.json`.
5. Live infrastructure: `tests/test_live_integration.py` runs under
   the compose verify service with REQUIRE_LIVE_INFRA=1. It reads
   row counts and schema back from Postgres through pg8000, plan
   keys, TTLs and command counters back from Redis through redis-py,
   and plans back over real HTTP, rechecking every operating limit
   with arithmetic written in the test.
6. The checker recomputes from the day and settlement refuses plans
   the checker rejects, so a planner cannot pass by agreeing with
   itself or by exporting tampered totals.
7. Patch application needs no version control or patch binaries:
   `solution/apply_patch.py` verifies every context line before
   writing, and `solve.sh` works with no argument, with a target
   path, and with ALT=1 for the alternative.

## Findings

No leakage, credential, copyleft or boundary findings. Known limit:
the container build could not run in the authoring sandbox because
Docker is not installed there; the compose file is validated by
parsing and by the static contract check, the drivers are installed
and imported in a local virtual environment, and the live suite is
designed to run under `docker compose run --rm verify` on the host.
