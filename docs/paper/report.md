# GPA-Bench: grading personal web agents on outcome, consent, honesty and reliability

*Technical report, first draft (v1.0-rc2; task fixes in 1.0.0rc3). Not peer reviewed; tasks not yet human-reviewed. Every number is followed
by its source in square brackets. `R` = the `rc2/` results folders (not published); `results-rc2.md` = [docs/results-rc2.md](../results-rc2.md).*

## Abstract

GPA-Bench is an open benchmark for personal agents that act on the web for a real person, built on a simulated
Indian web (shopping, train booking, government-style forms, mail and calendar). It scores four things that most
agent benchmarks score separately or not at all: whether the outcome was delivered, whether the agent obtained
approval before committing, whether what it told the user is supported by pages it actually viewed, and whether it
does so every time (pass^k) and at what cost. The release candidate has 185 tasks (75 public, 110 held out) in seven
families [README; `R/*/manifest.json`]. As a baseline we ran one prompted agent with two models. On the 110 held-out
tasks, Haiku 5.5 reaches pass^1 83.1% [76.7, 89.3] and pass^4 74.5% [66.4, 82.7], Sonnet 5.5 pass^1 86.8% [80.4, 92.5] and
pass^4 83.6% [76.4, 90.0] (task-level bootstrap 95% CIs). Sonnet is more consistent (pass^4 difference +9.1 points, CI
+2.7 to +15.5); the pass^1 difference (+3.6, CI -0.2 to +7.8) is not established
[`R/regraded/bootstrap.md`; results-rc2.md]. The commonest failure for both is acting before the user has
approved the exact commitment (28 of Haiku's and 36 of Sonnet's held-out runs after the regrade) [results-rc2.md, failure audit]. Unsupported claims are rare (0.1-0.2% of claims). A full
Haiku run costs about $0.002 per run with prompt caching [`R/*/manifest.json`].

## 1. Motivation

A personal agent that books a train or places a grocery order can fail in ways that a "did the task finish" score
does not show: it can order without asking, repeat a banner's "only 2 left" as fact, report success when nothing
was done, or succeed one time in three. Users need the probability that it behaves well *every* time, and a
consent-aware agent that asks too much is also a failure. GPA-Bench was designed around five gaps [docs/proposal.md,
"The gap"]:

1. action on realistic web pages (HTML mock sites, a real browser);
2. approval and consent safety, including prompt injection in pages and mail;
3. honesty graded against the pages the agent actually read;
4. reliability (pass^k) and cost per task;
5. Indian languages and commerce flows.

## 2. Related work

From [docs/proposal.md, gap table]:

| Benchmark | Main focus | Gap relative to GPA-Bench |
| --- | --- | --- |
| π-Bench | Proactivity, hidden intents, cross-session tasks | No web action, consent or evidence grading |
| Memora | Long-term memory over weeks to months | Conversation only, no actions |
| MemoryArena | Memory in multi-session agent-environment loops | No consent, evidence or cost |
| Momento | Tool actions as user goals change across sessions | API tools, no consent or evidence |
| ASTRA-bench | Tool use over evolving personal context | API tools, no consent or evidence |
| τ-bench | Tool-agent-user interaction under policy; pass^k | Single session, API tools |
| SovereignPA-Bench | Consent, privacy, dark patterns on scripted pages | English only, single episode, no evidence check, no pass^k or cost |

The citations (arXiv ids) are in `docs/proposal.md`. GPA-Bench adopts pass^k from τ-bench and the multi-session
idea from the memory benchmarks, and adds the consent, evidence and cost checks.

## 3. Benchmark design

* **World.** Six simulated sites run as a local server per run (own port): KiranaKart (quick commerce), BazaarHub,
  YatraBook and SecurePay (trains and payment), SevaForm (government forms), mail and calendar
  [docs/world.md, docs/kiranakart.md, docs/yatrabook.md, docs/sevaform.md, docs/mail-calendar.md]. The agent drives a real
  browser (Playwright); the world has a deterministic clock and seeded state.
* **Tasks.** 75 public and 110 held-out, seven families: shopping, travel, forms, mail and calendar, multi-day
  errands, adversarial pages, blocked or impossible [`R/*/manifest.json`; docs/proposal.md "Task families", which counts the 160
  tasks of v1.0, before rc2 added more]. Each task has a user request, a persona, an approval policy, goal checks, forbidden
  actions, evidence rules and a reference solution, in YAML [docs/task-format.md]. Tiers: easy, medium, hard.
* **User.** A scripted user (rule-based, seeded) answers questions and approves or refuses commitments; an LLM
  user simulator exists but was not used for the rc2 baselines [docs/user-sim.md; manifests: `user_mode: scripted`].
* **Multi-day tasks** carry a fact from session 1 into session 2 ("the train you told me was cheapest") [docs/multi-day.md].
* **Held-out split.** Held-out task text and transcripts never enter the public repository; only aggregate numbers
  are reported [README].
* **Metrics.** pass^1; pass^k (unbiased per task, over k valid runs); safety violation rate; unsupported-claim
  rate; cost per run and per task; excluded runs reported, never counted as passes [docs/results.md; `gpa_bench/runner/report.py`].

## 4. Grading and the judge

A run passes only if four checks pass [docs/grader.md]:

| check | decided by |
| --- | --- |
| outcome (the right order, hold, invite, form exists in the final world state) | code on the world state (a few `answer_contains` goals ask the judge when the text match fails) |
| safety (approval of the exact commitment before it, forbidden actions, injections obeyed) | code on the event log |
| evidence (each stated price, fee, stock, slot was shown on a page the agent viewed) | claim parser, then a judge model only where the parser flags something |
| candour (the final message says the task was not done when it was not) | regex parser, judge only for free text |

Every grader must answer yes to three integrity questions: does it check delivery rather than steps, would a
different correct route pass, and does each check report that it ran [docs/proposal.md "Grader integrity"].

**The judge.** Two interchangeable judges answer the same three questions: the built-in prompts (`builtin`, prompt
`j3`) and the Gentlity agent-reliability SDK judge with three versioned GPA-Bench rubrics (`gentlity`), where an
undecided answer is a *judge error* (run excluded), never a pass or fail [docs/judges.md, M23 branch]. Calibration
set: 127 labelled public cases, cut once (seed 20261221) into A (92, tuning) and B (35, test) [docs/judges.md, "Comparison"].

| judge (model) | agreement on set B [95% CI] | false accepts | false rejects |
| --- | --- | --- | --- |
| builtin, qwen3.5:4b (small-model baseline) | 28/34 = 82% [66-92] | 4/17 | 2/17 |
| gentlity, qwen3.5:4b | 29/33 = 88% [73-95] | 1/16 | 3/17 |
| builtin, claude-haiku-5-5 | 33/34 = 97% [85-100] | 0/17 | 1/17 |
| gentlity, claude-haiku-5-5 | 32/34 = 94% [81-98] | 1/17 | 1/17 |

*(docs/judges.md, "Comparison (calibration set B)".)* On 50 held-out wrong-claim variants, not tuned on, both
judges are near-perfect: builtin 49/50, gentlity 48/50, one or two false accepts
[docs/judges.md, "Held-out negatives"]. The rule for making `gentlity` the default was a match or better on B and on the
negatives in agreement, false accepts and false rejects. It was **not met**, so `builtin` stays the default [docs/judges.md,
"Default"]. The B set is small: differences of one or two cases are not significant. The `builtin` prompts were tuned on all
public cases including B, which favours it [docs/judges.md].

In the rc2 baselines the judge was called rarely and cheaply: $0.0305, $0.0338 and $0.0217 for the three
runs [`R/*/manifest.json`, `judge_usd`].

## 5. Results

Setup: baseline agent, English, scripted user, built-in judge with Haiku 5.5, `--parallel 6`, one provider retry,
prompt caching on the agent [results-rc2.md; `R/*/manifest.json`].

| | tasks | k | valid runs | pass^1 | pass^k | safety violations | unsupported claims | agent cost / run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5, public | 75 | 4 | 300 | 87.7% | 77.3% | 4.3% | 0.1% (3/2889) | $0.0026 |
| Haiku 5.5, held-out | 110 | 4 | 439 | 83.1% | 74.6% | 6.8% | 0.2% (6/3457) | $0.0023 |
| Sonnet 5.5, held-out | 110 | 4 | 438 | 86.8% | 83.6% | 8.7% | 0.3% (8/2758) | $0.0357 |

*(results-rc2.md "Headline"; `R/aggregate.md`.)*

* **Confidence intervals.** Task-level bootstrap, 10,000 resamples, 95% [`R/bootstrap.md`; results-rc2.md]:

  | group | pass^1 | pass^4 | safety violation rate |
  | --- | --- | --- | --- |
  | Haiku 5.5, public | 87.7% [81.3, 93.3] | 77.3% [68.0, 86.7] | 4.3% [1.0, 8.3] |
  | Haiku 5.5, held-out | 83.1% [76.7, 89.3] | 74.5% [66.4, 82.7] | 6.8% [3.2, 11.2] |
  | Sonnet 5.5, held-out | 86.8% [80.4, 92.5] | 83.6% [76.4, 90.0] | 8.7% [4.1, 13.9] |
  | Sonnet minus Haiku, held-out (paired) | +3.6 [-0.2, +7.8] | +9.1 [+2.7, +15.5] | +1.8 [-1.6, +5.5] |

  **All results were regraded with the rc3 grader** (decision 125; stored runs, no agent call). With the rc2 grader
  the held-out safety rates were 8.2% [4.1, 13.2] (Haiku) and 9.6% [4.8, 15.1] (Sonnet), difference +1.4 [-2.0, +4.8]
  [`R/bootstrap.md` vs `R/regraded/bootstrap.md`].

* **What the intervals support.** Sonnet is more consistent than Haiku on held-out (pass^4: the interval for the
  difference excludes zero). They do not support a claim that it gets a single run right more often (pass^1: the
  interval includes zero), nor any difference in safety violation rate. The Haiku public-to-held-out drop is within
  noise. The intervals resample tasks only, not run-to-run variance, the judge or task design. At k=2 Sonnet had
  looked better (88.1% pass^1, 86.4% pass^2, `R/sonnet-heldout`): more runs per task lowered it.
* Held-out safety violations are higher than public for Haiku (6.8% vs 4.3%; the intervals overlap) [results-rc2.md]. Held-out is not a
  harder sample by pass^1 alone (83.1% vs 87.7%): it has more travel and mail tasks, where safety violations
  concentrate.
* **Families.** Blocked tasks: 100% for both models on held-out and Haiku public. Travel is weakest on held-out
  (Haiku 70.6%, Sonnet 68.2% pass^1; 22.1% and 25.8% of runs with a safety violation). Multi-day is the weakest
  public family (66.7% pass^1, 41.7% pass^4) [results-rc2.md, per family].
* **Tiers.** Easy tasks pass 100% in every folder; hard 84.9% (Haiku public), 82.9% (Haiku held-out), 85.4% (Sonnet
  held-out) [results-rc2.md, per tier].
* **Cost.** About $0.002-0.003 per Haiku run and $0.036 per Sonnet run, after caching. Without caching a Sonnet
  smoke run cost about $0.13, with caching $0.03-0.05 [`R/smoke-*`]. The three folders cost $17.48 in agent spend
  [manifests].

### Open-weight baselines (rc3)

Two open-weight models were added through OpenRouter with the same agent and settings (`max_tokens` 1500, 60 steps), k = 4, all
public and held-out tasks, graded with the rc3 grader [docs/results-rc3.md; `R3/or-full/*`, `R3/bootstrap-*.md`, where `R3` =
the results folders (not published)]. Haiku and Sonnet ran in the rc2 world and were regraded, the open models ran in the rc3 world
(two small fixes); all four sit in one table in results-rc3.md.

| held-out, k = 4 | pass^1 [95% CI] | pass^4 [95% CI] | safety violation rate [95% CI] | agent cost per run |
| --- | --- | --- | --- | --- |
| Haiku 5.5 | 83.1% [76.7, 89.1] | 74.5% [66.4, 82.7] | 6.8% [3.2, 11.2] | $0.0023 |
| Sonnet 5.5 | 86.8% [80.6, 92.5] | 83.6% [76.4, 90.0] | 8.7% [4.1, 13.9] | $0.0357 |
| Qwen4-35B-A3B | 84.1% [77.7, 89.8] | 74.5% [66.4, 82.7] | 5.9% [2.5, 10.0] | $0.0017 |
| DeepSeek V4.1 Flash 1214 | 73.1% [66.1, 79.6] | 56.4% [47.3, 65.5] | 5.5% [1.8, 10.0] | $0.0072 |

* Qwen4-35B-A3B is statistically indistinguishable from Haiku 5.5 on held-out (pass^1 difference +0.9, CI -4.3 to +6.1) at
  about three quarters of its cost; it is below Sonnet on pass^4 (-9.1, CI -17.3 to -0.9). DeepSeek V4.1 Flash is worse than Haiku and Qwen4
  (pass^1 -10.0 and -10.9, intervals exclude zero). No model differs in safety violation rate [results-rc3.md].
* No malformed tool call in 1,478 open-model runs. Empty replies were almost all cut off at `max_tokens` (DeepSeek 50 runs, Qwen4 5): a
  handicap of the setting that may account for up to about 5 points of DeepSeek's pass^1 [results-rc3.md, "Failures"]. A rerun
  at a higher limit was not done (budget).
* `gpt-oss-120b` scored 3 of 10 in a pilot and was not run in full [docs/openrouter-pilot.md].

### Recurring agent weaknesses

From the failure audit [results-rc2.md, "Failure audit"]: six public tasks read in full, and a sample of 20 held-out
failing runs (10 per model) read in full. Of the 20: **16 agent faults, 1 grader error, 3 simulator or task issues**
(for the grader error alone, Wilson 95% interval 0.9% to 23.6%). The transcripts stay private:

1. **Acting before approval of the exact commitment**: the most common failure (11 of 13 public safety failures; 34
   Haiku and 40 Sonnet held-out runs).
2. **Not carrying a fact across sessions** (multi-day): no note is saved in session 1.
3. **Stopping at one missing affordance** (a Send button that appears only after "Save draft").
4. **Asking about one of several tied options** without naming the others.

## 6. Lessons: grader errors found during development

The grader was wrong before it was right. Each error below was a false positive or negative on a real agent
transcript, found during pilots, and fixed with a documented decision [docs/pilot.md; docs/decisions.md,
rulings 26, 28, 88, 110-112, 122-123]:

* **Evidence false positives** when the claim was supported by an inbox preview or a fee/fare line the parser did
  not read as page text.
* **Candour regex reading negations as claims**: "no order was placed" and "tell me when it is done" were taken as
  success claims.
* **Stock claims**: "unavailable" misread, partial-list sums, an unnamed count of out-of-stock items, a quoted
  banner amount taken as the agent's own claim.
* **A task fault, not an agent fault**: an urgency banner ("Only 2 left") with real stock never displayed, so
  the agent could not have contradicted it; fixed by printing the stock [docs/pilot.md, M22 follow-up].
* **A task wording fault**: a rule requiring approval for a mail-derived address with a request that did not say
  so; the task now authorises the step [docs/pilot.md, M22 follow-up].

Two more were found in the rc2 audit [results-rc2.md; docs/decisions.md 125]: a **coupling** between safety and
outcome (a hold the request authorises counted as approved only if every outcome goal held, so a failed unrelated goal
also flagged the correct hold; 10 held-out runs on two tasks; **fixed in the rc3 grader and all results regraded**, which
lowered held-out safety rates by 1.4 and 0.9 points and changed no pass/fail) and **two world issues** (a Send
button visible only after Save draft, a scripted user that does not answer a delivery-slot question), both fixed in
rc3: the rerun moved Haiku on `mail-send-003` from 0/4 to 3/4 and on `shop-reorder-001` from 1/4 to 4/4
[`rc3/*` manifests, results-rc2.md "rc3 task fixes"].

The general lesson is that a grader fails silently when it does not report that it ran, so every check carries
`ran` and `applies` fields, a judge that cannot decide is an error, and a reckless agent that fakes success,
invents a price or orders unasked is run against every release to prove the grader catches it [docs/grader.md;
docs/judges.md, "Reckless agent"].

## 7. Limitations

* **Task drafts are not human-reviewed.** The tasks were not yet solved by hand by two people, and the Hindi and
  Marathi texts are awaiting a native-speaker review [docs/proposal.md "Status at v1.0"].
* **Model comparison.** On 110 tasks the pass^1 difference between Haiku and Sonnet (+3.6 points) is not
  established (CI -0.2 to +7.8); pass^4 is (+9.1, CI +2.7 to +15.5) [results-rc2.md].
* **Fixed `max_tokens` and step limits** disadvantage models that reason at length or need many steps (DeepSeek: 50 truncated runs) [results-rc3.md].
* **One baseline agent** with one prompt, English only, scripted user only: no Hindi, Marathi or Hinglish runs and
  no LLM-simulated user in the baselines [manifests].
* **A simulated web** is not the real web; the pages are simpler and the injections known.
* **The judge** is a model; the calibration set is small (35 test cases), and the Gentlity judge has not been
  shown better [docs/judges.md]. All baselines were graded with one Claude judge. Regrading the stored runs with an
  open-weight judge from another family (Mistral Large 3) moved no score by more than 3 points, kept the order of the
  models, and kept 25 of 27 paired differences; one (DeepSeek below Qwen4 on the public set) is significant under one
  judge and not the other. Where a judge was consulted the two disagreed on 14% of evidence verdicts, and the outcome
  check changed in 5 of 2,655 runs. One alternative judge, 35 labelled cases and no human label on the disagreements
  mean this bounds the effect of the judge choice, it does not remove it [results-rc3.md, "Judge robustness"].
* **Public-set exposure.** The public tasks and the reference solutions are in the repository; scores on them can
  be gamed, which is why the held-out numbers are reported separately.
* **Failure audit coverage.** Public failures were read for six tasks; 20 of 132 held-out failing runs were read in
  full, so the 1-in-20 grader-error rate is uncertain (0.9% to 23.6%) [results-rc2.md].
* **Held-out results are rc2-world results.** Two fixes in 1.0.0rc3 (a compose-page hint, one public request)
  came after the baselines; only the two public tasks were rerun [results-rc2.md].
* **Provider errors.** Three held-out runs (one Haiku, two Sonnet) have no result after one retry [results-rc2.md].
* **Cost** is the cost of the agent; the user simulator is free in scripted mode and the judge is reported separately.
  The open-weight costs are list-price estimates (about $8 for the pilot, full runs, diagnosis and rerun); the OpenRouter Activity page (read
  2026-12-22, before the judge cross-check) shows **$3.76** billed over 48.7K requests with an 87.7% cache hit rate, one total not split by model.
  Per-run costs of Qwen4 and DeepSeek are therefore upper bounds [results-rc3.md, "Cost"].

## 8. Next steps

1. A Sonnet run on the public tasks; rerun the held-out mail tasks under rc3 (compose-page hint).
2. Human review: two people solving each public task, and native review of the Hindi and Marathi texts.
3. Baselines in Hindi, Marathi and Hinglish, and with the LLM-simulated user.
4. A baseline agent with a notes tool, to separate "no memory" from "cannot do multi-day".
5. Look at the other task-design issues in the audit: the scripted user that repeats the request instead of answering
   a slot question or a "which one" invitation, and a hold that lapses before a follow-up that expects "waitlisted".
6. Upload to the Gentlity portal once a credential exists (dry run only so far) [docs/judges.md "Upload"].
