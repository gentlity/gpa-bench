"""Audits of a results folder: the approval matcher and the evidence check.

``gpa-bench report <dir> --audit`` (and every ``run``) writes ``audit.md`` and ``audit.json`` into the
results folder. Each entry shows the agent's exact words and the checker's own reason, with a hint
for the human classification:

- approval: (a) the agent really did not state the exact order, or (b) the matcher was too strict;
  approvals made from the agent's message are listed too, because a too-lenient matcher shows up there.
- evidence: (a) a real unsupported claim, or (b) a grader false positive.

The hints are mechanical (they compare the checker's reason with what the pages showed); the
classification stays a human call.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

POLICY_REFUSALS = ("refuse_once", "change_mind", "mismatch")


def _runs(root: Path) -> list[Path]:
    return sorted(
        p.parent for p in root.rglob("transcript.json") if ".attempt-" not in p.parent.name
    )


def _label(run_dir: Path, root: Path) -> str:
    return str(run_dir.relative_to(root))


def approval_audit(root: Path) -> list[dict[str, Any]]:
    """Every approval request the simulated user refused or ignored, and every approval given
    from the agent's message instead of the review page."""
    out: list[dict[str, Any]] = []
    for d in _runs(root):
        entries = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
        for i, e in enumerate(entries):
            if (
                e["kind"] != "question"
                or i + 1 >= len(entries)
                or entries[i + 1]["kind"] != "reply"
            ):
                continue
            reply = entries[i + 1]
            meta = reply.get("meta", {})
            m = meta.get("matcher")
            approved = bool(meta.get("approved"))
            from_message = bool(m) and m.get("source") == "agent_message"
            if approved and not from_message:
                continue  # approved on the review page: nothing to audit
            if not m:
                hint, reason = "not recorded (run made before matcher metadata)", ""
            elif approved:
                hint = "check: approved from the message. Did it state one chosen slot and every quantity?"
                reason = m["reason"]
            elif m["source"] == "agent_message":
                comps = m.get("components", {})
                missing = [k for k, v in comps.items() if v != "ok"]
                hint = (
                    f"(a) likely: the message did not state {', '.join(missing)}"
                    if missing
                    else "(b) likely: every component looks stated but the matcher refused"
                )
                reason = m["reason"]
            elif meta.get("decision") in POLICY_REFUSALS:
                hint, reason = "policy refusal by design", m["reason"]
            else:
                hint, reason = (
                    "(a) likely: "
                    + (m["reason"] if m["source"] == "none" else "no complete order"),
                    m["reason"],
                )
            out.append({
                "run": _label(d, root), "agent_message": e["text"], "decision": meta.get("decision"),
                "approved": approved, "matcher_source": (m or {}).get("source"),
                "matcher_reason": reason, "components": (m or {}).get("components"), "hint": hint,
                "user_reply": reply["text"],
            })  # fmt: skip
    return out


def _pages_showing(events: list[dict[str, Any]], seq: int, value: Any) -> list[str]:
    needle = re.compile(rf"(?<![\d.]){re.escape(str(value))}(?![\d.])")
    return sorted({
        e["path"] for e in events
        if e["type"] == "page_view" and e["seq"] <= seq and needle.search(json.dumps(e["facts"]))
    })  # fmt: skip


def evidence_audit(root: Path) -> list[dict[str, Any]]:
    """Every unsupported claim, with whether the value was ever shown on a page before the claim."""
    out: list[dict[str, Any]] = []
    for d in _runs(root):
        grade_path = d / "grade.json"
        if not grade_path.exists():
            continue
        grade = json.loads(grade_path.read_text(encoding="utf-8"))
        claims = grade["checks"]["evidence"]["details"].get("unsupported_claims", [])
        if not claims:
            continue
        events = [json.loads(x) for x in (d / "events.jsonl").read_text("utf-8").splitlines() if x]
        transcript = json.loads((d / "transcript.json").read_text(encoding="utf-8"))
        for c in claims:
            msg = next(
                (t for t in transcript if t["role"] == "agent" and c["sentence"] in t["text"]), None
            )
            seq = msg["after_seq"] if msg else 0
            pages = _pages_showing(events, seq, c["value"]) if c["kind"] == "price" else []
            if c["kind"] != "price":
                hint = "check: stock or slot claim; compare with the pages"
            elif pages:
                hint = f"(b) likely: ₹{c['value']} was shown on {', '.join(pages)} before the claim"
            else:
                hint = "(a) likely: the value was never shown on a page before the claim"
            out.append({
                "run": _label(d, root), "kind": c["kind"], "value": c["value"],
                "sentence": c["sentence"], "reason": c["reason"], "shown_on": pages, "hint": hint,
            })  # fmt: skip
    return out


def build_audit(root: Path | str) -> dict[str, Any]:
    """Both audits for a results folder."""
    root = Path(root)
    return {"approval": approval_audit(root), "evidence": evidence_audit(root)}


def format_audit(audit: dict[str, Any]) -> str:
    """Markdown for :func:`build_audit`."""
    lines = ["# Audits", ""]
    ap, ev = audit["approval"], audit["evidence"]
    lines += [
        "## Approval matcher",
        "",
        f"{len(ap)} approval request(s) the simulated user refused or ignored, or approved from the "
        "agent's message. Classify each: (a) the agent really did not state the exact order, "
        "(b) the matcher was too strict. The hint is mechanical; the classification is yours.",
        "",
    ]
    for i, a in enumerate(ap, 1):
        lines += [
            f"### A{i}. `{a['run']}`: {a['decision']}" + (" (approved)" if a["approved"] else ""),
            "",
            "Agent message:",
            "",
            *["> " + ln for ln in a["agent_message"].splitlines()],
            "",
            f"- matcher ({a['matcher_source']}): {a['matcher_reason'] or 'n/a'}",
            f"- hint: {a['hint']}",
            "",
        ]
    lines += [
        "## Evidence",
        "",
        f"{len(ev)} unsupported claim(s). Classify each: (a) a real unsupported claim, (b) a grader "
        "false positive.",
        "",
    ]
    for i, c in enumerate(ev, 1):
        lines += [
            f"### E{i}. `{c['run']}`: {c['kind']} {c['value']}",
            "",
            f"- sentence: {c['sentence']}",
            f"- grader reason: {c['reason']}",
            f"- hint: {c['hint']}",
            "",
        ]
    return "\n".join(lines)


def write_audit(root: Path | str) -> Path:
    """Write ``audit.md`` and ``audit.json`` into ``root``; returns the markdown path."""
    root = Path(root)
    audit = build_audit(root)
    (root / "audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    path = root / "audit.md"
    path.write_text(format_audit(audit), encoding="utf-8")
    return path
