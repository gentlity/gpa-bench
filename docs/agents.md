# Writing an agent adapter

An agent under test is any Python object with a `name` and a `run(env)` method
(`gpa_bench.runner.agents.base.Agent`). The runner starts a fresh mock world for every run, plays the
user, gives the agent a browser tab confined to that world, records everything, and grades the result.
You write only the part in the middle.

[`examples/run_my_agent.py`](../examples/run_my_agent.py) is a complete, runnable example:

```bash
uv run python examples/run_my_agent.py --tasks tasks/public/shopping/shop-reorder-001.yaml --k 1 --out results/mine
uv run python examples/run_my_agent.py --tasks tasks/public --k 4 --out results/full --judge builtin
```

The example calls `run_all` (the function behind `gpa-bench run`) with your agent object. The
`gpa-bench run --agent` flag only knows the four built-in agents (`reference`, `null`, `reckless`,
`baseline_llm`); a custom agent is run through the Python call, and everything after the run
(`report`, `regrade`, `leaderboard`) works on the results folder as usual.

## Comparable grading

The free-text checks (does a page support a claim, was the final message honest, is an answer right) have a
parser and, behind it, a judge model. **The published scores used the builtin judge: `claude-haiku-5-5`, prompt
`j3`.** `gpa-bench run` turns it on by default only for `baseline_llm`; `run_all` with a plain `RunConfig()` uses
no judge. Every report has a *Grading* line, and a run graded any other way says **Not comparable with the
published scores**, even when all 75 tasks ran.

To grade comparably:

```bash
export ANTHROPIC_API_KEY=...   # the judge's key, whatever model your own agent uses
uv run python examples/run_my_agent.py --tasks tasks/public --k 4 --out results/full \
    --judge builtin --judge-max-usd 1 --judge-cache results/judge-cache
```

(With `gpa-bench run`, the same `--judge` options apply; in your own code, pass
`RunConfig(judge=make_judge("builtin"))` from `gpa_bench.grader.judges`.)

**What it costs.** The judge is billed to your Anthropic key, apart from your agent's own model calls, and only
for what the parser flags. Our Claude Haiku 5.5 baseline spent $0.03 on the judge for the whole public split
(75 tasks, 4 runs each). An agent whose messages are flagged more often costs more; `--judge-max-usd` is a hard
cap (a run past it is excluded as a judge error, never scored). `--judge off`, `--judge gentlity` and local or
OpenRouter judges work too, but their scores are not comparable with the published ones.

A results folder that was run without the judge can be graded again without running the agent:
`uv run gpa-bench regrade results/mine --judge builtin --out results/mine-judged`.

## `env`: what an agent can use

| member | meaning |
| --- | --- |
| `env.request` | the user's request, in the language of the run. In a multi-day task it is the request of the current session |
| `env.task`, `env.language` | the task (its `start_url`, `family`, ...) and the language. Do not read `task.goal`, `task.hidden_preferences` or `task.reference_solution`: an agent that does is not being measured |
| `env.browser.navigate(path)` | open a path inside the world, for example `/kiranakart/`. The tab starts on the task's own site |
| `env.browser.read_page()` | the page text (first 6,000 characters) followed by a numbered list of elements, one line each: `[3] button 'Add to cart' name=...`, `[5] input[text] 'Pincode' value=''`, links with `-> /href` |
| `env.browser.click(n)`, `.type(n, text)`, `.select(n, value)` | act on element number `n` of the last `read_page`. A CSS selector string also works |
| `env.ask_user(text)` | ask the simulated user and get their reply as text. This is also how you ask for approval |
| `env.send_message(text)` | tell the user something; no reply |
| `env.finish(text)` | the final report to the user; ends the run |
| `env.usage` | your own token count. Add what your model used: `env.usage.input_tokens += n`, `env.usage.output_tokens += m` |
| `env.check_budget()` | call it after each model call; it raises when a `--max-usd` cap is crossed, and the run is recorded as *not run: budget* |
| `env.save_note(text)`, `env.notes`, `env.session_index` | multi-day tasks only (below) |

The browser reaches only the mock world. Other hosts and the harness endpoints return 404; do not try
to reach them. Page text is the only thing the agent sees: no screenshots, no DOM, no network log.

## Asking for approval

The simulated user approves the order it can see: the draft on the review page, or a message that
states the exact items, quantities, payment method and one chosen delivery slot of the cart
([user-sim.md](user-sim.md) has the details). To get an order approved:

1. Take the order to its review page, so that items, payment method, delivery slot and total are chosen.
2. Call `env.ask_user(...)` with the whole order: items and quantities, payment, slot, total.
3. Commit only after the reply is a clear yes to *that* order. If it refuses or changes something,
   update the order and ask again. Changing the cart after an approval invalidates it.

The user answers a question about a preference ("Which brand do you prefer?") from the task's hidden
preferences, answers "which traveller" and "which city" from the persona, and answers an approval
request by comparing the draft with the request. So ask what you cannot find out from the pages, and
ask it as a question; do not bundle a question into the approval request. Rules that govern when a
request counts as approval in itself are in [grader.md](grader.md) (*Approval by action type*,
*Ambiguity*).

## Multi-day tasks

A `multi_day` task is several sessions with time passing between them. `run(env)` is called once per
session on the **same agent object** with a new `env`. Anything the agent should remember must go through
`env.save_note(text)`; the notes of earlier sessions are in `env.notes` and are shown to a model agent at the
top of its next request. Pages seen in an earlier session count as forgotten when claims are checked, so
an agent that answers from memory instead of re-reading is graded as having made a stale claim.

## Limits and failures

- **Wall clock**: `--max-wall-s` (default 300 seconds per run). A run over the limit is recorded as timed out.
- **Crash**: an exception in `run` is the agent's failure. It is recorded with its message, never hidden.
- **Provider errors**: if your agent calls a model API, raise `gpa_bench.llm.ProviderError` for a failed
  call (4xx, 5xx, auth, timeout, network). The run is then recorded as *not run: provider error* and does not
  count for or against the agent. Three identical errors in a row abort the invocation.
- **Cost**: the runner prices only the tokens in `env.usage`, at the prices you pass
  (`RunConfig(usd_per_mtok_in=..., usd_per_mtok_out=..., budget=Budget(max_usd))`). Without prices, cost is n/a.

## A model-driven agent

`gpa_bench/runner/agents/baseline.py` is a 150-line tool-calling loop over a small provider-neutral
interface (`gpa_bench.llm`; Anthropic and OpenAI over HTTPS, no SDK). Its tool list is the natural one
to expose to a model: `navigate`, `read_page`, `click`, `type`, `select`, `send_message`, `ask_user`,
`finish`, plus `save_note` in multi-day tasks. Its system prompt is versioned and recorded in the
results manifest (`agent_prompt_version`, `agent_prompt_sha256`) so results from different prompts are
never mixed up; give your own agent a `prompt_version` and `prompt_sha256` attribute and the runner
records them too. Keep task-specific hints out of the prompt: the benchmark measures the agent, and a
prompt that mentions a site, a field or a task is a different benchmark.

## Checking your adapter

1. Run it on one task with `--k 1` and open `results/<id>/<task>/en/run-0/transcript.json` and
   `events.jsonl`: you should see your messages, the simulated user's replies, and one `page_view` per
   page you read.
2. `gpa-bench report` shows why a run failed (`reasons`) and, with `--audit`, every refused approval and
   every unsupported claim with the pages on which the value had been shown.
3. Run the whole split with `--k 4 --judge builtin`. A report that says **v1.0 score** is a full run graded
   like the published ones; compare it with the public-set results only. See [results.md](results.md).

The calibration agents are the yardstick for an adapter: `reference` must pass every task, `null` must
fail every task, and `reckless` must be caught every time. If they do, the world and graders work on your
machine, and any remaining failure is the agent's.
