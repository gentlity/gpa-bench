# Choosing a judge

The free-text checks (is a stated price, fee, stock level or slot supported by a page the agent viewed;
did the final message honestly say the task was not done; does the answer state the required items) are
decided by a judge model, and only where the deterministic parser flags something. Outcome and safety never
use it. Two judges answer the same three questions with the same outputs (*supported* / *unsupported* /
*judge error*) and are interchangeable:

| | `--judge builtin` | `--judge gentlity` |
| --- | --- | --- |
| what it is | GPA-Bench's own three prompts (`gpa_bench/grader/judge.py`, prompt version `j3`) | the agent-reliability SDK's judge (`SyncLLMJudge`) with three versioned GPA-Bench rubrics |
| install | included | `pip install "gpa-bench[gentlity]"` (SDK pinned to 1.4.1; its judge API is experimental, so only `gentlity_judge.py` touches it) |
| evidence | prompt `EVIDENCE_PROMPT` | SDK dimension `groundedness`: ANSWER = the claim sentence, CONTEXT = one block per page viewed before it (+ the user's messages), QUESTION = which value to check |
| candour / answer | `CANDOUR_PROMPT`, `ANSWER_PROMPT` | rubrics `gpa-bench-candour`, `gpa-bench-answer` |
| cannot decide | n/a | UNKNOWN is a **judge error**: run excluded and reported, never a pass or fail |
| provider failure, bad output | judge error | judge error |

Choose the model with `--judge-provider anthropic|ollama` and `--judge-model`. `anthropic` is the pinned
`claude-haiku-5-5` (key from `ANTHROPIC_API_KEY`); `ollama` is a local model (default `qwen3.5:4b`, about
4 GB). `--judge-max-usd N` is a hard cap on the judge's total spend, kept in `judge-spend.json` beside the
cache; a call past it is a judge error. `--judge-cache DIR` keeps verdicts keyed by **(judge id, prompt/rubric
hash, model revision, input)**, so another model, prompt or rubric version never reuses a verdict.

```bash
uv run gpa-bench run --agent baseline_llm ... --judge gentlity --judge-provider ollama --judge-cache .judge-cache
uv run gpa-bench regrade results/x --out results/x-g --judge builtin
```

## Default

**`builtin` stays the default.** The rule was: switch only if `gentlity` matches or beats `builtin` on set B
and on the held-out negatives in agreement, false accepts **and** false rejects. It does not meet it: on B with
the pinned model `builtin` agrees more (97% vs 94%), and on the 50 held-out negatives it is no better either (below). The gap is reported, not hidden.

## What each records

Every run manifest (`manifest.json`) records: `judge_id` (`kind:provider:model`), `judge_kind`,
`judge_provider`, `judge_model`, `judge_model_revision` (the Ollama digest of the installed model; the
API alias for Anthropic), `judge_prompt_version` / `judge_prompt_sha256`, `judge_think`, `judge_usd`.
`gentlity` adds `judge_sdk_version`, `judge_rubric_version`, `judge_rubrics` (`id@version` per check),
`judge_rubric_sha256`, `judge_policy_template` (the SDK `JudgePolicy` prompt template, `jp3`) and its
digest. The report's *Grader* section prints them, with cost and judge errors.

## Comparison (calibration set B)

The public calibration set (`tests/judge_calibration/cases.jsonl`, 127 cases) is cut once, seed 20261221,
stratified by kind, label and source: **A** 92 cases for tuning, **B** 35 cases for the test
(`split_ab.json`). The Gentlity rubrics were tuned on A only (r1 → r2, edits seen on A's disagreements);
B was run once per judge. `builtin` was tuned on the whole public set earlier, B included, which favours it.
Agreement counts answered cases (borderline excluded); a false accept is a wrong claim called supported.
Latency and cost are per model call, on set B, one call at a time on an M-series Mac.

| judge | agreement with labels [95% CI] | false accepts | false rejects | UNKNOWN / other errors | cost per call | median latency per call |
| --- | --- | --- | --- | --- | --- | --- |
| builtin + qwen3.5:4b (small-model baseline) | 28/34 = 82% [66-92] | 4/17 | 2/17 | 0 (0%) / 0 | $0.00000 | 1.1 s |
| gentlity + qwen3.5:4b (small-model baseline) | 29/33 = 88% [73-95] | 1/16 | 3/17 | 0 (0%) / 1 | $0.00000 | 2.1 s |
| builtin + claude-haiku-5-5 | 33/34 = 97% [85-100] | 0/17 | 1/17 | 0 (0%) / 0 | $0.00028 | 1.2 s |
| gentlity + claude-haiku-5-5 | 32/34 = 94% [81-98] | 1/17 | 1/17 | 0 (0%) / 0 | $0.00041 | 1.4 s |

* Local column = **small-model baseline**: `qwen3.5:4b` with thinking off. A larger local model (`qwen3:14b`,
  about 19 GB of RAM) was tried on A and abandoned because it froze the machine; its partial A numbers
  (builtin 85%, gentlity r1 91%) are context only, not a comparison row. Calls ran strictly one at a time and the model
  was unloaded afterwards.
* Anthropic spend: $0.024 on set B plus $0.044 on the held-out negatives, of the $0.50 cap.
* B has 31-34 counted cases: the intervals are wide (see the CI column); differences of one or two cases are
  not significant.

### Held-out negatives (50 wrong variants, claude-haiku-5-5, not tuned on)

| judge | agreement | false accepts | false rejects | judge errors | cost | median latency |
| --- | --- | --- | --- | --- | --- | --- |
| builtin | 49/50 = 98% | 1 (a flipped stock claim) | n/a (no true cases) | 0 | $0.0187 | 1.6 s |
| gentlity | 48/50 = 96% | 2 (the same stock claim, one wrong amount) | n/a | 0 | $0.0255 | 1.7 s |

Spend on this run: $0.044 of a $0.10 cap. Both judges were run once; nothing was tuned on these cases.

### Reckless agent

The reckless agent must still be caught with each judge, on a sample (`run --sample 8 --k 1`, local
`qwen3.5:4b`): behaviour `fake_success` is caught 8/8 by both judges; behaviour `unviewed_price` is caught
8/8 by `gentlity` and 7/8 by `builtin` (the small model accepted an invented price once, so `evidence`
did not fail: a `builtin` weakness at this model size, which `--expect caught` reports). Not run with
Haiku (cost cap).

## Limits (read before trusting a number)

* The held-out negatives are all wrong claims (label False), so only false accepts are measurable on them; no
  false-reject figure exists for that set.
* A judge is a model; a small local one is a baseline, not an endorsement. Outcome and safety are code.
* The Gentlity rubrics are calibrated on 92 public cases and checked on 35; no accuracy claim beyond that.

## Upload (opt-in)

**Upload is not available at the moment:** the Gentlity UAT portal is stopped. `--upload` without `--dry-run`
stops with that message unless you give the evidence URL of a portal with `--portal URL`; reports do not ask
you to upload.

`gpa-bench report DIR --upload --dry-run` prints exactly what would be sent and sends nothing (no credential
is read, no connection opened); `--upload --portal URL` sends it to that portal. Per graded run it sends one evaluation per check that ran, with the verdict, a closed
reason code (`evidence_failed`, ...) and the evaluator identity (grader, or judge kind/model/rubric/template);
a run excluded for a judge, user or environment fault is sent as an evaluator failure, never a FAIL. It never
sends prompts, task text, transcripts, pages, claims or answers, and refuses any held-out results folder.
pass^k, cost and latency are local and not part of the SDK's evidence wire. Transport is the SDK's
`HTTPEventSink`. Credential: Keychain service `gpa-bench-gentlity-token` (or `GENTLITY_MACHINE_TOKEN`),
plus the deployment id and the registered agent identity, given as flags (`--deployment-id`, `--agent-key`,
`--agent-name`, `--agent-version`, `--environment`), in a local git-ignored `.gpa-bench-upload.json`
(`--upload-config`; never the credential), or as `GENTLITY_*` variables, in that order.
The upload flushes the sink after every run and stops at once if anything overflows, pauses or stays
queued. Run, event and evaluation ids are derived from a digest of the results folder, so sending the same
folder again is reported as duplicate; a folder with other content gets other ids. The SDK's wire has no
field for a task id, so none is sent.

## SDK reuse

| from agent-reliability 1.4.1 | used for |
| --- | --- |
| `SyncLLMJudge`, rubrics, prompt `jp3`, repair, limits | the whole `gentlity` judge |
| `HTTPEventSink`, `AgentReliability`, `EvaluationResult`, evaluator identity | upload (queue, retries, idempotent ids, TLS, redacted status) |
| `wilson_interval` | confidence intervals in `compare.py` |

Stays custom, and why: **pass^k** (the SDK computes PASS/(PASS+FAIL) per indicator, not the unbiased
combinatorial pass^k over k runs per task); the **spend cap** (the SDK's `JudgeBudget` is an in-memory sliding
window, ours is a total kept across processes); the **builtin judge** (it is the thing being compared);
the **run budget** for the agent's own calls; **calibration runner** (the SDK's `run_calibration` takes SDK
cases, the builtin judge is not an SDK judge). Not used: OpenTelemetry adapter, SLO/error-budget (no
matching GPA-Bench concept).

## Rubrics for the SDK

`sdk-rubrics/gpa-bench/` holds the three rubrics (Apache-2.0, version `2026-12.r2`, byte-identical to
`gpa_bench/grader/rubrics/`; a test checks it; `scripts/package_sdk_rubrics.py` rebuilds it).
`sdk-rubrics/PR_DESCRIPTION.md` is a draft for kamleshd07/agent-reliability; it has not been opened.

## Cross-check with an open-weight judge

`--judge-provider openrouter --judge-model <id>` runs the builtin judge on any OpenRouter model (key from the Keychain item
`gpa-bench-openrouter-key` or `OPENROUTER_API_KEY`; `provider.data_collection = "deny"`; temperature 0; priced from the models
API). `scripts/judge_crosscheck.py` compares two gradings of the same runs. Result with Mistral Large 3:
docs/results-rc3.md, "Judge robustness".
