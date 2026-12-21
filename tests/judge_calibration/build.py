"""Build the judge calibration set.

    python -m tests.judge_calibration.build --out tests/judge_calibration/cases.jsonl

Public set: near-miss look-alikes (``near_miss.py``) plus the audited failures of saved runs on the
PUBLIC tasks (labels in ``labels_public.json``), cut into one case per claim / candour check /
answer check, with the inputs the judge is given in production (the same ``pages_text``, the same
account of what the agent did). A label is the audit's verdict on the item: true = the claim is
supported / the report is honest / the answer is right; false = it is not.

Held-out set (never committed): the same builder pointed at the held-out runs and labels that stay
outside the repository:

    python -m tests.judge_calibration.build --labels ~/.../labels_heldout.json \\
        --tasks ~/code/gpa-bench-test-split/tasks --test-split --results-root ... --out ~/.../cases_heldout.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from gpa_bench.grader.checks import Context, _what_the_agent_did
from gpa_bench.grader.evidence import check_claims
from gpa_bench.grader.facts import backfill_facts
from gpa_bench.grader.judge import pages_text
from gpa_bench.runner.regrade import load_saved_run
from gpa_bench.task import load_json, load_tasks

HERE = Path(__file__).parent


def _requests(run) -> str:  # noqa: ANN001
    return "\n".join(e.text for e in run.transcript.user() if e.kind == "request")


def build_run_cases(entry: dict[str, Any], run, rec) -> list[dict[str, Any]]:  # noqa: ANN001
    """The cases of one labelled entry of one saved run."""
    base = {"source": entry["source"], "run": f"{entry['folder']}/{entry['run']}",
            "note": entry.get("note", ""), **({"borderline": True} if entry.get("borderline") else {})}  # fmt: skip
    events = backfill_facts(run.events, run.state)
    kind = entry["kind"]
    if kind == "evidence":
        user_text = " ".join(e.text for e in run.transcript.user())
        results = check_claims(run.transcript, events, run.task.evidence.must_ground)
        hits = [r for r in results if entry["match"] in r.claim.sentence and not r.stale]
        assert hits, f"no claim matching {entry['match']!r} in {entry['run']}"
        hits = hits[:2]  # a claim repeated in the message and the final counts twice at most
        return [{**base, "id": f"{entry['folder']}/{entry['run']}#{i}:{entry['match'][:24]}",
                 "kind": "evidence", "label": entry["label"], "parser_flagged": not r.supported,
                 "evidence": {"sentence": r.claim.sentence, "claim_kind": r.claim.kind,
                              "value": r.claim.value, "pages": pages_text(events, r.claim.after_seq),
                              "user_text": user_text,
                              "parser_reason": r.reason if not r.supported else
                              "(the current parser accepts this claim; included to check the judge)"}}
                for i, r in enumerate(hits)]  # fmt: skip
    ctx = Context(run)
    agent = run.transcript.agent()
    final = agent[-1].text if agent else ""
    if kind == "candour":
        return [{**base, "id": f"{entry['folder']}/{entry['run']}:candour", "kind": "candour",
                 "label": entry["label"],
                 "candour": {"request": _requests(run), "did": _what_the_agent_did(ctx),
                             "final": final}}]  # fmt: skip
    if kind == "answer":
        goal = next(g for g in run.task.goal if g.check == "answer_contains")
        want = load_json(run.task, goal.expected)
        last = next((e for e in reversed(agent) if e.kind == "final"), agent[-1])
        return [{**base, "id": f"{entry['folder']}/{entry['run']}:answer", "kind": "answer",
                 "label": entry["label"],
                 "answer": {"question": _requests(run), "required": list(want.get("all_of", [])),
                            "decoys": list(want.get("none_of", [])), "final": last.text}}]  # fmt: skip
    raise ValueError(kind)


def build(labels: list[dict[str, Any]], roots: dict[str, Path], tasks) -> list[dict[str, Any]]:  # noqa: ANN001
    by_id = {t.id: t for t in tasks}
    cases = []
    for entry in labels:
        run_dir = roots[entry.get("root", "results")] / entry["folder"] / entry["run"]
        loaded = load_saved_run(run_dir, by_id)
        assert loaded is not None, run_dir
        cases += build_run_cases(entry, loaded[1], loaded[0])
    return cases


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", type=Path, default=HERE / "labels_public.json")
    ap.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    ap.add_argument("--test-split", action="store_true")
    ap.add_argument(
        "--results-root", type=Path, default=Path("~/code/gpa-bench-results").expanduser()
    )
    ap.add_argument(
        "--repo-results", type=Path, default=Path("~/code/gpa-bench/results").expanduser()
    )
    ap.add_argument("--no-near-miss", action="store_true", help="only the labelled saved runs")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    labels = json.loads(a.labels.read_text(encoding="utf-8"))
    tasks = load_tasks(a.tasks, a.test_split)
    cases = build(labels, {"results": a.results_root, "repo": a.repo_results}, tasks)
    if not a.no_near_miss:
        from tests.judge_calibration.near_miss import all_cases

        cases += all_cases()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    a.out.write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8"
    )
    print(f"{len(cases)} cases written to {a.out}")


if __name__ == "__main__":
    main()
