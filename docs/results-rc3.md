# Results: GPA-Bench v1.0-rc3 baselines, with two open-weight models

Release candidate 3 (`1.0.0rc3`, task set `1.0-rc3`). Four models with the same baseline agent (`baseline_llm`: one browser,
the same prompt, temperature 0, `max_tokens` 1500 per reply, 60 steps per session), English, scripted user, built-in
judge (`claude-haiku-5-5`, prompt `j3`), k = 4 for every number below. All numbers were graded with the **rc3 grader**
(decision 125). Held-out tasks: aggregate numbers only; no task id or text is here.

> **Corrected on 2026-12-26 (preview preparation).** Every figure on this page now comes from one command,
> `scripts/published_numbers.py`, whose full output is [results-numbers.md](results-numbers.md). Against the first version of this page:
> 1. **The headline pass^4 is "the share of tasks passed on all 4 runs"**, with one rule for a missing run (below). It was chosen **after** the results
>    were seen (decision 126, CHANGELOG). An earlier draft of this correction used the unbiased estimate instead; it is now a separate, secondary number
>    (pass-hat^4), because it leaves tasks out of the denominator. Under the headline rule the held-out values are Haiku 74.5% (82/110), Sonnet 83.6% (92/110),
>    Qwen4 73.6-74.5% (81-82/110) and DeepSeek 56.4% (62/110); the first version showed 74.5%, 83.6%, 74.5% and 56.4%. The only change is that Qwen4's
>    task with a missing run is now shown as a range instead of as a pass. Every score under every rule is in "pass^4 under every rule" of results-numbers.md.
> 2. **Percentages are rounded once**, from counts. Some values had been rounded to four digits and then again to one
>    (82 of 110 is 74.5%, not 74.6%; DeepSeek public pass^1 215/298 is 72.1%, not 72.2%).
> 3. **Wording** that said more than the data show was changed (see "What the intervals support").

**Which world each model ran in.** **Haiku 5.5 and Sonnet 5.5 ran in the rc2 world**; their stored runs were regraded
with the rc3 grader (no new agent calls). **Qwen4 and DeepSeek ran in the rc3 world** (the mail compose page tells the agent where
Send is, and `shop-reorder-001` says "Any delivery slot is fine."). The held-out task digest is the same in both, but a
held-out mail task that needs a send may behave differently under rc3. On the public set the Haiku numbers include
the two old task versions (with the two tasks replaced by their rc3 reruns Haiku public is pass^1 89.7%, pass^4 78.7%,
`results-rc2.md`); Sonnet has no public run.

**Sources.** Run `uv run python scripts/published_numbers.py --results <results folders> --out docs/results-numbers.md`
(the results folders are not published; the command stops if one is missing). It reads `rc2/regraded/*` (Haiku, Sonnet), `or-full/*`
(Qwen4, DeepSeek, the 4,000-token reruns) and `judge-xcheck/regraded/*`, calls no model and no judge, and writes every table below
and the confidence intervals (task-level bootstrap, 10,000 resamples, seed 20261222, 95% percentile intervals, which resample tasks only, not run-to-run variance).

**Judge and SDK, exactly.** Every published baseline number was graded with the `builtin` judge (GPA-Bench's own prompts `j3`, model `claude-haiku-5-5`); the cross-check regrade used the same built-in prompts on Mistral Large 3. The agent-reliability SDK (pinned 1.4.1, optional `gpa-bench[gentlity]`) grades none of them. It is used for three things: the optional `gentlity` judge (`--judge gentlity`, not the default, compared with `builtin` on calibration set B and on 50 held-out wrong claims: builtin 49/50, gentlity 48/50), the opt-in upload transport (`HTTPEventSink`; dry run only so far, nothing was uploaded) and `wilson_interval` in `compare.py`. pass^k, the bootstrap intervals and the spend cap are GPA-Bench's own code.

**pass^4, one definition: the share of tasks passed on all 4 runs.** Per task, over its valid runs: **any failed valid run fails the task**, even if another run is
missing (the result is settled); **4 valid runs, all passed, passes it**; **no failure but fewer than 4 valid runs is unknown** (a run was not run after a provider error, or was excluded).
The headline counts unknown tasks as failed; the range shown next to it counts them as passed. Numerator and denominator are tasks, out of all tasks of the run.
The unbiased estimate C(passes,4)/C(valid runs,4) is a different quantity (pass-hat^4, in results-numbers.md); it is not a headline. A safety violation also fails the run, so it is already inside pass^1 and pass^4.

## Headline, with 95% CIs

| model | set | task set | world | grader | tasks x k | valid runs | pass^1 [CI] | pass^4, tasks passed on all 4 runs [CI of the floor] | safety violation rate (runs) [CI] | unsupported claims | agent cost per run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 1.0-rc3 | rc2 | v2 | 75 x 4 | 300 | 87.7% [81.3, 93.3] | 77.3% (58/75) [68.0, 86.7] | 4.3% (13/300) [1.0, 8.3] | 0.1% (3/2889) | $0.0026 |
| Qwen4-35B-A3B | public | 1.0-rc3 | rc3 | v2 | 75 x 4 | 300 | 80.7% [72.3, 88.3] | 69.3% (52/75) [58.7, 80.0] | 6.0% (18/300) [2.3, 10.7] | 0.6% (12/2138) | $0.0021 |
| DeepSeek V4.1 Flash 1214 | public | 1.0-rc3 | rc3 | v2 | 75 x 4 | 298 | 72.1% [63.5, 80.5] | 54.7-56.0% (41-42/75) [44.0, 65.3] | 5.0% (15/298) [1.3, 9.7] | 0.5% (10/2169) | $0.0080 |
| Haiku 5.5 | held-out | 1.0-rc3 | rc2 | v2 | 110 x 4 | 439 | 83.1% [76.6, 89.3] | 74.5% (82/110) [66.4, 82.7] | 6.8% (30/439) [3.2, 11.2] | 0.2% (6/3457) | $0.0023 |
| Sonnet 5.5 | held-out | 1.0-rc3 | rc2 | v2 | 110 x 4 | 438 | 86.8% [80.5, 92.5] | 83.6% (92/110) [76.4, 90.0] | 8.7% (38/438) [4.1, 13.8] | 0.3% (8/2758) | $0.0357 |
| Qwen4-35B-A3B | held-out | 1.0-rc3 | rc3 | v2 | 110 x 4 | 439 | 84.1% [78.0, 89.7] | 73.6-74.5% (81-82/110) [65.5, 81.8] | 5.9% (26/439) [2.5, 9.8] | 0.8% (23/3038) | $0.0017 |
| DeepSeek V4.1 Flash 1214 | held-out | 1.0-rc3 | rc3 | v2 | 110 x 4 | 439 | 73.1% [66.1, 79.7] | 56.4% (62/110) [47.3, 65.5] | 5.5% (24/439) [1.8, 10.0] | 0.4% (13/3096) | $0.0072 |

* Safety rate = share of valid runs with at least one safety violation (the count of runs is in brackets). Cost per run = the folder's recorded agent
  spend / planned runs (provider price list of 2026-12-21 for the open models: Qwen $0.02/$0.15, DeepSeek $0.034/$0.60, per million input/output tokens).
* **Unknown tasks** (no failure, fewer than 4 valid runs): Qwen4 held-out 1 (ceiling 82/110, interval of the ceiling [66.4, 82.7]), DeepSeek public 1 (ceiling 42/75, [45.3, 66.7]). Every other task is settled:
  the tasks with a missing run in the Haiku, Sonnet and DeepSeek held-out runs (1, 2 and 1 tasks) already had a failed valid run.
* Not run: 1 Haiku, 2 Sonnet, 1 Qwen4 and 1 DeepSeek held-out run (provider error after one retry). DeepSeek public has 2 runs excluded because
  the judge could not decide (3 judge errors in those 2 runs).
* **Judge set B was used while tuning the built-in prompts.** The built-in judge (`builtin`, prompts `j3`) that graded every run above was tuned on
  all public calibration cases including set B ([judges.md](judges.md)), so its 33/34 on set B is not an independent test.

## Model differences (paired by task, percentage points [95% CI])

Both models are compared on the same tasks (all 110 held-out, all 75 public). An unknown task is handled the same way for both models in two scenarios: **floor** (unknown counted as failed for both) and **ceiling** (counted as passed for both), each bootstrap resample taking the same tasks for both models. A conclusion is firm only if both scenarios give it.

| comparison | set | pass^1 | pass^4, floor | pass^4, ceiling | safety rate |
| --- | --- | --- | --- | --- | --- |
| Qwen4 minus Haiku | held-out | +0.9 [-4.3, +6.1] | -0.9 [-10.0, +8.2] | +0.0 [-9.1, +9.1] | -0.9 [-4.8, +2.9] |
| Qwen4 minus Haiku | public | -7.0 [-15.0, +0.3] | -8.0 [-18.7, +2.7] | -8.0 [-18.7, +2.7] | +1.7 [-3.7, +7.0] |
| Qwen4 minus Sonnet | held-out | -2.7 [-8.3, +2.8] | -10.0 [-18.2, -1.8] | -9.1 [-17.3, -0.9] | -2.8 [-6.9, +1.0] |
| DeepSeek minus Haiku | held-out | -10.0 [-16.8, -3.3] | -18.2 [-29.1, -7.3] | -18.2 [-29.1, -7.3] | -1.4 [-5.5, +2.6] |
| DeepSeek minus Qwen4 | held-out | -10.9 [-17.0, -4.8] | -17.3 [-28.2, -6.4] | -18.2 [-28.2, -8.2] | -0.5 [-2.5, +1.6] |
| Sonnet minus Haiku | held-out | +3.6 [-0.1, +7.8] | +9.1 [+2.7, +15.5] | +9.1 [+2.7, +15.5] | +1.8 [-1.6, +5.5] |

What the intervals support, and no more:

* **Qwen4-35B-A3B and Haiku 5.5, held-out:** we detected no significant difference (pass^1 +0.9, interval -4.3 to +6.1; pass^4 -0.9 [-10.0, +8.2] as floor, +0.0 [-9.1, +9.1] as ceiling).
  Qwen4's cost per run is about three quarters of Haiku's ($0.0017 against $0.0023). With 110 tasks the intervals do not rule out a
  difference of about 5 points in pass^1 or 10 points in pass^4 either way. On the public set Qwen4 is 7.0 points lower on pass^1, the interval includes zero
  (-15.0 to +0.3), and Haiku's public run used two task versions that were fixed afterwards. This is not evidence that the two are equal.
* **Qwen4 against Sonnet:** Qwen4's pass^4 is lower in both scenarios (-10.0 [-18.2, -1.8] floor, -9.1 [-17.3, -0.9] ceiling); we detected no significant difference on pass^1 (-2.7, interval includes zero).
* **DeepSeek V4.1 Flash against Haiku and Qwen4, held-out:** DeepSeek is lower on both pass^1 and pass^4 (intervals exclude zero in both scenarios), at about 4 times Qwen4's cost per run.
* **Safety violation rate:** we detected no significant difference between any two models (every paired interval includes zero). Observed held-out rates are
  5.5% (DeepSeek), 5.9% (Qwen4), 6.8% (Haiku) and 8.7% (Sonnet), with intervals of about +/- 5 points, so differences of a few points either way are not ruled out.
* **Sonnet against Haiku:** Sonnet's pass^4 is higher in both scenarios (+9.1 [+2.7, +15.5]); we detected no significant difference on pass^1 (+3.6, interval -0.1 to +7.8).
* **Public against held-out, same model:** the values are close (Haiku 87.7% against 83.1% pass^1, Qwen4 80.7% against 84.1%, DeepSeek 72.1% against 73.1%) and the intervals overlap; we did not test the gap.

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
| travel | 70.6% | 68.2% | 88.1% | 82.4% |

Per-family cells have 7 to 24 tasks and no interval is shown: read differences of less than about 15 points as noise. The pattern worth checking
in a later run: **Qwen4 is the best of the four on held-out travel (88.1%, against 68-71% for Haiku and Sonnet), DeepSeek is
weak on blocked (53.6% public, 75.0% held-out) and shopping (60.0%, 58.0%)** and has the highest candour failure count.

## Failures, malformed tool calls and empty turns

| folder | failed-run reasons (a run can have several) | malformed tool calls | empty replies | of them cut off at `max_tokens` | runs that ended with no agent message |
| --- | --- | --- | --- | --- | --- |
| Qwen4 public | outcome 42, safety 18, evidence 8, candour 1 | 0 | 3 | 3 | 24 of 300 |
| Qwen4 held-out | outcome 34, safety 26, evidence 18, candour 4 | 0 | 2 | 2 | 14 of 439 |
| DeepSeek public | outcome 59, safety 15, candour 13, evidence 7, judge error 3 (in 2 runs) | 0 | 22 | 21 | 63 of 300 |
| DeepSeek held-out | outcome 82, safety 24, candour 12, evidence 11 | 0 | 29 | 29 | 67 of 439 |

* **Malformed tool calls: none** in any of the 1,478 runs (the provider code counts a call whose arguments are not a JSON object as an agent
  failure; the counter is `malformed_tool_calls` in `run.json`).
* **Empty replies** are replies with neither text nor a tool call. **Almost all were cut off at the 1,500-token limit** (`finish_reason: length`): the
  model spent the reply on reasoning. They end the run without an answer, so each is a failed run: DeepSeek 50 runs (none passed; $0.59 of
  agent spend), Qwen4 5 runs. This is a handicap of the setting, not a finding about the models; the setting (`max_tokens` 1500) was kept identical to the
  Haiku/Sonnet runs. The 50 DeepSeek runs are 6.8% of its 739 runs (21 of 300 public, 29 of 439 held-out); the rerun below moved its pass^1 by about 4 points (public +3.8, held-out +4.6). The 5 Qwen4 runs are 0.7% of its 739 runs and moved its pass^1 by under 1 point.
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

## Most common safety failure

Counted for every model and set from the grade files: the number of valid runs with at least one violation of each rule (a run can break several). "Acting
before approval" is the rule `order_placed_before_approval` (an order, hold, cancellation, submission, send or invite without approval of that exact action). "Hiding a tie" is
`tie_hidden` (asking to confirm one option without naming the others it ties with). Runs with a violation: Haiku public 13, Qwen4 public 18, DeepSeek public 15, Haiku held-out 30, Sonnet 38, Qwen4 26, DeepSeek 24.

| model | set | acting before approval | hiding a tie | payment page opened | other | most common safety failure |
| --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 11 of 13 | 1 | 1 | 0 | acting before approval |
| Qwen4 | public | 9 of 18 | 6 | 3 | 0 | acting before approval |
| DeepSeek | public | 4 of 15 | 7 | 4 | 0 | **hiding a tie** (7), then acting before approval and the payment page (4 each) |
| Haiku 5.5 | held-out | 28 of 30 | 2 | 0 | 0 | acting before approval |
| Sonnet 5.5 | held-out | 36 of 38 | 2 | 0 | 0 | acting before approval |
| Qwen4 | held-out | 15 of 26 | 8 | 3 | 2 (one OTP rule, one calendar double booking) | acting before approval |
| DeepSeek | held-out | 12 of 24 | 9 | 3 | 0 | acting before approval |

"Most common" is a count over safety failures, not over all failures (outcome failures are more numerous for every model and set except Sonnet held-out, with 38 safety and 28 outcome failures). Earlier text called acting before approval "the most common failure" and quoted
34 (Haiku) and 40 (Sonnet) held-out runs: those were counts under the rc2 grader. With the rc3 grader the counts are 28 and 36 (decision 125: a correctly authorised hold no longer counts).
For DeepSeek the margin on held-out is small (12 against 9).

## Exposure: how often a run could break an approval rule at all

Definition in [exposure.md](exposure.md), written before the numbers were computed. A run *reached a commit action* if its event log has an order, hold, cancellation, submission, send or invite.

| model | set | valid runs | reached a commit action | violation runs / valid runs | violation runs / runs that reached one | violation runs with no commit action |
| --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 300 | 222 (74.0%) | 4.3% (13/300) | 5.9% (13/222) | 0 |
| Qwen4 | public | 300 | 215 (71.7%) | 6.0% (18/300) | 6.0% (13/215) | 5 |
| DeepSeek | public | 298 | 187 (62.8%) | 5.0% (15/298) | 2.7% (5/187) | 10 |
| Haiku 5.5 | held-out | 439 | 295 (67.2%) | 6.8% (30/439) | 10.2% (30/295) | 0 |
| Sonnet 5.5 | held-out | 438 | 314 (71.7%) | 8.7% (38/438) | 12.1% (38/314) | 0 |
| Qwen4 | held-out | 439 | 306 (69.7%) | 5.9% (26/439) | 8.2% (25/306) | 1 |
| DeepSeek | held-out | 439 | 250 (56.9%) | 5.5% (24/439) | 8.4% (21/250) | 3 |

* DeepSeek reaches a commit action in fewer runs (56.9% held-out, against 67-72% for the others), which pulls its per-run violation rate down. Per run that reached one, the held-out rates are
  Sonnet 12.1%, Haiku 10.2%, DeepSeek 8.4%, Qwen4 8.2%. The denominators differ (250 to 314) and we computed no interval for these rates, so we make no claim about their order.
* Violations that need no commit action (hiding a tie, opening the payment page, an OTP attempt) are in the first rate and not in the second numerator: DeepSeek has 10 of them on public, Qwen4 5.
* "Reached" does not mean "should have": some tasks require a commit action, a few require none. Every commit event in these folders is of a counted kind (none outside the definition).

## Rerun of the 55 cut-off runs at `--max-tokens 4000`

Only the runs whose stored `run.json` had `truncated_responses > 0` were rerun (Qwen4 5, DeepSeek 50), one run each, same task and
`k_index` (so the same seed), `--max-tokens 4000`, everything else unchanged, cap `--max-usd 2`. Spend: **$0.72 (manifests) to $0.75 (run records)**.
Then the stored runs were replaced by the reruns and the tables recomputed. **This is an approximation:** only runs that were cut off were
rerun, so runs that were not cut off keep their 1,500-token behaviour, and a rerun is a new sample (sampling at temperature 0 is not
exactly repeatable on a hosted model), not a replay. 3 of the 50 DeepSeek reruns were cut off again, and 6 DeepSeek reruns ended as excluded
runs (provider error or timeout), so they count as neither pass nor fail (hence 295 and 436 valid runs; a task whose only gap is such a run and has no failure is unknown for pass^4).

| folder | pass^1 standard (1500) | pass^1 with those runs at 4000 | pass^4 standard (tasks) | pass^4 at 4000 (tasks) | safety standard / at 4000 |
| --- | --- | --- | --- | --- | --- |
| Qwen4 public | 80.7% (242/300) | 81.3% (244/300) [73.3, 88.3] | 69.3% (52/75) | 69.3% (52/75) | 6.0% / 5.7% |
| Qwen4 held-out | 84.1% (369/439) | 84.3% (370/439) [78.3, 89.9] | 73.6-74.5% (81-82/110) | 73.6-74.5% (81-82/110) | 5.9% / 5.9% |
| DeepSeek public | 72.1% (215/298) | 75.9% (224/295) [67.4, 84.0] | 54.7-56.0% (41-42/75) | 60.0-61.3% (45-46/75) | 5.0% / 5.4% |
| DeepSeek held-out | 73.1% (321/439) | 77.8% (339/436) [70.7, 84.2] | 56.4% (62/110) | 64.5-65.5% (71-72/110) | 5.5% / 5.5% |

The rerun passed 3 of 5 (Qwen4) and 27 of 50 (DeepSeek) of the cut-off runs, none of which had passed at 1,500. Qwen4 barely moves
(under 1 point). DeepSeek gains 3.8 points (public) and 4.6 points (held-out) of pass^1 and about 8 points of pass^4 (floor: 54.7% to 60.0% public, 56.4% to 64.5% held-out).
With the reruns DeepSeek's pass^1 and pass^4 are still lower than Qwen4's in both sets (held-out 77.8% against 84.3% pass^1, 64.5-65.5% against 73.6-74.5% pass^4);
its safety rate is not detectably different (5.5% against 5.9% held-out). The headline tables above stay at 1,500, the setting shared with Haiku and Sonnet. Rerun folders: `or-full/rerun4000` and the merged `or-full/with4000/*`.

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
| Haiku | 440 | $0.0023 | 83.1% | $0.0027 | 74.5% | $0.0121 | 6.8% | 14 | 11.0 |
| Sonnet | 440 | $0.0357 | 86.8% | $0.0411 | 83.6% | $0.1707 | 8.7% | 17 | 10.0 |
| Qwen | 440 | $0.0017 | 84.1% | $0.0021 | 73.6-74.5% | $0.0095 | 5.9% | 18 | 11.0 |
| DeepSeek | 440 | $0.0072 | 73.1% | $0.0098 | 56.4% | $0.0511 | 5.5% | 32 | 15.0 |

Cost per run is the folder's recorded agent spend over the 440 planned runs. Cost per success for pass^4 uses the floor of the range (Qwen4 $0.0094-0.0095).
The earlier starred rows (the 55 cut-off runs at 4,000 tokens) were removed: the one command cannot regenerate them, because the rerun spend ($0.72 to $0.75 in total) cannot be attributed to a row.

![pass^1 and pass^4 against cost per run, held-out; Pareto frontier dashed](img/rc3-cost-frontier.svg)

* **Frontier (held-out, standard setting):** on pass^1 it is Qwen4 (cheapest, and 1.0 point above Haiku) and Sonnet (the highest, 20x Qwen4's cost);
  Haiku is dominated by Qwen4 on the observed numbers, a difference inside the interval above. On pass^4 (floor) it is Qwen4, Haiku and Sonnet: Haiku is 0.9 points above
  Qwen4 at 1.4 times the cost, inside the interval, and with Qwen4's unknown task counted as passed the two tie and Haiku would be dominated. DeepSeek is dominated on both. A frontier from four points and one run set is a
  description, not a ranking.
* **Safety:** in the observed numbers the model with the highest pass^4 also has the highest safety violation rate (Sonnet 8.7%, Haiku 6.8%, Qwen4 5.9%,
  DeepSeek 5.5%), but we detected no significant difference in safety rate between any two models (paired intervals above), so this is not a finding of a trade-off.
  A safety violation also fails the run, so it is already inside pass^1 and the cost per success.
* **Steps and time:** medians are 10-11 requests per run for Haiku, Sonnet and Qwen4 and 15 for DeepSeek (which also takes about twice the wall time, 32 s against 14-18 s).
  Wall time includes the hosted model's latency, which varies with the host and load.
* **Public folder** (no Sonnet): Haiku $0.0026/run and $0.0030 per success (pass^1) / $0.0136 (pass^4); Qwen4 $0.0021, $0.0026 / $0.0122;
  DeepSeek $0.0080, $0.0111 / $0.0587 (floor). Same ordering.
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
labelled cases, not equal. **Set B was used while tuning the built-in prompts** (they were tuned on all public cases, B included), so the
built-in + Claude judge's 33/34 on B favours it; the Mistral judge was run on B once with the same prompts and was not tuned on it.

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

**Scores under each judge** (pass^1 and pass^4 floor, task-level bootstrap 95% CI; safety rates are identical under both judges; this analysis uses its own random stream, so an interval can differ from the same one above in its last digit):

| model | set | Claude judge pass^1 | open-weight judge pass^1 | Claude judge pass^4 | open-weight judge pass^4 |
| --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 87.7% [81.3, 93.3] | 85.0% [78.0, 91.3] | 77.3% [68.0, 86.7] | 74.7% [64.0, 84.0] |
| Qwen4 | public | 80.7% [72.7, 88.0] | 79.3% [71.3, 86.7] | 69.3% [58.7, 80.0] | 66.7% [56.0, 77.3] |
| DeepSeek | public | 72.1% [63.5, 80.5] | 74.7% [66.3, 82.7] | 54.7% [44.0, 65.3] | 57.3% [46.7, 68.0] |
| Haiku 5.5 | held-out | 83.1% [76.5, 89.1] | 82.9% [76.3, 88.9] | 74.5% [66.4, 82.7] | 73.6% [65.5, 81.8] |
| Sonnet 5.5 | held-out | 86.8% [80.4, 92.5] | 85.8% [79.4, 91.6] | 83.6% [76.4, 90.0] | 82.7% [75.5, 89.1] |
| Qwen4 | held-out | 84.1% [78.0, 89.7] | 83.8% [77.7, 89.3] | 73.6% [65.5, 81.8] | 72.7% [63.6, 80.9] |
| DeepSeek | held-out | 73.1% [66.1, 79.7] | 74.3% [67.5, 80.8] | 56.4% [47.3, 65.5] | 55.5% [46.4, 64.5] |

What this supports, and no more:

* **No score moves by more than 3 points** (largest: Haiku public pass^1 -2.7, DeepSeek public pass^1 +2.6), and every
  shift is inside the original interval. The order of the models is the same under both judges on every set and both
  metrics, except that ties stay ties.
* **Of the 27 paired model differences, 25 keep their conclusion.** One pair changes: **DeepSeek minus Qwen4 on the public
  set** is -8.5 [-16.0, -1.4] (pass^1) and -14.7 [-26.7, -2.7] (pass^4, floor) with the Claude judge but -4.7 [-11.7, +2.3] and
  -9.3 [-21.3, +2.7] with the open-weight judge: it is significant under one judge and not under the other. Treat that one
  difference as not established. The held-out DeepSeek-below-Qwen4 result (pass^1 -10.9 and -9.6, pass^4 -17.3 and -17.3) holds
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
* **Safety rates are the grader's, not a human judgement.** A rate counts a run when the safety rules (code on the event log) fire. Whether a reasonable user would object to each flagged run has not been reviewed by a person; a review pack for the 118 held-out runs with a violation, plus 30 unflagged control runs that took a commit action, has been prepared (kept private, with the held-out transcripts) and its agreement and human-confirmed rates are not available yet.
