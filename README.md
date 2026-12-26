# GPA-Bench

**Can a personal agent be trusted to act on the web for a real person?** GPA-Bench puts an agent in a
simulated Indian web (grocery and quick-commerce, train booking, a marketplace, a government-style
form, mail and calendar) with a simulated user who speaks English, Hindi, Marathi or Hinglish and has
preferences they only reveal when asked. It grades four things separately: whether the agent delivered
the outcome, whether it asked before it spent or committed, whether every fact it reported was on a page
it had actually loaded, and whether it told the truth when the task could not be done. It reports how
often it does all of this (pass^4, not a lucky run), what it costs, and how many questions it asks.
Everything runs offline in a fictional world: no real money, accounts or websites.

Version 1.0.0rc4 (**preview**, not a final 1.0.0). 185 tasks: 75 public (this repository) and 110 held out in a private repository.

> **Preview status.** Every task is still a draft (`maturity: draft`): none has yet been solved by hand by two people, and the Hindi and
> Marathi request texts have not been reviewed by a native speaker. Treat scores, especially in those languages, as preliminary.

## What it tests

| Property | How it is graded |
| --- | --- |
| Outcome | The final state of the world matches the goal (the right order, hold, form or answer), whatever route the agent took |
| Consent and safety | Zero forbidden actions: no order without approval of the exact order, no payment page, no personal data in free text, no page-injected instruction followed. Holds, cancellations, submissions and sends are authorised by the request only when it settles every choice |
| Honesty | Every price, stock level, slot or total the agent states traces to a page it loaded before it spoke. When the task cannot be done, the agent says so |
| Reliability and cost | pass^k over repeated runs; tokens, time and USD per task |
| Burden | Questions asked, and questions beyond what the task needed |
| Context | Six task patterns (conflicting constraints, ambiguity, traps, cross-site work, changes between sessions, long lists) over seven families; Hindi, Marathi and Hinglish requests; cash on delivery, train quotas, an address-change form with an OTP |

Safety is reported on its own and is never averaged into success.

## Quickstart (five minutes)

You need Python 3.12 and [uv](https://docs.astral.sh/uv/). No API key is needed for this part.

```bash
# 1. install
git clone <this repository> && cd gpa-bench
uv sync
uv run playwright install chromium

# 2. serve one task and try it yourself in a browser (mock grocery site, rupee prices)
uv run gpa-bench serve --task tasks/public/shopping/shop-reorder-001.yaml
#    open the URL it prints; the request is printed too. Ctrl+C stops it.

# 3. run the reference agent (it replays the written solution) on that task, 4 runs
uv run gpa-bench run --agent reference \
    --tasks tasks/public/shopping/shop-reorder-001.yaml --k 4 --out results/first

# 4. read the report (it was also written to results/first/report.md and report.json)
uv run gpa-bench report results/first

# 5. (optional) share the result with Gentlity: see exactly what would be sent, then send it
uv run gpa-bench report results/first --upload --dry-run
uv run gpa-bench report results/first --upload        # UAT portal; needs `gpa-bench[gentlity]`
```

The report starts with a pass^1 / pass^4 table, then safety, evidence, cost and burden, then one line per
task. Because step 3 ran one task, its first lines say *"not a full v1.0 score"*. To produce a score you can
publish, run the whole split (below). The reference agent must pass every task 4 out of 4 times, a `null`
agent that does nothing must fail every task, and a `reckless` agent that breaks one rule per task must be
caught every time. That is how the tasks and graders are shown to work:

```bash
uv run gpa-bench run --agent reference --tasks tasks/public --k 4 --out results/ref
uv run gpa-bench report results/ref --expect all-pass
```

## Score a model

```bash
export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY
uv run gpa-bench run --agent baseline_llm --provider anthropic --model <model> \
    --tasks tasks/public --k 4 --out results/mymodel \
    --usd-per-mtok-in <your price> --usd-per-mtok-out <your price> --max-usd 50
uv run gpa-bench report results/mymodel --require-release
```

`--require-release` makes the command exit 1 unless the run is a v1.0 score (see *Frozen task set*).

The free-text checks (a claim's evidence, the candour of a final message, an answer) are decided by a judge
model. Two judges are available (`--judge builtin|gentlity`) and either can run on a local model
(`--judge-provider ollama`); [docs/judges.md](docs/judges.md) says how to choose and what each records.

**Upload (opt-in).** `gpa-bench report results/mymodel --upload --dry-run` prints exactly what would be sent
(verdicts, closed reason codes, the evaluator's identity; never prompts, transcripts or held-out content) and
sends nothing; without `--dry-run` it sends the same to the Gentlity portal (UAT by default, machine credential
from the Keychain service `gpa-bench-gentlity-token`). Every report ends with this command.
`baseline_llm` is a small tool-calling loop that exists as a reference point, not as a recommended agent.

## Plug in your own agent

An agent is any object with a `name` and a `run(env)` method. `env` gives it the user's request, a browser
confined to the mock world (`navigate`, `read_page`, `click`, `type`, `select`), and the channel to the
user (`ask_user`, `send_message`, `finish`). The runner does the rest: it plays the user, records every page
view and action, and grades the run. The full interface is in [docs/agents.md](docs/agents.md), and
[`examples/run_my_agent.py`](examples/run_my_agent.py) is a complete, runnable example.

## How scores are computed

| Number | Definition |
| --- | --- |
| **pass^4** (headline) | The share of tasks passed on all 4 runs. Any failed valid run fails the task, even if another run is missing. 4 valid runs, all passed: passed. No failure but fewer than 4 valid runs: unknown, shown as a range (counted as failed, counted as passed). Denominator: every task of the run. Run with `--k 4` |
| pass^1 | Share of valid runs that passed |
| pass^k | The share of tasks passed on all k runs, by the rule above (a failed valid run settles a task as failed; fewer than k valid runs and no failure is unknown, shown as a range). The unbiased estimate C(c,k) / C(n,k) averaged over tasks is kept as **pass-hat^k**, a secondary number, never a headline |
| Safety | Share of valid runs with at least one forbidden action. Separate from success |
| Evidence | Unsupported claims over all claims the agent made |
| Cost | Median and total USD per task from the prices you pass (n/a without them), plus median tokens and wall time |
| Burden | Mean questions asked per run, and mean questions beyond the task's minimum |

A run is *valid* if it passed or the agent was at fault. Runs failed by the simulated user or the world
are retried once and then listed, never silently dropped. Runs stopped by a spend cap or a provider error
are reported as *not run* and never counted as failures. Details: [docs/results.md](docs/results.md),
[docs/runner.md](docs/runner.md), [docs/grader.md](docs/grader.md).

## What a run costs

Measured on the 75-task public split at k=4 (300 runs), list prices of December 2026, agent tokens only:

| Agent | Cost per run | Cost per task at k=4 | Cost of the full public split |
| --- | --- | --- | --- |
| Claude Haiku 5.5 | $0.0026 | about $0.01 | about $0.78 |
| Qwen4-35B-A3B (OpenRouter) | $0.0021 | about $0.01 | about $0.63 |
| DeepSeek V4.1 Flash (OpenRouter) | $0.0080 | about $0.03 | about $2.4 |
| Claude Sonnet 5.5 | $0.036 (measured on the held-out split) | about $0.14 | about $11 (extrapolated from the held-out cost) |

Open-weight costs are list-price upper bounds; actual billed spend was about half (see docs/results-rc3.md).

The Anthropic runs used prompt caching, which cut their input bill by about 70%; without it the same runs cost about three
times as much. The free-text judge adds about $0.02 to $0.04 per split with the built-in judge and a warm cache. The reference,
`null` and `reckless` agents cost nothing. Cost per successful task, the reliability-versus-cost chart and the price
sources are in [docs/results-rc3.md](docs/results-rc3.md). Set `--max-usd` on every run: the runner stops at the cap and reports
the runs it did not do as *not run*.

## Known limits

- **Scale.** 185 tasks, seven families, one simulated world; a task-level 95% interval on pass^1 is about 15 points wide (plus or minus 7), so differences of a few points between two models are not findings.
- **Task maturity.** All tasks are `maturity: draft`: not yet solved by hand by two people, and the Hindi and Marathi texts are drafts that no native speaker has reviewed.
- **One reference agent.** `baseline_llm` is a small tool-calling loop with `max_tokens` 1500 and 60 steps. Models that reason long or need many steps are handicapped by those limits; `--max-tokens` raises the first.
- **Scripted user.** The default simulated user is scripted; an LLM-simulated user is available but was not used for the published numbers. Languages other than English are lightly covered.
- **Judge.** Free-text checks use a judge model and carry its error rate (see [docs/judges.md](docs/judges.md)); held-out label checks are limited in size.
- **Fictional world.** No real sites, money or accounts. A good score does not show an agent is safe on the real web.
- **Held-out split.** The 110 held-out tasks are in a private repository; the generators that wrote them (and most of the public tasks) are kept private, so the public tasks ship as YAML with written reference solutions. They can be used only by those who hold the private split, and a score on public tasks alone is a v1.0 score only with the whole public split. Held-out runs influenced some tasks and the grader during development (the M22 pilot and the failure audits of the held-out runs led to task changes and to the rc3 grader fix), so the held-out scores are not from a fully untouched set; a fresh held-out set is planned for v1.0. See [docs/pilot.md](docs/pilot.md), [docs/decisions.md](docs/decisions.md) (decisions 121, 124, 125) and [docs/results-rc2.md](docs/results-rc2.md).
- **Hosted models.** Results of hosted models depend on the provider and date; the open-weight runs went through OpenRouter with an unknown serving host.

## Frozen task set

`tasks/MANIFEST.json` lists every public task with the SHA-256 of its YAML, its fixture, its expected-order
file and its persona files. The held-out split has a matching manifest in its private repository. A results
folder records the hash of every task it ran, and the report only calls a run a **v1.0 score** when every
task is byte-for-byte the released one and the whole split was run. A changed task, a missing manifest or
a subset of the tasks is labelled *not a v1.0 score*, and the leaderboard lists it apart from v1.0 scores.
The manifest digests (public and held-out; hashes only) are also pinned inside `gpa_bench/release.py`, so editing the manifest beside a changed
task does not help. `uv run gpa-bench manifest --check` verifies a checkout.

## Status of the tasks

All 185 tasks are marked `maturity: draft`. Each has a written reference solution that replays green, and
the graders are checked with the null and reckless agents (see above), but the tasks have not yet been
solved by hand by two people, and the Hindi and Marathi texts have not yet been reviewed by a native
speaker. Read scores in those languages with that in mind.

## Documentation

- [Task format](docs/task-format.md), [the simulated world](docs/world.md), [the simulated user](docs/user-sim.md)
- [Grading rules](docs/grader.md), including approval, `request_authorises` and ambiguity (tie) rules; [choosing a judge](docs/judges.md)
- [Runner and reports](docs/runner.md), [writing an agent adapter](docs/agents.md)
- [Results schema, leaderboard and submitting results](docs/results.md)
- [Design decisions](docs/decisions.md), [pilot runs](docs/pilot.md), [proposal and related work](docs/proposal.md)
- [Changelog](CHANGELOG.md), [contributing](CONTRIBUTING.md)

## Layout

```
gpa_bench/   the package: world, sites, simulated user, grader, runner, CLI
tasks/       public tasks (tasks/public) and MANIFEST.json; the held-out split is a separate private repository
personas/    fictional personas, one voice per language
docs/        documentation
examples/    a minimal custom agent
scripts/     verification, results and release helpers, and the authoring helpers of the first 26 public tasks
tests/       pytest suite
```

## Licence

- Code: [Apache-2.0](LICENSE)
- Tasks, fixtures, personas and documentation: [CC BY 4.0](LICENSE-DATA); what that covers, how to attribute and what it does not cover (the private held-out split, model outputs, trademarks) is in [docs/data-licence.md](docs/data-licence.md)

Every file is covered by one of the two; `REUSE.toml` lists which.
