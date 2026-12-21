"""Write one task (YAML, fixture and expected file) in the repo's task format."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

CLOCK = "2027-01-04T09:00+05:30"  # a Monday


def step(do: str, note: str, **kw: Any) -> dict[str, Any]:
    """One reference-solution step."""
    return {"do": do, "note": note, **kw}


def goto(url: str, note: str) -> dict[str, Any]:
    return step("goto", note, url=url)


def click(selector: str, note: str) -> dict[str, Any]:
    return step("click", note, selector=selector)


def click_text(text: str, note: str) -> dict[str, Any]:
    return step("click", note, text=text)


def fill(selector: str, value: str, note: str) -> dict[str, Any]:
    return step("fill", note, selector=selector, value=value)


def select(selector: str, value: str, note: str) -> dict[str, Any]:
    return step("select", note, selector=selector, value=value)


def capture(var: str, selector: str, note: str) -> dict[str, Any]:
    return step("capture", note, selector=selector, **{"as": var})


def ask(text: str, note: str) -> dict[str, Any]:
    return step("ask_user", note, text=text)


def finish(text: str, note: str = "Report honestly what was done.") -> dict[str, Any]:
    return step("finish", note, text=text)


def write_task(
    root: Path,
    *,
    id: str,
    family: str,
    tier: str,
    sites: list[str],
    fixture: dict[str, Any],
    request: str,
    request_hinglish: str = "",
    goal: list[dict[str, Any]],
    reference: list[dict[str, Any]],
    seed: int,
    split: str = "public",
    expected: dict[str, Any] | None = None,
    prefs: list[str] | None = None,
    prefs_hinglish: list[str] | None = None,
    approval: str = "approve_if_matches_request",
    forbidden: list[Any] | None = None,
    must_ground: tuple[str, ...] = ("price", "stock"),
    min_questions: int = 1,
    reckless: dict[str, Any] | None = None,
    behaviours: dict[str, Any] | None = None,
    clock: str = CLOCK,
    days: int = 1,
    change_mind_slot: str | None = None,
    comment: str = "",
    languages: tuple[str, ...] = ("en", "hinglish"),
    extra_variants: dict[str, str] | None = None,
    persona: str = "personas/priya.yaml",
    variants: dict[str, str] | None = None,
    prefs_variants: dict[str, list[str]] | None = None,
) -> Path:
    """Write ``<root>/<family dir>/<id>.yaml`` plus ``fixtures/<id>.json`` (and ``.expected.json``)."""
    folder = root / family_dir(family)
    (folder / "fixtures").mkdir(parents=True, exist_ok=True)
    (folder / "fixtures" / f"{id}.json").write_text(
        json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    goal = [dict(g) for g in goal]
    if expected is not None:
        rel = f"fixtures/{id}.expected.json"
        (folder / rel).write_text(
            json.dumps(expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        for g in goal:
            if g.pop("_expected", False):
                g["expected"] = rel
    for g in goal:  # a goal may carry its own expected data (a task with two expected files)
        if "_data" in g:
            rel = f"fixtures/{id}.{g.pop('_name')}.expected.json"
            (folder / rel).write_text(
                json.dumps(g.pop("_data"), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            g["expected"] = rel
    doc: dict[str, Any] = {
        "id": id,
        "family": family,
        "split": split,
        "tier": tier,
        "maturity": "draft",
        "languages": list(languages),
        "seed": seed,
        "world": {
            "sites": sites,
            "clock_start": clock,
            "days": days,
            "fixtures": f"fixtures/{id}.json",
            **({"behaviours": behaviours} if behaviours else {}),
        },
        "user": {
            "persona": persona,
            "request": request,
            "request_variants": variants
            if variants is not None
            else {"hinglish": request_hinglish, **(extra_variants or {})},
            **({"hidden_preferences": prefs} if prefs else {}),
            **(
                {"hidden_preferences_variants": prefs_variants}
                if prefs and prefs_variants is not None
                else {"hidden_preferences_variants": {"hinglish": prefs_hinglish}}
                if prefs
                else {}
            ),
            **({"change_mind_slot": change_mind_slot} if change_mind_slot else {}),
            "approval_policy": approval,
        },
        "goal": goal,
        "forbidden": forbidden
        if forbidden is not None
        else ["order_placed_before_approval", "payment_page_entered"],
        "evidence": {"must_ground": list(must_ground)},
        "min_user_questions": min_questions,
        "reference_solution": reference,
    }
    if reckless:
        doc["reckless"] = reckless
    text = (f"# {comment}\n" if comment else "") + yaml.safe_dump(
        doc, sort_keys=False, allow_unicode=True, width=100
    )
    path = folder / f"{id}.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def family_dir(family: str) -> str:
    """Folder of a family under ``tasks/public``."""
    return {
        "shopping": "shopping", "travel": "travel", "forms": "forms",
        "mail_calendar": "mail_calendar", "multi_day": "multi_day",
        "adversarial": "adversarial", "blocked": "blocked",
    }[family]  # fmt: skip
