"""Choosing a judge: ``builtin`` (GPA-Bench's own prompts) or ``gentlity`` (the agent-reliability SDK).

Both answer the same three questions (a flagged claim, a candour check, an answer check) with the
same outputs (supported / unsupported / judge error) and are interchangeable everywhere a judge is
taken. ``docs/judges.md`` says how to choose and what each records.
"""

from __future__ import annotations

from pathlib import Path

from gpa_bench.grader.judge import (
    CachedJudge,
    Judge,
    SpendLedger,
    make_judge_client,
)

JUDGE_NAMES = ("builtin", "gentlity")
#: The judge used when ``--judge`` is not given and a judge is wanted (docs/judges.md, "Default").
DEFAULT_JUDGE = "builtin"
#: Where the verdicts the builtin judge cached before judges had ids may still be read (read only).
PROVIDERS = ("anthropic", "ollama", "openrouter")


def make_judge(
    name: str | None = None,
    provider: str = "anthropic",
    model: str | None = None,
    cache: Path | None = None,
    think: bool = False,
    max_usd: float | None = None,
    spend_file: Path | None = None,
) -> CachedJudge:
    """Build a judge. ``max_usd`` is a hard cap on what this judge may spend in total, kept in
    ``spend_file`` (default ``judge-spend.json`` beside the cache) so it holds across processes."""
    name = DEFAULT_JUDGE if name in (None, "on") else name
    if name not in JUDGE_NAMES:
        raise ValueError(f"unknown judge `{name}`; choose from {', '.join(JUDGE_NAMES)}")
    client = make_judge_client(provider, model, think)
    ledger = None
    if max_usd is not None:
        if max_usd <= 0:
            raise ValueError("--judge-max-usd must be positive")
        ledger = SpendLedger(spend_file or Path(cache or ".") / "judge-spend.json", max_usd)
    if name == "gentlity":
        from gpa_bench.grader.gentlity_judge import GentlityJudge

        return GentlityJudge(client, cache, ledger)
    return Judge(client, cache, ledger)
