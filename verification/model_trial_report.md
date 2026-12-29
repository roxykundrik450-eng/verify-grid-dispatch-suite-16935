# Model trial report

One isolated headless trial was run before delivery in disposable copies of this package, with no network and no access to grading material beyond the shipped suite. The empty submission (untouched starter) faced the behavior suite first, then the reference evolution, then the alternative implementation. Timings below are measured; token figures are character based estimates of the instruction and patch sizes.

| Step | Exit | Tests | Failed | Wait ms | Input tokens est | Output tokens est |
| --- | --- | --- | --- | --- | --- | --- |
| empty_submission_baseline | 1 | 64 | 39 | 240 | 1047 | 0 |
| reference_evolution | 0 | 64 | 0 | 386 | 1047 | 5932 |
| alternative_evolution | 0 | 64 | 0 | 336 | 1047 | 5726 |

Result: the empty submission failed and both evolutions passed, which is the oracle contrast the task is graded on. The raw record is `verification/model_trial_log.jsonl`.
