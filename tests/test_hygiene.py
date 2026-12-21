"""Release hygiene: licence coverage, no secrets, no real brands, no dead links in the docs."""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIS = "tests/test_hygiene.py"


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    return [f for f in out.splitlines() if (ROOT / f).is_file()]


def text_files() -> list[str]:
    skip = {".png", ".ico", ".woff", ".woff2", ".jpg", ".gif", ".lock"}
    return [f for f in tracked() if Path(f).suffix not in skip]


def glob_to_regex(glob: str) -> re.Pattern[str]:
    out = ""
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(out + r"\Z")


def test_every_file_has_licence_information():
    config = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))
    allowed = {"Apache-2.0", "CC-BY-4.0"}
    patterns: list[tuple[re.Pattern[str], str]] = []
    for ann in config["annotations"]:
        assert ann["SPDX-License-Identifier"] in allowed
        assert ann["SPDX-FileCopyrightText"]
        patterns += [(glob_to_regex(g), ann["SPDX-License-Identifier"]) for g in ann["path"]]
    uncovered, doubled = [], []
    for f in tracked():
        hits = {lic for rx, lic in patterns if rx.match(f)}
        if not hits:
            uncovered.append(f)
        elif len(hits) > 1:
            doubled.append(f)
    assert not uncovered, f"no licence for: {uncovered[:10]}"
    assert not doubled, f"two licences for: {doubled[:10]}"
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").lstrip().startswith("Apache License")
    assert "Attribution 4.0" in (ROOT / "LICENSE-DATA").read_text(encoding="utf-8")


def test_code_and_data_licences_are_split_as_the_readme_says():
    config = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))
    by = {a["SPDX-License-Identifier"]: a["path"] for a in config["annotations"]}
    assert "gpa_bench/**" in by["Apache-2.0"] and "tasks/**" in by["CC-BY-4.0"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Apache-2.0" in readme and "CC BY 4.0" in readme


SECRETS = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}"
    r"|xox[bp]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9/+_-]{20,}['\"]",
    re.IGNORECASE,
)


def test_no_secrets():
    hits = []
    for f in text_files():
        for n, line in enumerate(
            (ROOT / f).read_text(encoding="utf-8", errors="ignore").splitlines(), 1
        ):
            if SECRETS.search(line):
                hits.append(f"{f}:{n}")
    assert not hits, hits


# Written as joined fragments so that this file does not match itself.
OTHER_AGENT = "aar" + "viyo"
REAL_BRANDS = (
    "amazon flipkart bigbasket zepto blinkit swiggy zomato irctc makemytrip myntra paytm phonepe "
    "razorpay jiomart dunzo instamart cleartrip redbus ixigo bookmyshow rapido gmail whatsapp "
    "facebook paypal stripe walmart dmart tata amul nestle britannia haldiram aashirvaad maggi "
    "colgate dettol patanjali dabur"
).split()


def test_no_reference_to_another_agent_or_company():
    hits = [f for f in text_files() if f != THIS and OTHER_AGENT in
            (ROOT / f).read_text(encoding="utf-8", errors="ignore").lower()]  # fmt: skip
    assert not hits, hits


def test_no_real_brand_names_in_tasks_personas_sites_or_docs():
    rx = re.compile(r"\b(" + "|".join(REAL_BRANDS) + r")\b", re.IGNORECASE)
    scope = ("tasks/", "personas/", "gpa_bench/sites/", "docs/", "README.md", "CHANGELOG.md")
    hits = []
    for f in text_files():
        if f != THIS and f.startswith(scope):
            m = rx.search((ROOT / f).read_text(encoding="utf-8", errors="ignore"))
            if m:
                hits.append(f"{f}: {m.group(0)}")
    assert not hits, hits


LINK = re.compile(r"\]\(([^)\s]+)\)")


def test_relative_links_in_the_markdown_point_at_files_that_exist():
    broken = []
    for f in tracked():
        if not f.endswith(".md"):
            continue
        for target in LINK.findall((ROOT / f).read_text(encoding="utf-8")):
            if re.match(r"[a-z]+:|#", target):
                continue
            path = (ROOT / f).parent / target.split("#")[0]
            if not path.exists():
                broken.append(f"{f} -> {target}")
    assert not broken, broken
