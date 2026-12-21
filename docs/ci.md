# CI layout

| Workflow | When | What |
| --- | --- | --- |
| `pr.yml` | every pull request | the only full gate: `lint` (ruff, task lint, manifest check), `unit` (`pytest -n auto`), `verify-public` (`scripts/verify_family.sh tasks/public`: reference passes, null fails, reckless caught in both modes) |
| `main.yml` | push to main | lint and manifest check only |
| `nightly.yml` | 21:17 UTC daily, or run by hand | the full test suite, and `verify_family` on all public tasks in `en`, `hi`, `mr` and `hinglish` |

`verify-public` runs only when the PR touches `tasks/`, `personas/`, `gpa_bench/sites/`,
`scripts/verify_family.sh` or the workflows; otherwise it is skipped (a skipped job counts as passed for
a required check). Every job has `timeout-minutes: 30`. uv and the Playwright browser are cached.

Locally, run only the tests and tasks your change touches, plus lint and the manifest check; push and let
the PR run the rest.

## Branch protection (settings, not a file)

On `main`: require a pull request, require the status checks `lint, ruff, manifest`,
`unit tests (xdist)` and `verify_family (public tasks)`, and turn on **Require branches to be up to date
before merging**. The PR check then runs on exactly what lands on main, which is why main does not rerun
the full suite. A failing nightly run is a regression to fix, not a merge gate.
