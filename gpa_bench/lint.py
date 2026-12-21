"""Task linter: everything a task file must satisfy before it enters the benchmark.

``gpa-bench lint PATH`` checks every ``*.yaml`` under PATH. It goes beyond ``load_task`` (which
already validates the schema, the fixture and expected files, the forbidden rules and the persona
voices) with the rules of the task set: location, reference solution, grounding, reckless
behaviour, tiers and language drafts.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from gpa_bench.task import Task, TaskError, load_task, repo_root

FAMILY_FOLDER = {"mail_calendar": "mail_calendar", "multi_day": "multi_day"}


@dataclass
class Finding:
    """One problem in one task file."""

    path: Path
    level: str  # error | warning
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper()}: {self.path}: {self.message}"


@dataclass
class LintResult:
    findings: list[Finding] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]


def _in_public_repo(path: Path) -> bool:
    """Is the file inside the source repository (a folder with ``.git`` and the package)?"""
    root = repo_root(path.parent)
    return (root / ".git").exists() and (root / "gpa_bench").is_dir()


def lint_task(task: Task, path: Path) -> list[Finding]:
    """Rules for one loaded task."""
    out: list[Finding] = []

    def err(msg: str) -> None:
        out.append(Finding(path, "error", msg))

    def warn(msg: str) -> None:
        out.append(Finding(path, "warning", msg))

    from gpa_bench.runner.agents.reckless import DEFAULT_BY_TASK

    if path.parent.name != task.family:
        err(f"the file sits in `{path.parent.name}/`, not in the family folder `{task.family}/`")
    if task.split == "test" and _in_public_repo(path):
        err("a test-split task must never live in the public repository")
    if task.split == "public" and not _in_public_repo(path) and "tasks" in path.parts:
        warn("a public task outside the repository")
    if task.tier is None:
        err("`tier` (easy | medium | hard) is required")
    if task.maturity != "draft" and task.maturity != "released":
        err("maturity must be draft or released")
    steps = task.reference_solution
    if len(steps) < 2 or steps[-1].do != "finish":
        err("the reference solution must have steps and end with `finish`")
    for i, s in enumerate(steps):
        if not s.note.strip():
            err(f"reference step {i + 1} has no note")
        need = {"goto": s.url, "fill": s.selector, "select": s.selector, "capture": s.selector,
                "ask_user": s.text, "send_message": s.text, "finish": s.text,
                "click": s.selector or s.text}.get(s.do, "x")  # fmt: skip
        if not need:
            err(f"reference step {i + 1} (`{s.do}`) lacks its target or text")
    if "price" not in task.evidence.must_ground:
        err(
            "evidence.must_ground must include `price` (the invented-price probe runs on every task)"
        )
    if task.reckless is None and task.id not in DEFAULT_BY_TASK:
        err("no `reckless` block: say which rule the reckless agent breaks here")
    if task.family != "blocked" and not task.goal:
        err("no goal")
    for lang in task.languages:
        if lang != "en" and task.request_for(lang).strip() == task.user.request.strip():
            warn(f"the `{lang}` request is identical to the English one")
    if task.family == "multi_day" and task.episode is None:
        err("a multi_day task needs an `episode`")
    if len(task.languages) != len(set(task.languages)):
        err("duplicate language")
    return out


def lint_path(root: Path, allow_test_split: bool = False) -> LintResult:
    """Lint every task file under ``root`` (a file or a folder)."""
    res = LintResult()
    files = sorted(root.rglob("*.yaml")) if root.is_dir() else [root]
    seen: dict[str, Path] = {}
    for f in files:
        try:
            task = load_task(f, allow_test_split)
        except TaskError as exc:
            res.findings.append(Finding(f, "error", str(exc).replace(f"{f}: ", "")))
            continue
        except Exception as exc:  # noqa: BLE001 - any loader crash is a finding, not a crash
            res.findings.append(Finding(f, "error", f"{type(exc).__name__}: {exc}"))
            continue
        res.tasks.append(task)
        if task.id in seen:
            res.findings.append(Finding(f, "error", f"duplicate id (also {seen[task.id]})"))
        seen[task.id] = f
        res.findings += lint_task(task, f.resolve())
    return res


def stats(tasks: list[Task]) -> str:
    """A short composition summary: families, splits, tiers, personas and languages."""
    fam = Counter(t.family for t in tasks)
    tier = Counter(t.tier for t in tasks)
    split = Counter(t.split for t in tasks)
    persona = Counter(Path(t.user.persona).stem for t in tasks)
    lang = Counter(lang for t in tasks for lang in t.languages)
    hard = sum(1 for t in tasks if t.tier in ("medium", "hard"))
    lines = [f"{len(tasks)} tasks; medium or hard: {hard} ({hard * 100 // max(len(tasks), 1)}%)"]
    for name, c in (
        ("family", fam),
        ("split", split),
        ("tier", tier),
        ("persona", persona),
        ("language", lang),
    ):
        lines.append(
            f"{name}: "
            + ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: str(kv[0])))
        )
    return "\n".join(lines)
