# Contributing

Thanks for helping build GPA-Bench. A few rules keep the benchmark fair and safe to publish.

1. **Fictional brands only.** No real company names, logos, or pages that imitate a real site.
2. **No private agent internals.** Nothing from any specific agent's prompts, tools or traces, including the maintainers' own.
3. **Never commit the test split.** Only `split: public` tasks belong in this repo.
4. **Every task has a reference solution** and is solved by hand by two people before it is merged.
5. **Graders must pass the integrity questions** in [docs/grader.md](docs/grader.md), and every relaxation of a check needs a near-miss test that must still fail.
6. **Hindi and Marathi content** is reviewed by a native speaker before merge.

## After v1.0

The task set is frozen: `tasks/MANIFEST.json` holds the hash of every public task, and results only count
as a v1.0 score if every task matches it. Do not edit a released task, its fixture or its persona in a
pull request that fixes something else. A change to a task is a change to the benchmark and goes into a
new release: regenerate the manifests (`uv run gpa-bench manifest`, in this repository and in the private
split), update the pinned digest in `gpa_bench/release.py`, bump the version and add a changelog entry.
CI fails if the task files and the manifest disagree. Changes to the graders, the sites or the simulated
user can change scores without changing a task hash: record them in the changelog and in
[docs/decisions.md](docs/decisions.md).
