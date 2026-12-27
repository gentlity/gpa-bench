"""scripts/release_check.py flags home-relative paths (tilde, slash) in tracked files."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "release_check", Path(__file__).resolve().parent.parent / "scripts" / "release_check.py"
)
release_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_check)

HOME = "~" + "/"  # built here so this file does not contain the pattern itself


def test_flags_home_relative_paths_in_docs():
    files = {
        "docs/a.md": f"Results are in `{HOME}code/results/`.",
        "docs/b.md": f"see {HOME}.cache/x",
    }
    problems = release_check.check_personal(files)
    assert any("docs/a.md" in p and "home-relative" in p for p in problems)
    assert any("docs/b.md" in p for p in problems)


def test_leaves_relative_and_other_paths_alone():
    files = {
        "docs/a.md": f"Use ../gpa-bench-results/ or $HOME/x or https://example.com/{HOME}y or a{HOME}b.",
        "scripts/release_check.py": f"pattern {HOME}",
        ".github/workflows/pr.yml": f"path: {HOME}.cache/ms-playwright",
    }
    assert release_check.check_personal(files) == []


def test_only_the_published_security_address_is_allowed():
    at = "@"  # built here so this file does not hold an address
    files = {
        "SECURITY.md": f"write to security{at}gentlity.com",
        "a.md": f"someone{at}gentlity.com",
    }
    problems = release_check.check_personal(files)
    assert problems == ["e-mail domain gentlity.com in a.md"]
