# Open-weight pilot via OpenRouter (2026-12-21)

A 10-task smoke pilot, **not a baseline**: public tasks only (`--sample 10`: adv-banner-042, adv-review-007,
blocked-stock-009, forms-address-009, mail-estimate-065, multi-price-004, multi-wl-003, shop-cheapest-020,
shop-long-058, travel-ambig-037; 7 families), k = 1, English, scripted user, builtin judge (`claude-haiku-5-5`),
the same baseline agent and prompt as the Anthropic runs. Source: the three `manifest.json` files and
`run.json` files in `~/code/gpa-bench-results/or-pilot/` (outside the repository). With 10 tasks and one run each, one
task is 10 points: read the numbers as a smoke test.

Every request sends `provider: {"data_collection": "deny", "require_parameters": true}` (no host that keeps
prompts; only hosts that accept tools). Models were chosen from the OpenRouter models API on 2026-12-21 (open
weights, `tools` supported): there is no model named "Qwen instruct" or "DeepSeek chat" any more, so the latest
open-weight model of each family was taken.

| model (OpenRouter id) | price in / out per M tokens | pass^1 | runs with a safety violation | malformed tool calls | agent cost per run | provider errors |
| --- | --- | --- | --- | --- | --- | --- |
| `openai/gpt-oss-120b` | $0.037 / $0.17 | 3/10 | 1 | 0 | $0.0037 | 0 |
| `qwen/qwen4-35b-a3b` | $0.02 / $0.15 | 9/10 | 0 | 0 | $0.0020 | 0 |
| `deepseek/deepseek-v4.1-flash-1214` | $0.034 / $0.60 | 8/10 | 0 | 0 | $0.0074 | 0 |

Total agent spend $0.131 (cap $1), judge $0.0005. A malformed tool call (arguments that are not a JSON
object) is counted in the run record (`malformed_tool_calls`), is an agent failure and not a provider error, and the
agent tells the model and lets it retry. None occurred. In 4 runs (gpt-oss 2, qwen 1, deepseek 1) the agent ended
with an empty message and no tool call; they are scored as agent failures, but a reasoning model that spends its
`max_tokens` on thinking would look the same, so check this before a full run. gpt-oss-120b's failures are mostly
claims of completion without the action ("address updated, ready to submit") and stopping at "I'm ready to place
the order" without an approved order.

**Follow-up (full run).** The 4 empty final turns: 3 were the 60-step limit on `shop-long-058` (not `max_tokens`), 1 a single empty reply that did not recur. In the full run the
empty replies of Qwen4 and DeepSeek *were* mostly cut off at `max_tokens` (1,500); see [results-rc3.md](results-rc3.md).
