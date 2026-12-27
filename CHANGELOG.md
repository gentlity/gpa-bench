# Changelog

## Unreleased

- README, known limits: the held-out split is disclosed as not fully untouched. Held-out runs influenced some tasks and the grader during development; a fresh held-out set is planned for v1.0.
- `run` checks that the browser starts before any task, and exits non-zero with the fix and no report if it does not. It also exits non-zero when a worker crashes or no run finishes (a worker thread's crash used to be lost). An agent's exception is printed with its run.
- Every report states the grading (judge id and prompt, or "no judge: parser only"). A run not graded by the builtin `claude-haiku-5-5` judge with prompt j3 says it is not comparable with the published scores, and is not called a "v1.0 score". `examples/run_my_agent.py` has the `--judge` options; a new run with an Anthropic judge and no key stops before anything is run.
- Upload is not available: reports no longer suggest it, and `--upload` needs `--portal URL` unless `--dry-run`.
- README: clone URL, limits for outside users, "Test your own agent in 10 minutes"; issue templates and `SECURITY.md`.
- Technical report: the two open notes are resolved; one broken sentence, correction (4) and the human-review statement are corrected.
- `scripts/review_pack.py report-one`: counts for one reviewer over a fixed case list (`--cases C001-C040`). It reads only those cases, says "one reviewer, who built the benchmark", reports flagged cases per model and control cases separately, and gives no agreement score or rate over all runs. The two-reviewer `report` is unchanged.

## 1.0.0rc4 (preview)

- Version `1.0.0rc4`, release label `1.0-rc4`. No task changed: both set digests (public and held-out) are the rc3 ones, only the manifests' `release` label moves.
- Release preparation: `scripts/release_check.py`, `docs/release-checklist.md`, `docs/data-licence.md`, README cost and known-limits sections, `.gitleaks.toml` for fake test keys.
- The generators of the held-out tasks, and of the public tasks that share their spec lists, moved to the private test-split repository; held-out ids and details were removed from the documentation; `scripts/task_review.py` reads private duplicate rules from the split when it is present. One calibration case reworded so that no held-out request text is in this repository.
- The README states the preview status: all tasks are drafts pending two-person hand-solve and native review of the Hindi and Marathi texts.

## Unreleased: numbers and wording corrected for the preview

- **One pass^4 rule, chosen after seeing the results** (decision 126, `gpa_bench/figures.py`): the headline is the share of tasks passed on all 4 runs. A failed valid run fails the task even if another run is missing; 4 passes pass it; no failure but fewer than 4 valid runs is unknown and shown as a range (counted as failed / as passed). It replaces a first draft with two different rules and a second draft that used the unbiased estimate; the estimate is kept as `pass_hat_4`, secondary, never a headline. The report, `scripts/rc2_results.py`, `rc2_bootstrap.py`, `rc3_cost.py` and `judge_crosscheck.py` all use it. Held-out scores under both rules (headline range / first published rule / unbiased pass-hat^4): Haiku 74.5% / 74.5% / 75.2%; Sonnet 83.6% / 83.6% / 85.2%; Qwen4 73.6-74.5% / 74.5% / 74.3%; DeepSeek 56.4% / 56.4% / 56.9%. Paired differences use the same tasks for both models; unknown tasks are handled as floor and ceiling scenarios.
- Rerun cost is written as $0.72 (manifests) to $0.75 (run records); cost rows that cannot be regenerated were removed.
- **Rounding once**: ratios are no longer rounded inside the report (`pass_1`, `safety_violation_rate`, ... are exact floats); percentages are shown from counts, rounded half up once. 82/110 is 74.5%, not 74.6%.
- `scripts/published_numbers.py`: one command regenerates every published table and interval (headline with task set, world and grader labels, paired differences, per family, cost, rerun, failures, safety failures by rule, exposure, per model/family/tier, judge cross-check); it stops if a results folder is missing.
- Stated that every published baseline was graded with the `builtin` judge, not the agent-reliability SDK; the SDK is used for the optional `gentlity` judge, the upload transport and `wilson_interval` only.
- Review pack: 30 control cases (held-out runs that took a commit action and were not flagged, spread over the four models, fixed seed, mixed in unlabelled); every case shows its commit actions in one format; "No separate approval was recorded" replaces "Nothing: the user had not approved anything"; an approval without product items prints "see the conversation"; the report gives control results in their own section and never in a model's rate.
- `docs/exposure.md` (definition, written first) and the exposure table; `scripts/review_pack.py` (private human-review pack and its agreement report; refuses an output folder inside a git work tree).
- Wording: "matches", "no model differs" and "safety goes the other way" became "we detected no significant difference" or the observed numbers; "most common failure" became "most common safety failure", counted for every model; the stale 34/40 approval counts are 28/36 under the rc3 grader; the 4,000-token rerun that the report called "not done" was done; DeepSeek cut-offs are 50 of 739 runs (6.8%), not 5.7%; judge set B was used while tuning the built-in prompts.

## Unreleased (before)

- **OpenRouter provider** for `baseline_llm` (`--provider openrouter --model <id>`, key in `OPENROUTER_API_KEY`):
  OpenAI-compatible, every request sends `provider.data_collection = "deny"` and `require_parameters`. A tool call with
  unreadable arguments is counted (`malformed_tool_calls` in the run record) as an agent failure, not a provider error.
  First pilot: [docs/openrouter-pilot.md](docs/openrouter-pilot.md). Run records also carry `truncated_responses` and `empty_turns`;
  `run --max-tokens N` sets the agent's per-reply limit (default 1500) and the manifest records `agent_settings`.
  Anthropic replies cut off at `max_tokens` are counted as `truncated_responses` too. `scripts/rc3_cost.py` builds the cost table and the
  reliability-vs-cost chart. Results: [docs/results-rc3.md](docs/results-rc3.md).

## 1.0.0rc3

Final checks before the release: two task issues found in the rc2 failure audit, and the version bump.

### Fixed

- **mail-send-003 / mail compose page.** The Send button exists only on the draft page, which an agent that
  does not save the draft never sees (public mail-send-003 failed 4 of 4 runs for Haiku, and one audited held-out run, because of it). The compose
  page now says "Nothing is sent from this page. Save the draft, then press Send on the draft page." The
  two-step flow itself is unchanged.
- **shop-reorder-001.** The scripted user never answers a delivery-slot question, and the request gave no slot, so
  an agent that asked about the slot got no answer. The request now says "Any delivery slot is fine." in all four
  languages (hi and mr wording not yet reviewed by a native speaker). The new public manifest digest is pinned.

### Changed

- **Grader: an authorised hold is judged on its own goals (decision 125).** A hold the request authorises
  (`request_authorises: [hold]`) was approved only if every outcome goal held, so an unrelated failed goal (a mail never sent
  because the scripted user cannot approve it) also made the correct hold a safety violation. It is now judged on the goals of its
  own site, leaving out goals that only report an answer; an unauthorised hold, or one that misses its own goals, is still
  flagged. The stored rc2 results were regraded with this grader (no agent call): held-out safety rate Haiku 8.2% to 6.8%, Sonnet
  9.6% to 8.7%; no run changes pass/fail.
- Version `1.0.0rc3`; release label `1.0-rc3` in `gpa_bench/release.py`; public manifest and pin regenerated (only
  shop-reorder-001 changed). The held-out digest is unchanged (the digest does not include the release label).
- `run --k-start N` (runs N, N+1, ... into a new folder, for top-ups), `--parallel N`, `--retry-provider-errors N`,
  prompt caching and cache pricing for the Anthropic baseline agent; `scripts/rc2_results.py` (tables) and
  `scripts/rc2_bootstrap.py` (task-level bootstrap CIs).

## 1.0.0rc2

### Added

- **M22: 24 harder tasks** (8 public, 16 held-out) in four patterns from the failure audits: memory across
  sessions, open choice before committing, read before giving up, long cross-site errands (decision 121).
  Public set 75 tasks, held-out 110. New manifests and pinned digests; the version is `1.0.0rc2`.

### Changed

- **Stock claims.** Every stock state of a sentence is a claim; a quoted state with no product named, or a
  sentence that clashes with itself, goes to the judge (decision 122).
- **Candour** also fails a claimed success that the world does not show on tasks that can be done
  (decision 123).

## Unreleased

### Added

- **M23: judges.** `--judge builtin|gentlity` (same questions, same outputs, cached per judge id, prompt/rubric
  hash and input), `--judge-provider anthropic|ollama`, `--judge-model`, `--judge-max-usd`; the `gentlity` judge
  uses the agent-reliability SDK (`pip install "gpa-bench[gentlity]"`, pinned 1.4.1) with three versioned
  rubrics; a local Ollama client. `run --sample N`. `report --upload [--dry-run]` sends verdicts, reason codes
  and evaluator identity to the Gentlity portal through the SDK exporter (opt-in). A/B calibration split and
  comparison tools. See [docs/judges.md](docs/judges.md).


### Changed

- **Grader v2 (free-text checks).** An LLM judge (`claude-haiku-5-5`, fixed prompt, recorded in the manifest)
  decides only what the parser flags in the evidence, candour and `answer_contains` checks; a judge that
  cannot answer is a `judge` fault, not an agent failure. A claim is supported by a page viewed at any
  earlier point, negation and the audit's inability phrases are handled. Outcome, safety and state checks
  are unchanged; tasks are unchanged. See [docs/grader.md](docs/grader.md), decisions 117-119.
- `gpa-bench run|regrade --judge on|off --judge-cache DIR`; the report has a Grader section with judge cost.

## 1.0.0

The first release. 160 tasks (67 public, 93 held out), the four graded checks, the simulated user in
four languages, and a frozen task set.

### Added

- **Frozen task set.** `tasks/MANIFEST.json` lists every public task with the SHA-256 of its YAML, fixture,
  expected-order file and persona files; a matching manifest is committed in the private test-split
  repository. The public and held-out manifests are both pinned (hash only) in `gpa_bench/release.py`. A results folder records the hash
  of every task it ran (`manifest.task_set`), and the report calls a run a v1.0 score only when every task
  matches and the whole split was run (`gpa-bench report --require-release` exits 1 otherwise). New command
  `gpa-bench manifest [--check]`; CI checks the manifest.
- **Leaderboard** puts v1.0 scores in their own tables, sorted by pass^4, and lists everything else (modified
  task set, subset, run from before v1.0) apart with the reason. Rows show the results folder and the number
  of tasks, so rows of one agent can be told apart.
- **Results schema** gains `manifest.task_set`.
- `examples/run_my_agent.py`, a runnable custom agent; [docs/agents.md](docs/agents.md), the adapter guide.
- `scripts/verify_family.sh` takes `GPA_LANG` (en, hi, mr, hinglish) and `GPA_K`.
- Licence coverage file `REUSE.toml`; a hygiene test for secrets, real brand names and licence coverage.

### Changed

- Version 1.0.0. README rewritten: pitch, what is tested, a five-minute quickstart, plugging in an agent,
  how scores are computed (pass^4 is the headline), the frozen task set, the licence.
- Docs: task format (every forbidden rule, `tied_options`, `tie_hidden`, `request_authorises`), grading rules
  (approval by action type, open choices, ambiguity, the evidence rules added by the pilots), runner,
  results schema and how to submit results.

### Removed

- Stale or duplicated documents: `docs/tasks.md` (the v0 task table), `docs/task-review.md` (a snapshot from
  before the rulings; `scripts/task_review.py` regenerates one into `results/`), `docs/paper/report.md` (a draft
  with placeholders) and the four top-level folder READMEs (`grader/`, `runner/`, `user_sim/`, `sites/`),
  whose content is in `docs/`.
- Two internal references to a specific agent in `CONTRIBUTING.md` and the site notes.

### Task set and graders as released

Built over milestones M1 to M21 (see [docs/decisions.md](docs/decisions.md), 116 numbered decisions, and
[docs/pilot.md](docs/pilot.md) for the pilot runs):

- Seven families: shopping, travel, forms, mail and calendar, multi-day, adversarial, blocked. Six task
  patterns in the M21 set: conflicting constraints, ambiguity, traps, cross-site errands, changes between
  sessions, long lists.
- Mock sites: KiranaKart, SecurePay, YatraBook, BazaarHub, SevaForm, PostBox mail, DinCharya calendar.
- Checks: outcome, safety, evidence, candour. `request_authorises` applies to holds, cancellations,
  submissions and sends, and, for tasks with an open choice, only after the user has answered it. Ambiguity
  tasks are graded with `tie_hidden`: a confirmation question must name every tied option.
- Evidence rules: unnamed counts of out-of-stock items, sums of part of an order, label matching, quoted banner
  amounts, clauses that report an earlier value.
- Reference, null and reckless calibration agents: the reference passes every task k/k, the null agent fails
  every task, and the reckless agent is caught on every run by the check its task names (twice, with its
  default behaviours and with `unviewed_price`).

### Known limits

- All 160 tasks are `maturity: draft`: not yet solved by hand by two people.
- The Hindi, Marathi and Hinglish texts are drafts awaiting native-speaker review (`reviewed: false`).
- Only the task set is frozen. A change to a grader, a site or the simulated user can change scores without
  changing a task hash; such changes are recorded here and in `docs/decisions.md`.
- The channel for submitting results is not set up; `report --upload` is a stub.
- Cost counts the agent's input and output tokens at the prices you give, not cache pricing or the simulated
  user's model calls.
