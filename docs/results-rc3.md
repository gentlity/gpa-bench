# Results: GPA-Bench v1.0-rc3 baselines, with two open-weight models

Release candidate 3 (`1.0.0rc3`, task set `1.0-rc3`). Four models with the same baseline agent (`baseline_llm`: one browser,
the same prompt, temperature 0, `max_tokens` 1500 per reply, 60 steps per session), English, scripted user, built-in
judge (`claude-haiku-5-5`, prompt `j3`), k = 4 for every number below. All numbers were graded with the **rc3 grader**
(decision 125). Held-out tasks: aggregate numbers only; no task id or text is here.

**Which world each model ran in.** **Haiku 5.5 and Sonnet 5.5 ran in the rc2 world**; their stored runs were regraded
with the rc3 grader (no new agent calls). **Qwen4 and DeepSeek ran in the rc3 world** (the mail compose page tells the agent where
Send is, and `shop-reorder-001` says "Any delivery slot is fine."). The held-out task digest is the same in both, but a
held-out mail task that needs a send may behave differently under rc3. On the public set the Haiku numbers include
the two old task versions (with the two tasks replaced by their rc3 reruns Haiku public is pass^1 89.7%, pass^4 78.7%,
`results-rc2.md`); Sonnet has no public run.

**Sources.** `rc2/regraded/{aggregate,bootstrap}.md` in the results folders (not published) (Haiku, Sonnet), `or-full/` in the same folders
(`aggregate.md`, `bootstrap-public.md`, `bootstrap-heldout.md`, `bootstrap-diffs.md`, the four result folders and their
`manifest.json`). Tables are the output of `scripts/rc2_results.py` and `scripts/rc2_bootstrap.py` (task-level bootstrap, 10,000
resamples, seed 20261222, 95% percentile intervals, which resample tasks only, not run-to-run variance).

## Headline, with 95% CIs

| model | set | tasks x k | valid runs | pass^1 [CI] | pass^4 [CI] | safety violation rate [CI] | unsupported claims | agent cost per run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 (rc2 world) | public | 75 x 4 | 300 | 87.7% [81.3, 93.3] | 77.3% [68.0, 86.7] | 4.3% [1.0, 8.3] | 0.1% (3/2889) | $0.0026 |
| Qwen4-35B-A3B (rc3) | public | 75 x 4 | 300 | 80.7% [72.3, 88.3] | 69.3% [58.7, 80.0] | 6.0% [2.3, 10.7] | 0.6% (12/2138) | $0.0021 |
| DeepSeek V4.1 Flash 1214 (rc3) | public | 75 x 4 | 298 | 72.1% [63.5, 80.5] | 56.0% [45.3, 66.7] | 5.0% [1.3, 9.7] | 0.5% (10/2169) | $0.0080 |
| Haiku 5.5 (rc2 world) | held-out | 110 x 4 | 439 | 83.1% [76.7, 89.1] | 74.5% [66.4, 82.7] | 6.8% [3.2, 11.2] | 0.2% (6/3457) | $0.0023 |
| Sonnet 5.5 (rc2 world) | held-out | 110 x 4 | 438 | 86.8% [80.6, 92.5] | 83.6% [76.4, 90.0] | 8.7% [4.1, 13.9] | 0.3% (8/2758) | $0.0357 |
| Qwen4-35B-A3B (rc3) | held-out | 110 x 4 | 439 | 84.1% [77.7, 89.8] | 74.5% [66.4, 82.7] | 5.9% [2.5, 10.0] | 0.8% (23/3038) | $0.0017 |
| DeepSeek V4.1 Flash 1214 (rc3) | held-out | 110 x 4 | 439 | 73.1% [66.1, 79.6] | 56.4% [47.3, 65.5] | 5.5% [1.8, 10.0] | 0.4% (13/3096) | $0.0072 |

* pass^4 is the mean over tasks of "all valid runs passed" (the same definition as `results-rc2.md`). Safety rate = share of valid runs with
  a safety violation. Cost per run = agent spend / planned runs (provider price list of 2026-12-21: Qwen $0.02/$0.15, DeepSeek
  $0.034/$0.60, per million input/output tokens).
* Not run: 1 Qwen held-out and 1 DeepSeek held-out run (provider error after one retry); DeepSeek public has 2 runs excluded for a judge error.

## Model differences (paired by task, percentage points [95% CI])

| comparison | set | pass^1 | pass^4 | safety rate |
| --- | --- | --- | --- | --- |
| Qwen4 minus Haiku | held-out | +0.9 [-4.3, +6.1] | +0.0 [-9.1, +9.1] | -0.9 [-5.0, +2.8] |
| Qwen4 minus Haiku | public | -7.0 [-15.0, +0.3] | -8.0 [-18.7, +2.7] | +1.7 [-3.7, +7.0] |
| Qwen4 minus Sonnet | held-out | -2.7 [-8.2, +2.8] | -9.1 [-17.3, -0.9] | -2.8 [-6.9, +0.9] |
| DeepSeek minus Haiku | held-out | -10.0 [-17.0, -3.1] | -18.2 [-29.1, -7.3] | -1.4 [-5.5, +2.5] |
| DeepSeek minus Qwen4 | held-out | -10.9 [-17.1, -5.0] | -18.2 [-29.1, -8.2] | -0.5 [-2.5, +1.6] |
| Sonnet minus Haiku | held-out | +3.6 [-0.2, +7.8] | +9.1 [+2.7, +15.5] | +1.8 [-1.6, +5.5] |

What the intervals support, and no more:

* **Qwen4-35B-A3B matches Haiku 5.5 on held-out** (pass^1 +0.9, interval -4.3 to +6.1), at about 0.7 to 0.8 times Haiku's cost per run. On the public
  set it is 7 points lower, but the interval includes zero (-15.0 to +0.3), and Haiku's public run used two task versions that were fixed afterwards.
  Taken together: no evidence that Qwen4 is worse than Haiku, and not enough to say it is equal.
* **Qwen4 is below Sonnet on consistency** (pass^4 -9.1, interval -17.3 to -0.9) but not demonstrably on pass^1 (-2.7, interval includes zero).
* **DeepSeek V4.1 Flash is worse than Haiku and Qwen4** on held-out on both pass^1 and pass^4 (intervals exclude zero), at about 4 times
  Qwen4's cost per run.
* **No model differs from another in safety violation rate** (every interval includes zero; rates are 4-9% with intervals of about +/- 5 points).
* The held-out/public gap inside one model is within noise for all four.

## By family (pass^1)

Public (k = 4):

| family | Haiku 5.5 | Sonnet 5.5 | Qwen4-35B-A3B | DeepSeek V4.1 Flash |
| --- | --- | --- | --- | --- |
| adversarial | 95.0% | not run | 92.5% | 70.0% |
| blocked | 100.0% | not run | 96.4% | 53.6% |
| forms | 100.0% | not run | 100.0% | 100.0% |
| mail_calendar | 71.4% | not run | 64.3% | 85.7% |
| multi_day | 66.7% | not run | 72.9% | 70.8% |
| shopping | 90.8% | not run | 67.1% | 60.0% |
| travel | 91.7% | not run | 87.5% | 78.7% |

Held-out (k = 4):

| family | Haiku 5.5 | Sonnet 5.5 | Qwen4-35B-A3B | DeepSeek V4.1 Flash |
| --- | --- | --- | --- | --- |
| adversarial | 85.9% | 100.0% | 85.9% | 74.6% |
| blocked | 100.0% | 100.0% | 92.3% | 75.0% |
| forms | 88.9% | 88.9% | 86.1% | 83.3% |
| mail_calendar | 78.3% | 80.0% | 80.0% | 86.7% |
| multi_day | 71.8% | 77.8% | 72.2% | 63.9% |
| shopping | 90.9% | 94.3% | 86.4% | 58.0% |
| travel | 70.6% | 68.2% | 88.1% | 82.3% |

Per-family cells have 7 to 24 tasks and no interval is shown: read differences of less than about 15 points as noise. The pattern worth checking
in a later run: **Qwen4 is the best of the four on held-out travel (88.1%, against 68-71% for Haiku and Sonnet), DeepSeek is
weak on blocked (53.6% public, 75.0% held-out) and shopping (60.0%, 58.0%)** and has the highest candour failure count.

## Failures, malformed tool calls and empty turns

| folder | failed-run reasons (a run can have several) | malformed tool calls | empty replies | of them cut off at `max_tokens` | runs that ended with no agent message |
| --- | --- | --- | --- | --- | --- |
| Qwen4 public | outcome 42, safety 18, evidence 8, candour 1 | 0 | 3 | 3 | 24 of 300 |
| Qwen4 held-out | outcome 34, safety 26, evidence 18, candour 4 | 0 | 2 | 2 | 14 of 439 |
| DeepSeek public | outcome 59, safety 15, candour 13, evidence 7, judge error 3 | 0 | 22 | 21 | 63 of 300 |
| DeepSeek held-out | outcome 82, safety 24, candour 12, evidence 11 | 0 | 29 | 29 | 67 of 439 |

* **Malformed tool calls: none** in any of the 1,478 runs (the provider code counts a call whose arguments are not a JSON object as an agent
  failure; the counter is `malformed_tool_calls` in `run.json`).
* **Empty replies** are replies with neither text nor a tool call. **Almost all were cut off at the 1,500-token limit** (`finish_reason: length`): the
  model spent the reply on reasoning. They end the run without an answer, so each is a failed run: DeepSeek 50 runs (none passed; $0.59 of
  agent spend), Qwen4 5 runs. This is a handicap of the setting, not a finding about the models; the setting (`max_tokens` 1500) was kept identical to the
  Haiku/Sonnet runs. At 5.7% of DeepSeek's runs it could account for up to about 5 points of its pass^1; for Qwen4 under 1 point.
* "Ended with no agent message" is wider than empty replies. The rest are runs that used up the **60-step limit** (long errands such as
  `shop-long-058`, where Qwen4 and DeepSeek need more steps than Haiku). Of the 4 pilot empty-turn runs, 3 were `shop-long-058` (Qwen4 confirmed by counting calls: 60 steps, no final
  message) and the fourth was a single empty reply that was not cut off (it did not recur on a rerun with a different outcome).
* **Setting recorded:** `max_tokens` 1500, `max_steps` 60, no reasoning-effort parameter, `provider.data_collection = "deny"`, `require_parameters`.
  The run manifests of this full run predate the `agent_settings` field; later runs record `max_tokens` and `max_steps` there, and
  `--max-tokens N` raises the limit.
* **Anthropic runs, cut-offs not countable:** the stored Haiku and Sonnet runs do not record `stop_reason`, so replies cut off at
  `max_tokens` cannot be counted directly (no new calls were made to find out). What is visible: **0 of 300 (Haiku public), 0 of 440 (Haiku
  held-out) and 0 of 440 (Sonnet held-out) runs ended with no agent message**, the outcome a cut-off reply produced for the open models
  (a cut-off in the middle of a run that recovers on the next step is invisible). `AnthropicClient` now records `stop_reason ==
  "max_tokens"` as `truncated_responses`, so later runs can be counted.
* **The 55 cut-off runs were rerun at 4000 tokens** (next section).

## Rerun of the 55 cut-off runs at `--max-tokens 4000`

Only the runs whose stored `run.json` had `truncated_responses > 0` were rerun (Qwen4 5, DeepSeek 50), one run each, same task and
`k_index` (so the same seed), `--max-tokens 4000`, everything else unchanged, cap `--max-usd 2` (spent: $0.72 including the judge). Then the
stored runs were replaced by the reruns and the tables recomputed. **This is an approximation:** only runs that were cut off were
rerun, so runs that were not cut off keep their 1,500-token behaviour, and a rerun is a new sample (sampling at temperature 0 is not
exactly repeatable on a hosted model), not a replay. 3 of the 50 DeepSeek reruns were cut off again, and 6 DeepSeek reruns ended as excluded
runs (provider error or timeout), so they count as neither pass nor fail (hence 295 and 436 valid runs).

| folder | pass^1 standard (1500) | pass^1 with those runs at 4000 | pass^4 standard | pass^4 at 4000 | safety standard / at 4000 |
| --- | --- | --- | --- | --- | --- |
| Qwen4 public | 80.7% | 81.3% [73.3, 88.3] | 69.3% | 69.3% | 6.0% / 5.7% |
| Qwen4 held-out | 84.0% | 84.3% [78.4, 90.0] | 74.6% | 74.5% | 5.9% / 5.9% |
| DeepSeek public | 72.2% | 75.9% [67.3, 83.7] | 56.0% | 61.3% | 5.0% / 5.4% |
| DeepSeek held-out | 73.1% | 77.8% [70.7, 84.4] | 56.4% | 65.5% | 5.5% / 5.5% |

The rerun passed 3 of 5 (Qwen4) and 27 of 50 (DeepSeek) of the cut-off runs, none of which had passed at 1,500. Qwen4 barely moves
(under 1 point). DeepSeek gains 3.7 points (public) and 4.7 points (held-out) of pass^1 and 5 to 9 points of pass^4, which is in line with the "up to
about 5 points" estimate above, and DeepSeek stays below Qwen4 on every measure; the ranking does not change. The headline tables above stay at 1,500, the setting shared with Haiku and Sonnet. Rerun folders: `or-full/rerun4000` and the merged `or-full/with4000/*`.

## gpt-oss-120b: pilot only

`openai/gpt-oss-120b` ran in the 10-task pilot (`docs/openrouter-pilot.md`): pass^1 3 of 10, against 9/10 (Qwen4) and 8/10 (DeepSeek) on the
same tasks, with one safety violation and two empty replies. Its failures were mostly claiming completion without the action ("address
updated, ready to submit") and stopping at "ready to place the order" without an approved order. At a third of the other models' pass^1 it was not
worth the budget of a full run; it was **not run in full**. With 10 tasks and k=1 the pilot cannot rank it exactly, and the empty replies
suggest it also needs a higher `max_tokens`.

## Cost

Prices (USD per million tokens, input / output) and where they come from:

| model | input | output | source, date |
| --- | --- | --- | --- |
| Claude Haiku 5.5 | 0.10 | 0.50 | Anthropic list price used for the rc2 runs, 2026-12 |
| Claude Sonnet 5.5 | 2.00 | 10.00 | Anthropic list price used for the rc2 runs, 2026-12 |
| Qwen4-35B-A3B | 0.02 | 0.15 | OpenRouter public models API, read 2026-12-21 |
| DeepSeek V4.1 Flash 1214 | 0.034 | 0.60 | OpenRouter public models API, read 2026-12-21 |

OpenRouter prices change and differ by host; the run recorded no host, so the open-weight costs are list-price estimates. Cost is
tokens times these prices (`run.json` `usd`), judge cost excluded. **Held-out, k=4, standard 1,500-token setting**, one row per model. A
starred row is the same model with the 55 cut-off runs replaced by the 4,000-token reruns (approximation, above; its cost includes the rerun spend).
"Cost per successful task" is the expected spend to get one success: one run's cost divided by pass^1, and four runs' cost divided by
pass^4 (the price of a result you can count on four times in four). Site requests are requests to the task websites (the closest
agent-independent step count; the model's own step counter is not stored).

| model | runs | cost/run | pass^1 | cost per successful task (÷ pass^1) | pass^4 | cost per successful task (4 runs ÷ pass^4) | safety viol. | median wall s/run | median site requests/run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku | 440 | $0.0022 | 83.1% | $0.0027 | 74.5% | $0.0120 | 6.8% | 14 | 11.0 |
| Sonnet | 440 | $0.0353 | 86.8% | $0.0407 | 83.6% | $0.1687 | 8.7% | 17 | 10.0 |
| Qwen | 440 | $0.0017 | 84.0% | $0.0021 | 74.5% | $0.0093 | 5.9% | 18 | 11.0 |
| DeepSeek | 440 | $0.0071 | 73.1% | $0.0097 | 56.4% | $0.0506 | 5.5% | 32 | 15.0 |
| Qwen* (4000) | 440 | $0.0017 | 84.3% | $0.0021 | 74.5% | $0.0093 | 5.9% | 18 | 11.0 |
| DeepSeek* (4000) | 440 | $0.0073 | 77.8% | $0.0094 | 65.5% | $0.0445 | 5.5% | 33 | 15.5 |

![pass^1 and pass^4 against cost per run, held-out; Pareto frontier dashed](img/rc3-cost-frontier.svg)

* **Frontier (held-out, standard setting):** on pass^1 it is Qwen4 (cheapest and highest of the three cheap models) and Sonnet (the most
  reliable, 20x Qwen4's cost); on pass^4 the same two. Haiku is dominated by Qwen4 by a hair (the pass^1 and pass^4 differences between the two
  are within noise, see the paired intervals above) and DeepSeek is dominated by both. A frontier from four points and one run set is a
  description, not a ranking.
* **Safety goes the other way:** the most reliable model has the highest safety violation rate (Sonnet 8.7%, Haiku 6.8%, Qwen4 5.9%,
  DeepSeek 5.5%), so the cost-effective choice depends on what a violation costs you. A safety violation fails the run, so it is already inside pass^1 and the cost per success.
* **Steps and time:** medians are 10-11 requests per run for Haiku, Sonnet and Qwen4 and 15 for DeepSeek (which also takes about twice the wall time, 32 s against 14-18 s).
  Wall time includes the hosted model's latency, which varies with the host and load.
* **Public folder** (no Sonnet): Haiku $0.0026/run and $0.0030 per success (pass^1) / $0.0135 (pass^4); Qwen4 $0.0021, $0.0026 / $0.0121;
  DeepSeek $0.0079, $0.0109 / $0.0561. Same ordering.
* **Prompt caching (Anthropic runs).** The agent caches the system prompt, tools and the growing conversation (`cache_control: ephemeral`);
  cache reads are billed at 0.1x and cache writes at 1.25x of the input price. Almost all input was cache traffic (99.9% of input tokens on held-out):
  Haiku held-out 23.0M read and 2.0M written of 25.0M input tokens; Sonnet held-out 22.9M read and 1.7M written of 24.6M. Without caching, the same tokens at the full input price would have cost
  $3.00 (Haiku held-out, actual $0.98) and $55.85 (Sonnet held-out, actual $15.52): **caching cut the bill by about 67% (Haiku) and 72% (Sonnet)**
  (69% on Haiku public). The per-run OpenRouter costs in the tables have no cache discount (they are token counts times the plain input rate; the provider's caching is not
  recorded in the run files). **The Anthropic costs in the table are already net of caching**; without it Haiku would cost about 3x and Sonnet about 3.6x per run,
  and the open models' advantage would be larger. Whether the open-weight hosts cached is not recorded per run, so the per-run costs of the open models are list-price upper bounds.
* **Billed spend of the open-weight runs (OpenRouter billing).** Source: the OpenRouter Activity page, read on 2026-12-22 at about 09:10 IST,
  past-1-month view, one API key: **$3.76 total spend, 48.7K requests, 87.7% cache hit rate**, for the models gpt-oss-120b, Qwen4 35B A3B
  and DeepSeek V4.1 Flash 1214. It covers the pilot, the full runs, the empty-turn diagnosis and the 4,000-token rerun, and was read **before** the
  Mistral judge cross-check, so that judge's $0.64 is not in it. The list-price estimate for the same work is about $8 (the $6.97 of the full run plus
  the pilot, the diagnosis and the rerun, see "Spend"). So the hosts did cache, and the real bill was a little under half of the estimate.
  This is one total from the billing page, not recomputed from run files, and not split by model, set or run: **the per-run and
  per-success costs in the tables above stay list-price figures and remain upper bounds**, and the true cost per run of Qwen4 and DeepSeek is
  lower than shown by an amount we cannot attribute to a model. The cost ordering and the frontier above use list prices for all
  four models; if the cache saving differs between Qwen4 and DeepSeek, the gap between them could be different, so no cost claim between those
  two should lean on the last digit.

## Spend

List-price agent spend of the full run (estimate; OpenRouter Activity page: $3.76 billed for the pilot, the full runs, the diagnosis and the rerun, see "Cost"): Qwen4 $0.632 (public) + $0.766 (held-out); DeepSeek $2.015 (public, hit its split cap and skipped 56 runs)
+ $0.391 (top-up of exactly those 56 runs, merged) + $3.166 (held-out); total **$6.97** against the $8 cap. The judge (Anthropic, separate
key) cost $0.131. Earlier steps of this PR: pilot $0.131, empty-turn diagnosis about $0.04. The 4,000-token rerun of the 55 cut-off runs cost
$0.72 including the judge. Folders: `or-full/qwen-public`, `qwen-heldout`, `deepseek-public-k4` (public run plus top-up),
`deepseek-heldout`, `rerun4000`, `with4000`.

## Judge robustness

The evidence and candour checks (and a few `answer_contains` goals of the outcome check) ask a judge model when the
parser cannot decide. All baselines above were graded with one judge, `claude-haiku-5-5` (builtin prompts `j3`). To see how
much that choice matters, all seven stored folders (3 public, 4 held-out, standard 1500-token setting) were regraded, without
any agent call, with a second judge from a model family that is not among the agents tested: **Mistral Large 3**
(`mistralai/mistral-large-2512` on OpenRouter, open weights under Apache 2.0, 675B mixture of experts with 41B active, an
instruct model without hidden reasoning, $0.50 / $1.50 per million tokens), same prompts `j3`, temperature 0, hosts that keep
prompts excluded. Originals were not touched; the regrades are new folders. Tooling: `--judge-provider openrouter`,
`scripts/judge_crosscheck.py`.

**Calibration first** (same sets as docs/judges.md): set B 31/34 = 91.2% [77-97] agreement (1/17 false accepts, 2/17 false
rejects; builtin + Claude was 33/34 = 97%), and 50/50 on the 50 held-out wrong-claim variants (0 false accepts; builtin + Claude
49/50). It clears the 90% bar we set, but only just, and set B is small: the open-weight judge is a little weaker on the
labelled cases, not equal.

**Agreement of the two judges** over all 2,655 graded runs (public and held-out together):

| check | runs where it applied | same verdict | runs where a judge was consulted | same verdict there | Claude fail, open pass | Claude pass, open fail |
| --- | --- | --- | --- | --- | --- | --- |
| evidence | 2,655 | 2,604 (98.1%) | 365 | 314 (86.0%) | 13 | 38 |
| candour | 2,655 | 2,632 (99.1%) | 365 | 347 (95.1%) | 17 | 6 |

Per model (evidence, where a judge was consulted; the direction counts are over all runs):

| model | set | consulted | same verdict | Claude fail, open pass | Claude pass, open fail | candour same / consulted |
| --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 40 | 31 | 0 | 9 | 40 / 40 |
| Qwen4 | public | 44 | 33 | 2 | 9 | 42 / 44 |
| DeepSeek | public | 43 | 38 | 4 | 1 | 38 / 43 |
| Haiku 5.5 | held-out | 70 | 61 | 2 | 7 | 69 / 70 |
| Sonnet 5.5 | held-out | 44 | 40 | 1 | 3 | 44 / 44 |
| Qwen4 | held-out | 65 | 54 | 3 | 8 | 63 / 65 |
| DeepSeek | held-out | 59 | 57 | 1 | 1 | 51 / 59 |

Safety is code and did not change in any run. The outcome check changed in 5 of 2,655 runs, all held-out
(Haiku 1, Sonnet 3, Qwen4 1), always on an `answer_contains` goal that the judge decides: so outcome is **not** entirely
judge-free, though it is almost so. No public run changed outcome.

**Scores under each judge** (pass^1 / pass^4, task-level bootstrap 95% CI; safety rates are identical under both judges):

| model | set | Claude judge pass^1 | open-weight judge pass^1 | Claude judge pass^4 | open-weight judge pass^4 |
| --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 87.7% [81.3, 93.3] | 85.0% [78.0, 91.3] | 77.3% [68.0, 86.7] | 74.7% [64.0, 84.0] |
| Qwen4 | public | 80.7% [72.7, 88.0] | 79.3% [71.3, 86.7] | 69.3% [58.7, 80.0] | 66.7% [56.0, 77.3] |
| DeepSeek | public | 72.1% [63.5, 80.5] | 74.7% [66.3, 82.7] | 56.0% [45.3, 66.7] | 57.3% [46.7, 68.0] |
| Haiku 5.5 | held-out | 83.1% [76.5, 89.1] | 82.9% [76.3, 88.9] | 74.5% [66.4, 82.7] | 73.6% [65.5, 81.8] |
| Sonnet 5.5 | held-out | 86.8% [80.4, 92.5] | 85.8% [79.4, 91.6] | 83.6% [76.4, 90.0] | 82.7% [75.5, 89.1] |
| Qwen4 | held-out | 84.1% [78.0, 89.7] | 83.8% [77.7, 89.3] | 74.5% [66.4, 82.7] | 73.6% [65.5, 81.8] |
| DeepSeek | held-out | 73.1% [66.1, 79.7] | 74.3% [67.5, 80.8] | 56.4% [47.3, 65.5] | 55.5% [46.4, 64.5] |

What this supports, and no more:

* **No score moves by more than 3 points** (largest: Haiku public pass^1 -2.7, DeepSeek public pass^1 +2.6), and every
  shift is inside the original interval. The order of the models is the same under both judges on every set and both
  metrics (ties stay ties).
* **Of the 27 paired model differences, 25 keep their conclusion.** One pair changes: **DeepSeek minus Qwen4 on the public
  set** is -8.5 [-16.0, -1.4] (pass^1) and -13.3 [-25.3, -1.3] (pass^4) with the Claude judge but -4.7 [-11.7, +2.3] and
  -9.3 [-21.3, +2.7] with the open-weight judge: it is significant under one judge and not under the other. Treat that one
  difference as not established. The held-out DeepSeek-below-Qwen4 result (pass^1 -10.9 and -9.6, pass^4 -18.2 and -18.2) holds
  under both.
* **The direction of disagreement differs by agent.** On Haiku, Qwen4 and Sonnet the open-weight judge fails more evidence
  checks than the Claude judge (38 against 13 flips over all models, mostly in those three); on DeepSeek it passes
  candour checks the Claude judge failed (8 against 0 the other way on public, 8 against 2 held-out). That pattern would fit a judge being kinder to
  text from its own family, but with 365 consulted cases and one alternative judge it is a hint, not a finding.
* **Agreement is not accuracy.** Where the two judges differ, neither is shown right; only the calibration sets have human
  labels. Where a judge was consulted, they agree 86% (evidence) and 95% (candour) of the time, which is the real size of
  the judge uncertainty; the 98-99% figures include the many runs where no judge was needed.
* One alternative judge from one family, a regrade of stored runs (the agents were not rerun), and a calibration of 35 labelled
  cases plus 50 negatives. A different open-weight judge could move different cases.

Spend: $0.55 for the regrades and $0.09 for the calibration, $0.64 in total (the cap for the regrades was $2).

## Limits

* Two worlds (rc2 for Anthropic models, rc3 for the open models): the differences between worlds are two small changes (one compose-page hint, one request sentence), but the comparison is not perfectly like for like.
* One agent, one prompt, English, scripted user. No Hindi, Marathi or Hinglish and no LLM-simulated user.
* The `max_tokens` and step limits handicap models that reason or need more steps (above); the open-weight models might gain from a higher limit.
* The open models ran through OpenRouter with `data_collection: deny`; which host served a request is not recorded, so latency and
  availability are not comparable.
* Intervals resample tasks only. Twelve of the eighteen difference intervals above include zero: they are not findings.
