# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 17944 / 945 | 23.383 s | edited 1 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 18628 / 3690 | 77.75 s | edited 3 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 19263 / 728 | 18.654 s | edited 1 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 18009 / 5273 | 110.945 s | edited 5 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 40.395 s | exit 1; Ran 98 tests in 10.666s | FAILED (failures=1, errors=2) |

## Calibration Summary

- Total API-metered tokens consumed: `73844` input tokens, `10636` output tokens.
- Distinct files modified autonomously by the blind model: `10` (`src/grid_dispatch/cache_store.py, src/grid_dispatch/checker.py, src/grid_dispatch/config.py, src/grid_dispatch/curtailment.py, src/grid_dispatch/demand_response.py, src/grid_dispatch/ingest.py, src/grid_dispatch/planner.py, src/grid_dispatch/replay.py, src/grid_dispatch/settlement.py, src/grid_dispatch/storage.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`42723` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 98 tests in 10.666s | FAILED (failures=1, errors=2)`).
