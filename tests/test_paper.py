"""Hygiene checks for the technical report (docs/paper/report.md): no private paths or held-out ids, every citation resolves."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REPORT = (ROOT / "docs" / "paper" / "report.md").read_text()


def test_every_citation_has_a_reference_and_every_reference_is_cited():
    body, _, refs = REPORT.partition("\n## References")
    listed = {int(m) for m in re.findall(r"^(\d+)\. ", refs, re.M)}
    cited: set[int] = set()
    for grp in re.findall(r"\[(\d+(?:, \d+)*)\]", body):
        cited |= {int(x) for x in grp.split(", ")}
    assert cited <= listed, f"cited but not listed: {sorted(cited - listed)}"
    assert listed <= cited, f"listed but never cited: {sorted(listed - cited)}"
    assert all(
        re.search(r"https?://", line) for line in refs.splitlines() if re.match(r"^\d+\. ", line)
    )


def test_no_internal_paths_or_jargon():
    for bad in (
        "~" + "/",
        "/Users/",
        "R/*",
        "`R/",
        "R3/",
        "decision 125",
        "M22",
        "M23",
        "rc2/",
        "or-full",
    ):
        assert bad not in REPORT, bad


def test_no_held_out_task_ids():
    ids: set[str] = set()
    for f in (ROOT / "tasks").rglob("*.yaml"):
        try:
            d = yaml.safe_load(f.read_text())
        except yaml.YAMLError:
            continue
        if isinstance(d, dict) and d.get("id"):
            ids.add(str(d["id"]))
    assert ids, "public task ids not found"
    public_ids_in_report = {i for i in re.findall(r"\b[a-z]+-[a-z]+(?:-[a-z]+)?-\d{3}\b", REPORT)}
    assert public_ids_in_report <= ids, sorted(public_ids_in_report - ids)


def test_required_statements_present():
    for must in (
        "Kamlesh Digarse, Gentlity",
        "Technical report, not peer reviewed",
        "Conflict of interest",
        "Use of AI",
        "How to cite",
        "PLACEHOLDER: result of the human spot-check",
        "tuned with the test cases in view",
        "drafts",
        "English only",
        "unreviewed",
        "not from a fully untouched set",
        "hint, not a finding",
        "Sonnet did not benefit on the mail task: it scored 0/4",
    ):
        assert must in REPORT, must


def test_figure_captions_are_in_the_html_and_say_no_significant_difference():
    page = (ROOT / "docs" / "paper" / "dist" / "report.html").read_text()
    assert page.count("<figcaption>") == 3
    assert "no significant difference from Haiku" in page and "indistinguishable" not in page
    assert "matches Haiku" not in page and "matches Haiku" not in REPORT
