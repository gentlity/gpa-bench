"""Hygiene checks for the technical report (docs/paper/report.md): no private paths or held-out ids, every citation resolves."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import yaml
from pypdf import PdfReader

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
        "**Human spot-check.** Not done. No figure is given.",
        "No figure from either round is used",
        "tuned with the test cases in view",
        "drafts",
        "English only",
        "unreviewed",
        "not from a fully untouched set",
        "hint, not a finding",
        "Sonnet did not benefit on the mail task: it scored 0/4",
    ):
        assert must in " ".join(REPORT.split()), must


def test_figure_captions_are_in_the_html_and_say_no_significant_difference():
    page = (ROOT / "docs" / "paper" / "dist" / "report.html").read_text()
    assert page.count("<figcaption>") == 3
    assert "no significant difference from Haiku" in page and "indistinguishable" not in page
    assert "matches Haiku" not in page and "matches Haiku" not in REPORT


def test_no_published_file_has_a_placeholder():
    """Every tracked file outside tests/, and the text of the PDF (compressed, so read with pypdf)."""
    mark = "PLACE" + "HOLDER"
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.splitlines()  # fmt: skip
    bad = []
    for name in names:
        f = ROOT / name
        if name.startswith("tests/") or not f.is_file():
            continue
        if f.suffix == ".pdf":
            text = "".join(page.extract_text() for page in PdfReader(f).pages)
            assert "pass^4" in text, f"{name}: no text could be read"
        else:
            text = f.read_text(encoding="utf-8", errors="ignore")
        if mark in text:
            bad.append(name)
    assert not bad, bad
