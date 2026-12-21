# Draft PR for kamleshd07/agent-reliability (NOT opened)

**Title:** docs/rubrics: GPA-Bench rubrics (evidence, candour, answer) as community examples

## What changed and why
Adds `rubrics/gpa-bench/` (data only, no code, no API change): three `gentlity.rubric/1` documents
calibrated on the GPA-Bench public calibration set, with README, VERSION and LICENSE. GPA-Bench uses them
through `SyncLLMJudge` (see `gpa_bench/grader/gentlity_judge.py`), so they are a worked, tested example of
rubrics beyond the six reference ones, including a multi-criterion groundedness rubric with arithmetic and
stale-session rules.

## Alternatives considered
Shipping them as package data next to the reference rubrics (rejected: would widen the experimental
surface and imply SDK-level support); keeping them only in GPA-Bench (rejected: other judges benefit).

## Compatibility, security, performance
No code or wire change. Rubric text is operator-authored and goes only to the user's own provider. Needs
`jp3` and a context block per page; with `max_input_chars` raised for long page logs.

## How verified
Loaded with `Rubric.from_json` on 1.4.1; GPA-Bench runs them end to end (unit tests with a fake provider;
set B, 35 cases: gentlity+claude-haiku-5-5 94% agreement, 1 false accept; gentlity+qwen3.5:4b 88% (small-model
baseline)). Rubrics were tuned on split A (92 cases) only. Limitations: small calibration sets, one human
labeller group, no held-out run of these rubrics yet.
