# Release checklist

Run before a repository is made public or a version is tagged. Everything here is read-only except where it says otherwise.

1. **Held-out content stays private.** `uv run python scripts/release_check.py` (needs the private split next to the repository): no held-out
   task id, request text, answer or manifest in a tracked file, and none in any commit of any branch. Check that the split's `origin` is the private
   repository (`scripts/push_test_split.sh` refuses anything else).
2. **No secrets.** The same script runs `gitleaks` over every ref and looks for the values of the keychain items in the history. Test fixtures
   with fake keys are listed in `.gitleaks.toml`.
3. **No personal data.** Tasks, personas, logs and results use fictional people and reserved domains (`example.test`). The script flags home
   paths, other e-mail domains and real-looking phone numbers. Results folders are not part of the repository; share aggregates only.
4. **History metadata.** Author and committer e-mails are the ones you want public; no tool-attribution trailers.
5. **Licences.** `LICENSE` (Apache-2.0), `LICENSE-DATA` (CC BY 4.0), `docs/data-licence.md`, `REUSE.toml`; `uv run pytest tests/test_hygiene.py`.
6. **Docs match the release.** README version and task counts, `CHANGELOG.md`, `docs/results-*.md` numbers, known limits.
7. **Frozen task set.** `uv run gpa-bench manifest --check`; public and held-out manifests and `gpa_bench/release.py` agree.
8. **Gates.** Full test suite and lint on the final commit; CI green on the branch that will be tagged.
9. **Owner steps** (not done by tooling): tag, GitHub release, switch the repository to public, enable branch protection and security reporting.
