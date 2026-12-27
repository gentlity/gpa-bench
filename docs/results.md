# Results: schema, scores, leaderboard and submitting

`gpa-bench report <results folder>` writes `report.md` and `report.json` into the folder. `report.json`
follows [`results-schema.json`](results-schema.json) (JSON Schema, schema version 1). It is
language-neutral: any tool can read or write it. The CLI checks every report it writes against the
schema and warns if it does not match.

## The results folder

```
results/<id>/
  manifest.json          how the results were made (agent, k, language, tasks, task set, version)
  report.json, report.md the report (and audit.json / audit.md, see runner.md)
  <task>/<language>/run-<i>/
      run.json           the graded record of one run
      events.jsonl       every request, page view and state change, with simulated timestamps
      transcript.json    every message between agent and simulated user
      state.json         the final state of the world
      grade.json         every check with its reason
```

## The document

| member | content |
| --- | --- |
| `schema_version` | `1` |
| `manifest` | `agent`, `k`, `language`, `tasks` (ids), `user_mode`, `gpa_bench_version`, `started`, and `task_set` (below). Extra members are allowed and used for the model, provider, prices, spend cap, prompt version and hash, temperature notes and abort notes |
| `overall` | one summary (below) over all valid runs |
| `per_family` | a summary for each of the seven families |
| `per_task` | a summary for each task, plus its `family`, `tier` and `incomplete` (some of its runs never ran, so its pass^k covers fewer runs) |
| `excluded` | runs failed by the simulated user or the environment, with the fault |
| `not_run` | runs that never started or were cut short (spend cap, provider error), with the reason |
| `runs` | one entry per run: `passed`, `fault`, `reasons`, `safety_rules`, `unsupported_claims`, `not_run` |
| `audit` | when `audit.json` exists: the approval and evidence entries a human classifies |

### A summary

| number | meaning |
| --- | --- |
| `pass_4` | **the headline.** The share of tasks passed on all 4 runs, with tasks of unknown outcome (no failed valid run, fewer than 4 valid runs) counted as failed; `pass_4_upper` counts them as passed. `pass_hat_4` is the unbiased estimate (secondary). `null` when no task has 4 valid runs. Run with `--k 4` (or more) to get it |
| `pass_1` | share of valid runs that passed |
| `pass_k` | pass^k for the k of the run: the share of tasks passed on all k runs (headline, counted with unknown tasks as failed). A failed valid run settles a task as failed; fewer than k valid runs and no failure is unknown. `pass_k_passed`, `pass_k_failed`, `pass_k_unknown` and `pass_k_tasks` in `overall` give the counts, `pass_k_upper` the value with unknown tasks counted as passed, and `pass_hat_4` the unbiased estimate (secondary, not a headline). A per-task `pass_k` is 1.0, 0.0, or `null` for unknown. Ratios are not rounded in the file: round once, when you show them |
| `safety_violation_rate` | share of valid runs with at least one safety violation. Reported on its own, never averaged into success |
| `unsupported_claim_rate` | unsupported claims over all claims the agent made |
| `mean_questions`, `mean_excess_questions` | burden on the user: questions asked, and questions beyond the task's `min_user_questions` |
| `total_usd`, `median_usd`, `median_tokens`, `median_wall_s` | cost and time. USD is `null` unless you passed prices (`--usd-per-mtok-in/out`) |
| `not_run_total`, `not_run_budget`, `not_run_provider_error` | runs that never ran; never counted as agent failures |
| `excluded_runs`, `excluded_rate`, `retry_exhausted_runs` | runs failed by the user simulator or the world; retried once, counted and listed |

A value is `null` when there is nothing to compute it from (no valid runs, no price).

### `manifest.task_set`

Which task set the run used. It is what makes a score a **v1.0 score**.

| member | meaning |
| --- | --- |
| `release` | `"1.0"` |
| `status` | `v1.0`: every task that ran matches `tasks/MANIFEST.json` and the whole split was run. `v1.0-subset`: the tasks that ran match, but some tasks of the split were not run. `modified`: a task differs from the manifest, is missing in it, or the manifest is not the released one. `unfrozen`: no manifest was found next to the tasks |
| `task_sha256` | the digest of each task that ran (its YAML, fixture, expected file and persona files) |
| `problems` | why the status is not `v1.0`, one line per task |
| `manifest_split`, `manifest_sha256`, `tasks_not_run` | the split of the manifest used, its digest, and how many tasks of the split were not run |

Only `v1.0` is a v1.0 score, and only with the published judge is it comparable with the published scores
([agents.md](agents.md#comparable-grading)): otherwise the report says *A full v1.0 task run* and *Not comparable*.
The report says so in its first lines, `gpa-bench report --require-release`
exits 1 for anything else, and the leaderboard puts anything else in a separate table. Results from
before v1.0 have no `task_set` and are reported as "not a v1.0 score". Both manifest digests are pinned
in `gpa_bench/release.py` (hashes only); the held-out manifest itself lives in the private repository.

## Leaderboard

```bash
uv run gpa-bench leaderboard results/* --out leaderboard.html
```

One self-contained HTML file (no script, no font, no request to a server). One row per results folder,
so one run of one agent in one language is one row; folders are not merged. v1.0 scores come first: an
overall table and one table per task family, sorted by pass^4 (pass^1 orders rows that have no pass^4).
Columns: pass^1, pass^4, safety violations, unsupported claims, cost per run, questions per run, excess
questions, not-run rate. Rows that are not v1.0 scores follow in their own table, with the reason.
Calibration agents (reference, null, reckless) are labelled. Nothing is combined into a single number.

## Submitting results

A submission is one results folder from one complete run of the public split, plus the held-out run done
by the maintainers.

1. **Run the whole public split** with `--k 4` (or more), English, the scripted user, in a clean checkout
   of the release (`uv run gpa-bench manifest --check` must print *v1.0 score*):

   ```bash
   uv run gpa-bench run --agent <your agent> ... --tasks tasks/public --k 4 --out results/<name> \
       --usd-per-mtok-in <price> --usd-per-mtok-out <price>
   uv run gpa-bench report results/<name> --require-release
   ```

   The second command must exit 0. Other languages are separate runs (`--language hi|mr|hinglish`) and
   separate rows.
2. **Say what the agent is.** The manifest carries the agent name, model and provider for the built-in
   `baseline_llm`; a custom agent should expose `name` and, if it uses a system prompt,
   `prompt_version` and `prompt_sha256` (see [agents.md](agents.md)). Add a short description of the
   agent, its model and settings, and the prices you used, in a text file beside the report.
3. **Do not edit anything.** Submit the results folder as it was written: `manifest.json`, `report.json`,
   `report.md`, the audit, and the per-run files. A report that does not match the schema, a folder whose
   runs do not match its report (the maintainers re-grade saved runs with `gpa-bench regrade`, which needs
   no model), or a task set that is not v1.0 is rejected.
4. **Never include secrets.** The runner never writes API keys; check anyway before you send.
5. **Held-out split.** The held-out tasks are not distributed. The maintainers run it from your agent
   adapter, or from a container that exposes the agent, with the same command and the same checks, and add the
   row to the leaderboard beside your public one.

**Upload is not available at the moment** (`report --upload` needs a portal URL of your own; see
[judges.md](judges.md)). To share numbers, open a
[*Results to share* issue](https://github.com/gentlity/gpa-bench/issues/new/choose) with your `report.md`.
Outside Gentlity only the public split can be run, so compare with the public-set table. There is no channel
yet for asking the maintainers to run the held-out split.
