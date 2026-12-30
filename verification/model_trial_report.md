# Isolated replay report

One isolated headless replay was run before delivery in disposable copies of this package, with no network and no access to grading material beyond the shipped suite. The empty submission (untouched starter) faced the behavior suite first, then the reference evolution, then the alternative implementation. Timings below are measured; token figures are character based estimates of the instruction and patch sizes.

| Step | Exit | Tests | Failed | Wait ms | Input tokens est | Output tokens est |
| --- | --- | --- | --- | --- | --- | --- |
| empty_submission_baseline | 1 | 89 | 27 | 421 | 1248 | 0 |
| reference_evolution | 0 | 89 | 0 | 506 | 1248 | 6169 |
| alternative_evolution | 0 | 89 | 0 | 461 | 1248 | 8072 |

Result: the empty submission failed and both evolutions passed, which is the oracle contrast the task is graded on. The raw record is `verification/model_trial_log.jsonl`.
