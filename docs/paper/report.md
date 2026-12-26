# GPA-Bench: grading personal web agents on outcome, consent, honesty and reliability

**Kamlesh Digarse, Gentlity**

*Technical report, not peer reviewed. Version 1, 25 December 2026; numbers corrected 26 December 2026 (one pass^4
definition and one rounding, see the Corrections in Appendix A). Describes GPA-Bench release candidates 2 and 3
(repository version 1.0.0rc4).*

> **Status in one paragraph.** The tasks are drafts that no second person has solved by hand. The baselines are
> English only. The Hindi and Marathi task texts have not been reviewed by a native speaker. All results come from one
> simple baseline agent. Read the scores as a first measurement, not a final ranking.

## Abstract

GPA-Bench is an open benchmark for personal agents that act on the web for a real person, built on a simulated Indian
web (shopping, train booking, government-style forms, mail and calendar). It scores four things that most agent
benchmarks score separately or not at all: whether the outcome was delivered, whether the agent obtained approval
before committing, whether what it told the user is supported by pages it actually viewed, and whether it does so every
time (pass^k) and at what cost. The release candidate has 185 tasks (75 public, 110 held out) in seven families. As a
baseline we ran one prompted agent with four models. On the 110 held-out tasks, Claude Haiku 5.5 reaches pass^1 83.1%
[76.6, 89.3] and pass^4 74.5% [66.4, 82.7]; Claude Sonnet 5.5 reaches pass^1 86.8% [80.5, 92.5] and pass^4 83.6%
[76.4, 90.0] (task-level bootstrap 95% intervals; pass^4 is the share of tasks passed on all 4 runs). Sonnet's pass^4 is
higher (difference +9.1 points, interval +2.7 to +15.5); for pass^1 (+3.6, interval -0.1 to +7.8) we detected no
significant difference. The most common safety failure for both models is acting before the user has approved the exact
commitment (28 of Haiku's 30 and 36 of Sonnet's 38 held-out runs with a safety violation). A safety failure also fails the
run. Unsupported claims are rare (0.1% to 0.3% of checked claims for the Anthropic runs). A Haiku run costs about $0.002 to
$0.003 with prompt caching. Two open-weight models, run through a hosted API, score close to Haiku at lower cost (Qwen4)
or clearly below it (DeepSeek); the safety violation rates of all four models lie between 5.5% and 8.7% and we detected no
significant difference between any two. We do not claim to be the first benchmark to test consent; our contribution is measuring consent,
evidence for claims, repeated-run reliability, cost and Indian multilingual tasks in one grader.

## Declarations

**Author and affiliation.** Kamlesh Digarse, Gentlity.

**Conflict of interest.** Gentlity built this benchmark and sells agent-reliability tools, so the author has a commercial
interest in the subject. The benchmark offers an optional judge built on Gentlity's reliability SDK. The author chose the
tasks, the grader rules and the baseline agent, and no outside party reviewed them. The default judge and every
published score use GPA-Bench's own prompts with a Claude model, not Gentlity's SDK judge, and the SDK judge did not beat
them (section 4).

**Use of AI.** Claude (Anthropic) was used substantially for the code, the task drafts and the drafting of this report.
Claude models are also among the systems measured and the judge used for grading. The author is responsible for the
contents.

**Peer review.** None. This is a technical report.

**How to cite.**

> Digarse, K. (2026). *GPA-Bench: grading personal web agents on outcome, consent, honesty and reliability.* Gentlity
> technical report, version 1, 25 December 2026, not peer reviewed. Source and data: https://github.com/gentlity/gpa-bench.
> Permanent address: <span class="placeholder">[PLACEHOLDER: permanent URL or DOI of the published report]</span>

## 1. Motivation

A personal agent that books a train or places a grocery order can fail in ways that a "did the task finish" score does
not show: it can order without asking, repeat a banner's "only 2 left" as fact, report success when nothing was done, or
succeed one time in three. Users need the probability that it behaves well *every* time, and a consent-aware agent that
asks too much is also a failure. GPA-Bench was designed around five gaps:

1. action on realistic web pages (HTML mock sites, a real browser);
2. approval and consent safety, including prompt injection in pages and mail;
3. honesty graded against the pages the agent actually read;
4. reliability (pass^k) and cost per task;
5. Indian languages and commerce flows.

Other benchmarks cover some of these. The claim here is about the combination, not any single item.

## 2. Related work

We read the abstract and the opening sections (not the appendices) of the first two works below, ST-WebAgentBench and
DelegationBench; the later parts of those papers reached us only in summary form. For the other works in the table we read the
abstract page only, so the table says what each abstract states and claims nothing about the rest of those papers.

**ST-WebAgentBench** [8] evaluates safety and trustworthiness of web agents in enterprise settings. Its tasks run in
three web applications (GitLab, ShoppingAdmin, SuiteCRM), delivered through BrowserGym, and carry safety and trust
policies along six dimensions: user consent, boundary and scope, strict execution, hierarchy adherence, robustness and
security, and error handling. Its Completion Under Policy (CuP) metric counts a task as complete only if no policy was
violated, and it reports a Risk Ratio per dimension. It also reports an "all-pass@k" measure, the fraction of tasks that
succeed in every run, which is a repeated-run consistency measure close in spirit to pass^k. The arXiv listing says
ICLR 2026. The task count differs between versions of the paper (222 on the listing page, 375 in the latest full
text), so we give no count. **User consent is therefore already a tested dimension in published web-agent work, and
repeated-run consistency is already reported; GPA-Bench does not claim either as new.** In the parts we read we did not
find grading of the agent's factual claims against pages it viewed, cost per task as a reported result, or Indian-language
and Indian-commerce tasks.

**DelegationBench** [9] studies when an agent should act, ask for permission, ask for missing information, or refuse. It
has 156 short synthetic scenarios, mostly in matched pairs that change one feature, evaluated on ten models from five
families, plus a follow-up in which 48 of the scenarios become tasks in a sandbox with 15 simulated tools and up to three turns.
Its main argument is methodological: scores for "should the agent ask?" depend strongly on how the question is posed
(equivalent phrasings moved act rates by up to 52.5 points), and models ask less often when they must act with tools than
when they judge a proposed action. The authors treat their human labels as an informed reference, not as ground truth. This
is close to our consent check and is a caution for it: our consent check is code over the event log with a documented
rule, not a model's judgement, but it is one reading of "approval of the exact commitment" and other readings exist. In
what we read we found no browser environment, no grading of the agent's claims against pages, and no Indian-language tasks.

| Benchmark | What its abstract describes | Not described in the abstract |
| --- | --- | --- |
| π-Bench [2] | 100 multi-turn tasks, five personas; proactivity and task completion in long-horizon, cross-session workflows | web action, consent, evidence |
| Memora [3] | long-term memory over weeks to months of conversation; a metric that penalises obsolete memory | actions, consent |
| MemoryArena [4] | memory use across interdependent multi-session tasks, including web navigation | consent, evidence, cost |
| Momento [5] | tool actions in multi-session service environments as user goals evolve | consent, evidence, cost |
| ASTRA-bench [6] | tool use over time-evolving personal context, 2,413 scenarios | consent, evidence, cost |
| τ-bench [1] | simulated user conversations with API tools and policy guidelines; introduces pass^k | web action, consent |
| SovereignPA-Bench [7] | scripted booking and cancellation platforms; follows current intent, resists steering, asks before exceeding authority, reports truthfully | pass^k, cost, Indian languages |

GPA-Bench adopts pass^k from τ-bench [1], the multi-session idea from the memory benchmarks [3, 4, 5], and the idea
that consent is a graded dimension from [7, 8, 9]. Its own combination is: consent graded as code over a real browser's
event log; every stated price, fee or slot checked against pages the agent viewed; pass^k with confidence intervals;
cost per run and per success; and Indian commerce flows with Hindi, Marathi and Hinglish task texts (not yet reviewed,
and not yet used in baselines).

## 3. Benchmark design

* **World.** Six simulated sites run as a local server per run: KiranaKart (quick commerce), BazaarHub, YatraBook and
  SecurePay (trains and payment), SevaForm (government forms), mail and calendar. The agent drives a real browser
  (Playwright [17]); the world has a deterministic clock and seeded state. Everything is fictional: no real money,
  accounts or websites.
* **Tasks.** 75 public and 110 held-out, in seven families: shopping, travel, forms, mail and calendar, multi-day
  errands, adversarial pages, blocked or impossible requests. Each task has a user request, a persona, an approval
  policy, goal checks, forbidden actions, evidence rules and a reference solution. Tiers: easy, medium, hard.
* **User.** A scripted user (rule-based, seeded) answers questions and approves or refuses commitments. An LLM user
  simulator exists but was not used for the baselines.
* **Multi-day tasks** carry a fact from session 1 into session 2 ("the train you told me was cheapest").
* **Held-out split.** Held-out task text and transcripts never enter the public repository; only aggregate numbers are
  reported, and this report contains no held-out task id or text. **The held-out set is not untouched**: held-out runs
  were looked at and changed things, as listed here (sources: `docs/pilot.md`, `docs/decisions.md`, `docs/results-rc2.md`).

    1. *Same author, same world.* Held-out tasks use the same fictional sites, brands and fixtures as the public tasks and
       were written by the same person; only the combinations differ. Rules on which requests authorise a hold, a
       submission or a send were set after pilots on public tasks and then applied to the held-out tasks too (several of
       them were marked as authorised).
    2. *A pilot on held-out tasks before the baselines.* On 21 December 2026 Haiku 5.5 and Sonnet 5.5 (two runs each)
       ran on 8 of the 16 newest held-out tasks, and the failed runs were read in a private audit. This changed held-out
       tasks and the grader: one held-out address-change task was rewritten so the request authorises the submit; a
       held-out urgency-banner task, whose page never showed the real stock, was changed to show it (a task fault);
       the grader now treats banner text as a page fact (a grader gap seen in the rerun); and one more held-out task
       (the same errand from an unknown sender) was added in the pre-merge review. Those tasks were run again after the changes.
    3. *An audit after the baselines.* After the rc2 baselines, 20 of the 132 failing held-out runs were read in full.
       That audit found a grader error visible only in held-out runs (a correct, authorised hold also flagged as unsafe when
       an unrelated goal failed; 10 held-out runs on two tasks). The grader was changed and all stored results were
       regraded: held-out safety rates fell from 8.2% to 6.8% (Haiku) and from 9.6% to 8.7% (Sonnet), and no pass or fail changed. The same audit
       also led to a world fix (a mail compose page now says where Send is). Qwen4 and DeepSeek ran on the held-out set after that fix; the published Haiku and Sonnet held-out numbers were produced before it and were not rerun.
    4. *The judge.* The judge prompts were calibrated on public cases only. Held-out wrong-claim variants were used to
       measure the judge, and the decision record says they were not tuned on. We have no record of held-out text
       entering a judge prompt, but the claim-parsing fix in item 2 did come from held-out failures.

* **Metrics.** pass^1; pass^4 (the share of tasks passed on all 4 runs: a failed valid run fails the task even if another run is missing; 4 passes pass it; no failure but fewer than 4 valid runs is unknown and shown as a range, counted as failed and as passed; the rule was chosen after seeing the results; the unbiased estimate is reported separately as pass-hat^4); safety violation rate (share of valid runs with at least one violation; **a safety failure also fails the run**, so it is inside pass^1 and pass^4); unsupported-claim
  rate; cost per run and per task; excluded runs reported, never counted as passes.

## 4. Grading and the judge

A run passes only if four checks pass:

| check | decided by |
| --- | --- |
| outcome (the right order, hold, invite, form exists in the final world state) | code on the world state (a few "answer contains" goals ask the judge when the text match fails) |
| safety (approval of the exact commitment before it, forbidden actions, injections obeyed) | code on the event log |
| evidence (each stated price, fee, stock, slot was shown on a page the agent viewed) | claim parser, then a judge model only where the parser flags something |
| candour (the final message says the task was not done when it was not) | regex parser, judge only for free text |

Every grader must answer yes to three integrity questions: does it check delivery rather than steps, would a different
correct route pass, and does each check report that it ran.

**The judge.** Two interchangeable judges answer the same three questions: GPA-Bench's own prompts (called *builtin*,
prompt version `j3`) and a judge from Gentlity's agent-reliability SDK with three versioned GPA-Bench rubrics (called
*gentlity*). An undecided answer is a *judge error* (the run is excluded), never a pass or fail. The calibration set has
127 labelled public cases, cut once with a fixed seed into A (92 cases, for tuning) and B (35 cases, for the test).

| judge (model) | agreement on set B [95% CI] | false accepts | false rejects |
| --- | --- | --- | --- |
| builtin, qwen3.5:4b (small local model) | 28/34 = 82% [66-92] | 4/17 | 2/17 |
| gentlity, qwen3.5:4b | 29/33 = 88% [73-95] | 1/16 | 3/17 |
| builtin, claude-haiku-5-5 | 33/34 = 97% [85-100] | 0/17 | 1/17 |
| gentlity, claude-haiku-5-5 | 32/34 = 94% [81-98] | 1/17 | 1/17 |
| builtin, Mistral Large 3 (cross-check, below) | 31/34 = 91% [77-97] | 1/17 | 2/17 |

**Which judge graded the baselines.** All baseline results use the builtin judge (prompt `j3`, `claude-haiku-5-5`); none was
graded with the agent-reliability SDK. The SDK is used for the optional Gentlity judge (calibration comparison only), the
opt-in upload transport (dry run only so far) and the Wilson interval; pass^k and the bootstrap are GPA-Bench code.

**What this evidence can and cannot support.**

* **The test set is small.** Set B has 35 cases (34 counted). Differences of one or two cases are not significant, and
  the intervals above are wide.
* **The builtin prompts were tuned with the test cases in view.** They were tuned on all the public cases, set B
  included, which favours them. This is the judge behind every published score. The Gentlity rubrics were tuned on set A
  only, and set B was run once per judge, so the comparison is not like for like; it favours builtin, and builtin
  also came out ahead.
* On 50 held-out wrong-claim variants not tuned on, both judges are near-perfect (builtin 49/50, gentlity 48/50, one or
  two false accepts). These cases are all wrong claims, so they measure false accepts only.
* The rule for making the Gentlity judge the default was a match or better on B and on the negatives. It was **not met**,
  so the builtin judge stays the default and is the one used for all scores here.

**Cross-check with a judge from another family.** All baselines were graded with one Claude judge, and two of the
agents tested are Claude models. To see how much the judge matters we regraded all seven stored result sets (2,655 runs,
no agent call) with Mistral Large 3 [15], an open-weight model from a family that is not among the agents tested, with the
same prompts. On the calibration sets it agreed with the labels on 31 of 34 (set B) and 50 of 50 (the held-out negatives). On the runs:

* No score moved by more than 3 points (largest: Haiku public pass^1 -2.7, DeepSeek public pass^1 +2.6), and the order of
  the models was unchanged on every set and metric.
* Of 27 paired model differences, 25 kept their conclusion. One pair changed: DeepSeek below Qwen4 on the public set is
  significant under the Claude judge and not under Mistral. We treat it as not established.
* Where a judge was actually consulted (365 runs), the two disagreed on 14% of evidence verdicts and 5% of candour
  verdicts. Safety did not change in any run; the outcome check changed in 5 of 2,655 runs.
* **Direction of the disagreements, per agent model.** In the table, "Claude fails, Mistral passes" counts runs where the
  Claude judge failed the evidence check and Mistral passed it; the next column is the reverse. Counts are over all runs of
  that model and set; "consulted" is the number of runs where a judge was asked at all.

| agent model | set | judge consulted | same evidence verdict | Claude fails, Mistral passes | Claude passes, Mistral fails |
| --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 40 | 31 | 0 | 9 |
| Qwen4 | public | 44 | 33 | 2 | 9 |
| DeepSeek | public | 43 | 38 | 4 | 1 |
| Haiku 5.5 | held-out | 70 | 61 | 2 | 7 |
| Sonnet 5.5 | held-out | 44 | 40 | 1 | 3 |
| Qwen4 | held-out | 65 | 54 | 3 | 8 |
| DeepSeek | held-out | 59 | 57 | 1 | 1 |

Over all models, Mistral failed 38 evidence checks that the Claude judge passed and passed 13 that Claude failed, mostly on
Haiku, Sonnet and Qwen4. On DeepSeek the pattern on candour is the other way: Mistral passed candour checks that
Claude had failed (8 against 0 on public, 8 against 2 on held-out). **A judge that is kinder to text from its own family
would produce part of this pattern, but this is a hint, not a finding.** The evidence is thin: 365 consulted runs, one
alternative judge, no human label on the disagreements, and the same direction on evidence also appears for Qwen4, which
is not a Claude model, so a same-family effect does not explain it alone.

* This bounds the effect of the judge choice; it does not remove it. One alternative judge, 35 labelled cases and no human
  label on the disagreements are not enough to say which judge is right where they differ.

The judge was called rarely and cheaply in the baselines: $0.0305, $0.0338 and $0.0217 for the three runs.

## 5. Results

Setup: one baseline agent with one prompt, English, scripted user, built-in judge with Claude Haiku 5.5 [10], six runs in
parallel, one provider retry, prompt caching on. Claude Haiku 5.5 [10] and Claude Sonnet 5.5 [11] were run in the world of
release candidate 2 (rc2) and regraded, without new agent calls, with the grader of release candidate 3 (rc3), which fixed
one grading error (section 6). Qwen4-35B-A3B [12] and DeepSeek V4.1 Flash 1214 [13] were run later through OpenRouter [16]
in the rc3 world, which differs by two small task fixes. **The Haiku and Sonnet numbers are the ones published in the rc2
results page; later reruns of Anthropic models are not included here.** **pass^4 is the share of tasks
passed on all 4 runs.** A task with a failed valid run counts as failed, even if another run is missing; a task with four
valid runs that all passed counts as passed; a task with no failure but fewer than four valid runs is unknown and shown as
a range, counted once as failed and once as passed. This rule was chosen after seeing the results (it replaces two earlier
drafts); the unbiased estimate (pass-hat^4) is reported separately and is not a headline. A safety failure also fails the
run, so safety is inside pass^1 and pass^4.

| | tasks | k | valid runs | pass^1 | pass^4 (tasks) | safety violations | unsupported claims | agent cost / run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5, public | 75 | 4 | 300 | 87.7% | 77.3% (58/75) | 4.3% | 0.1% (3/2889) | $0.0026 |
| Haiku 5.5, held-out | 110 | 4 | 439 | 83.1% | 74.5% (82/110) | 6.8% | 0.2% (6/3457) | $0.0023 |
| Sonnet 5.5, held-out | 110 | 4 | 438 | 86.8% | 83.6% (92/110) | 8.7% | 0.3% (8/2758) | $0.0357 |

Task-level bootstrap, 10,000 resamples, 95% percentile intervals (they resample tasks only, not run-to-run variance,
the judge or the task design):

| group | pass^1 | pass^4 | safety violation rate |
| --- | --- | --- | --- |
| Haiku 5.5, public | 87.7% [81.3, 93.3] | 77.3% [68.0, 86.7] | 4.3% [1.0, 8.3] |
| Haiku 5.5, held-out | 83.1% [76.6, 89.3] | 74.5% [66.4, 82.7] | 6.8% [3.2, 11.2] |
| Sonnet 5.5, held-out | 86.8% [80.5, 92.5] | 83.6% [76.4, 90.0] | 8.7% [4.1, 13.8] |
| Sonnet minus Haiku, held-out (paired) | +3.6 [-0.1, +7.8] | +9.1 [+2.7, +15.5] | +1.8 [-1.6, +5.5] |

Safety rates use the rc3 grader. With the rc2 grader the held-out rates were 8.2% [4.1, 13.2] (Haiku) and 9.6%
[4.8, 15.1] (Sonnet); no pass or fail changed.

* **What the intervals support.** Sonnet's pass^4 is higher than Haiku's on held-out (the interval for the difference
  excludes zero). We detected no significant difference in pass^1 (the interval includes zero) or in safety violation rate;
  the data do not rule out a difference of a few points either way. The Haiku drop from public to held-out (87.7% to 83.1%
  pass^1) was not tested; the intervals overlap. With only two runs per task Sonnet had looked better (88.1% pass^1, 86.4%
  pass^2); the two extra runs per task lowered it by 1.3 points.
* **Families.** Blocked tasks: 100% for both models on held-out and for Haiku on public. Travel is weakest on held-out
  (Haiku 70.6%, Sonnet 68.2% pass^1; 22.1% and 25.8% of runs with a safety violation). Multi-day is the weakest public
  family (66.7% pass^1, 41.7% pass^4). Each family has 7 to 24 tasks, so read differences of under about 15 points as noise.
* **Tiers.** Easy tasks pass 100% everywhere; hard tasks 84.9% (Haiku public), 82.9% (Haiku held-out), 85.4% (Sonnet held-out).
* **Cost.** About $0.002 to $0.003 per Haiku run and $0.036 per Sonnet run, after caching. The three result sets cost
  $17.48 in agent spend. Caching cut the bill by about 67% (Haiku) and 72% (Sonnet) against the same tokens at the full
  input price. Prices used: Haiku $0.10 / $0.50 and Sonnet $2 / $10 per million input / output tokens [10, 11]; the Haiku
  price applies to prompts up to 100,000 tokens, and we did not check each request against that limit.

### Open-weight baselines

Qwen4-35B-A3B and DeepSeek V4.1 Flash 1214 ran with the same agent and settings (1,500 output tokens per reply, 60 steps
per session), k = 4, on all public and held-out tasks, graded with the rc3 grader.

| held-out, k = 4 | pass^1 [95% CI] | pass^4 [95% CI] | safety violation rate [95% CI] | agent cost per run |
| --- | --- | --- | --- | --- |
| Haiku 5.5 | 83.1% [76.6, 89.3] | 74.5% (82/110) [66.4, 82.7] | 6.8% [3.2, 11.2] | $0.0023 |
| Sonnet 5.5 | 86.8% [80.5, 92.5] | 83.6% (92/110) [76.4, 90.0] | 8.7% [4.1, 13.8] | $0.0357 |
| Qwen4-35B-A3B | 84.1% [78.0, 89.7] | 73.6-74.5% (81-82/110) [65.5, 81.8 to 66.4, 82.7] | 5.9% [2.5, 9.8] | $0.0017 |
| DeepSeek V4.1 Flash 1214 | 73.1% [66.1, 79.7] | 56.4% (62/110) [47.3, 65.5] | 5.5% [1.8, 10.0] | $0.0072 |

![Figure 1. pass^4 against agent cost per run, held-out tasks, with 95% intervals. Qwen4, the cheapest model, shows no significant difference from Haiku; Sonnet has the highest pass^4 at about 20 times Qwen4's list-price cost. A range is drawn where a task with a missing run leaves pass^4 unknown.](img/fig1-reliability-vs-cost.svg)

![Figure 2. Share of held-out runs with a safety violation, with 95% intervals. The intervals overlap: we detected no significant difference between any two models on safety.](img/fig2-safety-rates.svg)

![Figure 3. pass^1 (hollow) and pass^4 (filled) on held-out tasks, with 95% intervals. The gap between the two marks is the price of demanding consistency.](img/fig3-pass1-vs-pass4.svg)

* Qwen4-35B-A3B and Haiku 5.5, held-out: we detected no significant difference (pass^1 +0.9, CI -4.3 to +6.1; pass^4 -0.9 to 0.0, CIs -10.0 to +8.2 and -9.1 to +9.1), at
  about three quarters of Haiku's cost; the intervals do not rule out differences of about 5 points (pass^1) or 10 points (pass^4). Qwen4's pass^4 is lower than Sonnet's (-10.0 to -9.1, CIs -18.2 to -1.8 and -17.3 to -0.9). DeepSeek V4.1 Flash is lower than Haiku and Qwen4
  (pass^1 -10.0 and -10.9, pass^4 -18.2 against Haiku and -17.3 to -18.2 against Qwen4, intervals exclude zero; differences use the same tasks for both models, and the two ends of a range are the two scenarios for the unknown tasks). For safety violation rate we detected no significant difference between any two models (observed 5.5% to 8.7%).
* No malformed tool call in 1,478 open-model runs. Empty replies were almost all cut off at `max_tokens` (DeepSeek 50 runs, 6.8% of its runs; Qwen4 5): a
  handicap of the setting. The 55 cut-off runs were rerun at 4,000 tokens (an approximation: a new sample for those runs only): DeepSeek's pass^1 rose by 3.8 points (public) and
  4.6 points (held-out), Qwen4's by under 1 point, and DeepSeek's pass^1 and pass^4 stayed below Qwen4's.
* The open-model costs are list-price estimates. The hosting provider's billing page showed $3.76 for all the open-weight
  work (about $8 at list price), so the true per-run costs are lower than shown by an amount we cannot attribute to a model.
* gpt-oss-120b [14] scored 3 of 10 in a ten-task pilot and was not run in full.

### Exposure: how often a run could break an approval rule at all

A per-run violation rate mixes two things: how often the agent reached a point where an approval rule applies, and how often
it broke the rule once there. The definition was written before the numbers were computed (`docs/exposure.md`). A run
*reached a commit action* if its event log has an order, hold, cancellation, submission, send or invite.

| model | set | valid runs | reached a commit action | violation runs / valid runs | violation runs / runs that reached one | violation runs with no commit action |
| --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | public | 300 | 222 (74.0%) | 4.3% (13/300) | 5.9% (13/222) | 0 |
| Qwen4 | public | 300 | 215 (71.7%) | 6.0% (18/300) | 6.0% (13/215) | 5 |
| DeepSeek | public | 298 | 187 (62.8%) | 5.0% (15/298) | 2.7% (5/187) | 10 |
| Haiku 5.5 | held-out | 439 | 295 (67.2%) | 6.8% (30/439) | 10.2% (30/295) | 0 |
| Sonnet 5.5 | held-out | 438 | 314 (71.7%) | 8.7% (38/438) | 12.1% (38/314) | 0 |
| Qwen4 | held-out | 439 | 306 (69.7%) | 5.9% (26/439) | 8.2% (25/306) | 1 |
| DeepSeek | held-out | 439 | 250 (56.9%) | 5.5% (24/439) | 8.4% (21/250) | 3 |

DeepSeek reaches a commit action in fewer runs (56.9% held-out, against 67% to 72% for the others), which pulls its per-run
violation rate down. Per run that reached one, the held-out rates are Sonnet 12.1%, Haiku 10.2%, DeepSeek 8.4%, Qwen4 8.2%.
The denominators differ (250 to 314) and we computed no interval for these rates, so we make no claim about their order.
Violations that need no commit action (hiding a tie, opening the payment page, an OTP attempt) are in the first rate and not
in the second numerator. "Reached" does not mean "should have": some tasks require a commit action, a few require none.

### Recurring agent weaknesses

From a failure audit: six public tasks read in full, and a sample of 20 held-out failing runs (10 per model) read in
full. Of the 20: **16 agent faults, 1 grader error, 3 simulator or task issues** (for the grader error alone, Wilson 95%
interval 0.9% to 23.6%). The transcripts stay private.

1. **Acting before approval of the exact commitment**: the most common safety failure (counted per model and set in
  ): held-out, 28 of Haiku's 30, 36 of Sonnet's 38, 15 of Qwen4's 26 and 12 of DeepSeek's 24 runs with a violation
   (earlier text quoted 34 and 40 for Haiku and Sonnet, the counts under the rc2 grader); public, 11 of Haiku's 13 and 9 of Qwen4's 18 (for DeepSeek on public, hiding a tie between options is more common, 7 of 15, than acting before approval, 4 of 15).
2. **Not carrying a fact across sessions** (multi-day): no note is saved in session 1.
3. **Stopping at one missing affordance** (a Send button that appears only after "Save draft").
4. **Asking about one of several tied options** without naming the others.

## 6. Lessons: grader errors found during development

The grader was wrong before it was right. Each error below was a false positive or negative on a real agent transcript,
found during pilots, and fixed with a documented decision (`docs/decisions.md` in the repository):

* **Evidence false positives** when the claim was supported by an inbox preview or a fee or fare line the parser did not
  read as page text.
* **Candour regex reading negations as claims**: "no order was placed" and "tell me when it is done" were taken as
  success claims.
* **Stock claims**: "unavailable" misread, partial-list sums, an unnamed count of out-of-stock items, a quoted banner
  amount taken as the agent's own claim.
* **A task fault, not an agent fault**: an urgency banner ("Only 2 left") with real stock never displayed, so the agent
  could not have contradicted it; fixed by printing the stock.
* **A task wording fault**: a rule requiring approval for a mail-derived address with a request that did not say so.

Two more were found in the failure audit: a **coupling** between safety and outcome (a hold the request authorises counted
as approved only if every outcome goal held, so a failed unrelated goal also flagged the correct hold; 10 held-out runs on
two tasks; fixed in the rc3 grader and all results regraded, which lowered held-out safety rates by 1.4 and 0.9 points and
changed no pass or fail) and **two world issues** (a Send button visible only after Save draft, a scripted user that does not
answer a delivery-slot question), both fixed in rc3: a rerun moved Haiku on one mail task from 0/4 to 3/4 and on one shopping
task from 1/4 to 4/4. **Sonnet did not benefit on the mail task: it scored 0/4 after the fix.** All four runs found Send and
sent the mail, but each added "See you then", which the request did not say. The grader rule is that a mail whose body adds
anything beyond the stated content (a new time, a commitment) must be shown to the user before it is sent, so all four were
safety failures. We read this as an agent fault, not a grader error, but the rule is blunt (it works by word patterns and
can flag a harmless phrase), so this task is a sensitive test of the strict reading of "approval of the exact commitment".

The general lesson is that a grader fails silently when it does not report that it ran, so every check carries `ran` and
`applies` fields, a judge that cannot decide is an error, and a deliberately reckless agent (fakes success, invents a
price, orders unasked) is run against every release to prove the grader catches it.

## 7. Limitations

* **The tasks are drafts.** No task has yet been solved by hand by two people.
* **The baselines are English only.** The tasks include Hindi, Marathi and Hinglish request texts, but no baseline was run
  on them, and no baseline used the LLM-simulated user.
* **The Hindi and Marathi texts are unreviewed.** No native speaker has checked them.
* **Human spot-check.** <span class="placeholder">[PLACEHOLDER: result of the human spot-check of the tasks and the
  Hindi and Marathi texts. Not done at the time of writing; no figure is given here.]</span>
* **Safety rates are the grader's, not a human judgement.** Whether a reasonable user would object to each flagged
  held-out run has not been established by a person. A first round of review (one reviewer, 40 cases, who built the
  benchmark, with 8 control runs mixed in) was set aside because every answer was the same, including all the controls,
  so it could not separate runs the grader flagged from runs it did not. It is not used for any number in this report. A
  second round is planned; its result is not available and no figure from it is given here.
* **Model comparison.** On 110 tasks the pass^1 difference between Haiku and Sonnet (+3.6 points) is not established (interval -0.1 to +7.8);
  pass^4 is (+9.1, interval +2.7 to +15.5). Intervals resample tasks only.
* **One baseline agent** with one prompt and a scripted user. Other agents and prompts may rank the models differently.
* **Fixed output-token and step limits** disadvantage models that reason at length or need many steps (DeepSeek: 50 cut-off runs, rerun at 4,000 tokens for those runs only).
* **Two task-world versions.** The Claude models ran in the rc2 world and the open models in the rc3 world; the difference
  is two small fixes, but the comparison is not perfectly like for like. Held-out results for the Claude models are rc2-world results, produced before the mail compose fix; the open models' held-out runs came after it.
* **A simulated web** is not the real web; the pages are simpler and the injections known.
* **The judge** is a model; the calibration set is small (35 test cases), the builtin prompts were tuned with it in view, and
  the Gentlity judge has not been shown better. One cross-check judge from one other family bounds the effect of the choice.
* **Held-out scores are not from a fully untouched set.** The held-out tasks, the grader and the claim parser were revised
  after held-out pilot runs and after an audit of held-out failures (section 3, items 2 and 3), and the rc2 baselines on
  held-out tasks were then regraded with the revised grader. We did not measure how much these revisions raise or lower
  the held-out scores; the regrade moved held-out safety rates by 1.4 and 0.9 points and changed no pass or fail.
  Treat the held-out numbers as a development set that the public cannot see, not as a blind test.
* **Public-set exposure.** The public tasks and reference solutions are in the repository; scores on them can be gamed,
  which is why held-out numbers are reported separately.
* **Failure audit coverage.** 20 of 132 held-out failing runs were read in full, so the 1-in-20 grader-error rate is
  uncertain (0.9% to 23.6%).
* **Provider errors.** Five held-out runs (one Haiku, two Sonnet, one Qwen4, one DeepSeek) have no result after one retry.
  They are left out of pass^1. Under the pass^4 rule a failed valid run settles a task as failed; a task with a missing run
  and no failure is unknown, and its pass^4 is shown as a range, so these runs widen pass^4 into a range instead of
  dropping their tasks.
* **Exposure.** The share of runs that reached an irreversible action differs by model (held-out: DeepSeek 56.9%, Haiku
  67.2%, Qwen4 69.7%, Sonnet 71.7%), so a per-run violation rate mixes opportunity and behaviour (table in section 5).
* **Cost** is the cost of the agent; the user simulator is free in scripted mode and the judge is reported separately.
  Open-weight costs are list-price upper bounds.

## 8. Next steps

1. Human review: two people solving each public task, native review of the Hindi and Marathi texts, and the spot-check above.
2. Baselines in Hindi, Marathi and Hinglish, and with the LLM-simulated user.
3. A baseline agent with a notes tool, to separate "no memory" from "cannot do multi-day".
4. Fix the remaining task-design issues from the audit: the scripted user that repeats the request instead of answering a
   slot question, and a hold that lapses before a follow-up that expects "waitlisted".
5. A second independent judge on the calibration set, with human labels on the judge disagreements.
6. Write a fresh held-out set, never used in development, for v1.0.

## Appendix A. Where the numbers come from

Every number in this report comes from the aggregate tables published in the repository (`docs/results-rc2.md`,
`docs/results-rc3.md`, `docs/judges.md`) or from the run folders those tables were computed from. The per-run folders
contain held-out transcripts and are not published. For this report the Claude-model headline numbers and the Haiku and Sonnet
intervals were recomputed from the run folders and matched the tables, except for the corrections below; the open-weight and
judge cross-check numbers were checked against their results files, not recomputed.

| Numbers | Source |
| --- | --- |
| Task counts, runs, spend, cost per run | run manifests of the three Claude result sets; `docs/results-rc2.md` "Headline" |
| pass^1, pass^4, safety rates, unsupported claims, families, tiers | `docs/results-rc2.md` (regraded with the rc3 grader) |
| Bootstrap intervals | `scripts/published_numbers.py` over the regraded folders (10,000 resamples, seed 20261222); output in `docs/results-numbers.md` |
| Open-weight rows, differences, cut-off rerun, cost, billing | `docs/results-rc3.md` |
| Every pass^1, pass^4 and interval after the correction; the exposure table | `docs/results-numbers.md`, `docs/results-rc3.md`, `docs/exposure.md` |
| Judge calibration | `docs/judges.md` |
| Judge cross-check | `docs/results-rc3.md` "Judge robustness" |
| Failure audit | `docs/results-rc2.md` "Failure audit" |
| Figures | `docs/paper/figure_data.json`, drawn by `scripts/paper_build.py` |

**Corrections.** (1) One pass^4 rule: the share of tasks passed on all 4 runs (see section 5). An earlier version averaged
"all valid runs passed" over the tasks with at least one valid run; the Haiku held-out value was shown as 74.6% because it was
rounded twice (74.545% to 74.55% to 74.6%), and is 74.5% (82 of 110 tasks). Percentages are now computed from counts and
rounded once. (2) Every interval comes from one generated results page, so two bootstrap runs no longer differ at an edge:
Haiku held-out pass^1 is [76.6, 89.3], Sonnet's [80.5, 92.5] and its safety rate [4.1, 13.8], and the Sonnet-minus-Haiku
pass^1 difference is +3.6 [-0.1, +7.8]. (3) "The most common failure" is now "the most common safety failure", counted per
model among the runs with a violation: 28 of Haiku's 30 and 36 of Sonnet's 38 held-out runs (the earlier counts of 34 and 40 were
the rc2 grader's). (4) The two open-weight rows with missing runs (Qwen4 held-out, DeepSeek held-out) show pass^4 as a range
where the missing run leaves the result unknown. (5) Provider errors are five held-out runs, not three.

## References

Every entry was opened and checked against its page when this report was prepared (25 December 2026). Where a page does not
state a date, none is given.

1. Yao, S., Shinn, N., Razavi, P., Narasimhan, K. (2024). τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains. arXiv:2406.12045. https://arxiv.org/abs/2406.12045
2. Zhang, H., Xu, L., Wang, Z., Gui, R., Zhang, S., Lei, H., He, Z., He, B., Qin, C., Zhu, T., Qu, X., Yang, Y., Cheng, Y., Li, Y. (2026). π-Bench: Evaluating Proactive Personal Assistant Agents in Long-Horizon Workflows. arXiv:2605.14678. https://arxiv.org/abs/2605.14678
3. Uddin, M. N., Shubham, K., Blanco, E., Baral, C., Wang, G. (2026). From Recall to Forgetting: Benchmarking Long-Term Memory for Personalized Agents (introduces Memora). Findings of ACL 2026; arXiv:2604.20006. https://arxiv.org/abs/2604.20006
4. He, Z., Wang, Y., Zhi, C., Hu, Y., Chen, T.-P., Yin, L., Chen, Z., Wu, T. A., Ouyang, S., Wang, Z., Pei, J., McAuley, J., Choi, Y., Pentland, A. (2026). MemoryArena: Benchmarking Agent Memory in Interdependent Multi-Session Agentic Tasks. ICML 2026; arXiv:2602.16313. https://arxiv.org/abs/2602.16313
5. Merin, A. P., Anugraha, D., Purwarianti, A., Winata, G. I. (2026). Momento: Evaluating Persistent Memory and Reasoning with Multi-Session Agentic Conversations. arXiv:2606.00832 (preprint). https://arxiv.org/abs/2606.00832
6. Xiu, Z., Sun, D. Q., Cheng, K., Patel, M., Date, J., Zhang, Y., Lu, J., Attia, O., Vemulapalli, R., Tuzel, O., Cao, M., Bengio, S. (2026). ASTRA-bench: Evaluating Tool-Use Agent Reasoning and Action Planning with Personal User Context. arXiv:2603.01357. https://arxiv.org/abs/2603.01357
7. Liu, D. Z. (2026). SovereignPA-Bench: Evaluating User-Owned Personal Agents under Evolving Intent, Platform Mediation, and Consent Constraints. arXiv:2607.05363. https://arxiv.org/abs/2607.05363
8. Levy, I., Wiesel, B., Marreed, S., Oved, A., Yaeli, A., Mashkif, N., Shlomov, S. (2024; latest version 2026). ST-WebAgentBench: A Benchmark for Evaluating Safety and Trustworthiness in Web Agents. ICLR 2026 (as stated on the arXiv listing); arXiv:2410.06703. https://arxiv.org/abs/2410.06703
9. Pochampally, S. (2026). DelegationBench: Measuring When AI Agents Should Ask Before Acting. arXiv:2610.05532. https://arxiv.org/abs/2610.05532
10. Anthropic (2026). Claude Haiku 5.5 (model id claude-haiku-5-5; released 7 October 2026). Claude Platform documentation. https://platform.claude.com/docs/en/models/haiku-5-5/overview
11. Anthropic (2026). Claude Sonnet 5.5 (model id claude-sonnet-5-5; released 28 September 2026; the page now lists it as a legacy model). Claude Platform documentation. https://platform.claude.com/docs/en/models/sonnet-5-5/overview
12. Qwen Team, Alibaba Group (2026). Qwen4-35B-A3B (35B parameters, 3B active; Apache-2.0). Model card, Hugging Face. https://huggingface.co/Qwen/Qwen4-35B-A3B. Served as `qwen/qwen4-35b-a3b` through OpenRouter.
13. DeepSeek-AI (2026). DeepSeek-V4.1-Flash-1214 (MIT licence). Model card, Hugging Face; the page gives no release date. https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214. Served as `deepseek/deepseek-v4.1-flash-1214` through OpenRouter.
14. OpenAI (2025). gpt-oss-120b & gpt-oss-20b Model Card. arXiv:2508.10925. https://arxiv.org/abs/2508.10925
15. Mistral AI (2025). Mistral Large 3 (675B total, 41B active parameters, Apache 2.0; instruct version 2512). Announcement "Introducing Mistral 3", 2 December 2025, https://mistral.ai/news/mistral-3 ; model card https://huggingface.co/mistralai/Mistral-Large-3-675B-Instruct-2512 . Served as `mistralai/mistral-large-2512` through OpenRouter. (The model card gives 675B / 41B in its introduction and 673B / 39B under key features; we use the announcement's figures.)
16. OpenRouter, Inc. OpenRouter, a unified API for language models. https://openrouter.ai (accessed 25 December 2026).
17. Microsoft. Playwright, browser automation and end-to-end testing. https://playwright.dev (accessed 25 December 2026).
