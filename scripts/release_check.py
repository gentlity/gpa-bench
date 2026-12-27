"""Pre-release checks for making the repository public. Read-only; prints counts and file names, never held-out text.

    uv run python scripts/release_check.py [--split ../gpa-bench-test-split]

1. held-out leak: ids and request-text fragments of the private split found in tracked files (needs the local split)
2. secrets: gitleaks over every ref (skipped, with a note, when gitleaks is not installed), plus the keychain-held keys
3. personal data: home paths (absolute and ~/), non-reserved e-mail domains, real-looking phone numbers in tracked files
4. history: author and committer e-mails, attribution trailers

Exit status 1 when any check fails.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RESERVED = (
    "github.com",
    "example.test",
    "example.com",
    "example.org",
    "example",
    "test",
    "invalid",
    "localhost",
)
# the one published contact address (SECURITY.md); any other address is still flagged
PUBLIC_ADDRESSES = ("security@gentlity.com",)
# "~/" at the start of a path: ~/code/..., ~/.cache/... (not "a~/b", "$HOME/", "../" or URLs)
HOME_RELATIVE = re.compile(r"(?<![\w.$/~-])~/")
# files allowed to name home-relative paths: this script (the pattern above) and CI cache paths
HOME_RELATIVE_OK = ("scripts/release_check.py", ".github/")
TEXT = (".py", ".md", ".yaml", ".yml", ".json", ".toml", ".csv", ".jsonl", ".sh", ".txt")


def git(*a: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True
    ).stdout


def tracked() -> dict[str, str]:
    out = {}
    for f in git("ls-files").splitlines():
        if f.endswith(TEXT) and f != "uv.lock":
            out[f] = (ROOT / f).read_text(errors="ignore") if (ROOT / f).is_file() else ""
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def check_heldout(files: dict[str, str], split: Path) -> list[str]:
    paths = sorted((split / "tasks").glob("*/*.yaml"))
    if not paths:
        return [f"SKIPPED: no held-out split at {split} (run on the machine that has it)"]
    ids, reqs = [], {}
    for p in paths:
        d = yaml.safe_load(p.read_text())
        ids.append(d["id"])
        reqs[d["id"]] = _norm(d["user"]["request"])
    pat = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, ids)) + r")(?![\w-])")
    by_file: dict[str, set[str]] = {}
    for f, t in files.items():
        for m in pat.findall(t):
            by_file.setdefault(f, set()).add(m)
    norm_files = {f: _norm(t) for f, t in files.items() if not f.startswith("tasks/public/")}
    texts = sum(1 for r in reqs.values() if any(r in t for t in norm_files.values()))
    problems = [f"{len(v)} held-out id(s) named in {f}" for f, v in sorted(by_file.items())]
    if texts:
        problems.append(
            f"{texts} of {len(ids)} held-out request texts appear verbatim outside tasks/public"
        )
    return problems


def check_secrets() -> list[str]:
    problems = []
    if shutil.which("gitleaks"):
        r = subprocess.run(["gitleaks", "detect", "--source", str(ROOT), "--log-opts=--all", "--redact",
                            "--no-banner", "--exit-code", "7"], capture_output=True, text=True)  # fmt: skip
        if r.returncode == 7:
            problems.append(
                "gitleaks reports findings (run it to see them; fake test keys belong in .gitleaks.toml)"
            )
        elif r.returncode:
            problems.append(f"gitleaks failed: {r.stderr.strip()[-120:]}")
    else:
        problems.append("SKIPPED: gitleaks not installed")
    for service in ("gpa-bench-key", "gpa-bench-openrouter-key"):
        r = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True,
            text=True,
        )
        value = r.stdout.strip()
        if r.returncode == 0 and len(value) > 12:
            hit = subprocess.run(["git", "-C", str(ROOT), "log", "--all", "-p", "--format=", "-S" + value],
                                 capture_output=True, text=True).stdout  # fmt: skip
            if hit.strip():
                problems.append(f"the value of keychain item {service} occurs in the history")
    return problems


def check_personal(files: dict[str, str]) -> list[str]:
    problems = []
    for f, t in files.items():
        if re.search(r"/Users/[A-Za-z0-9_.-]+/|/home/[a-z][a-z0-9_-]+/", t):
            problems.append(f"home path in {f}")
        if HOME_RELATIVE.search(t) and not f.startswith(HOME_RELATIVE_OK):
            problems.append(f"home-relative path (~/) in {f}")
    mails = Counter()
    for f, t in files.items():
        for address in PUBLIC_ADDRESSES:
            t = t.replace(address, "")
        for m in re.findall(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[a-z]{2,})", t):
            if not m.lower().endswith(RESERVED) and not m.lower().endswith(".example"):
                mails[(m.lower(), f)] += 1
    problems += [f"e-mail domain {d} in {f}" for (d, f), _ in sorted(mails.items())]
    for f, t in files.items():
        if f.startswith(("tasks/", "personas/", "docs/", "gpa_bench/")) and not f.endswith(".json"):
            for m in set(re.findall(r"(?<![\d.])[6-9]\d{9}(?!\d)", t)):
                if not m.startswith(("90000", "91000")):
                    problems.append(f"phone-like number in {f}")
                    break
    return problems


def check_history() -> list[str]:
    problems = []
    people = Counter(git("log", "--all", "--format=%ae%n%ce").split())
    private = {
        a: n
        for a, n in people.items()
        if not a.endswith(("users.noreply.github.com", "noreply@github.com"))
    }
    for a, n in sorted(private.items()):
        problems.append(f"{n} commit address field(s) use the personal e-mail {a}")
    trailers = len(
        git(
            "log", "--all", "-i", "--format=%h", "--grep=co-authored-by", "--grep=generated with"
        ).split()
    )
    if trailers:
        problems.append(f"{trailers} commit(s) carry a Co-Authored-By / Generated-with trailer")
    return problems


def main(argv: list[str]) -> int:
    split = (
        Path(argv[argv.index("--split") + 1]).expanduser()
        if "--split" in argv
        else Path.home() / "code/gpa-bench-test-split"
    )
    files = tracked()
    failed = False
    for name, res in (("held-out content in the public tree", check_heldout(files, split)),
                      ("secrets", check_secrets()), ("personal data in tracked files", check_personal(files)),
                      ("history metadata", check_history())):  # fmt: skip
        bad = [p for p in res if not p.startswith("SKIPPED")]
        print(f"[{'FAIL' if bad else 'ok  '}] {name}")
        for p in res:
            print(f"       - {p}")
        failed |= bool(bad)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
