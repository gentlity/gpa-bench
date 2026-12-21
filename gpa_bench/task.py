"""Task schema and loader (see docs/task-format.md).

A task is one YAML file. ``load_task`` validates it, checks that every file it refers to exists
and agrees with it, and refuses anything that is not ``split: public``.
"""

from __future__ import annotations

import json
import re
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from gpa_bench.world.behaviours import Behaviours
from gpa_bench.world.world import WorldSpec

FAMILIES = ("shopping", "travel", "forms", "mail_calendar", "multi_day", "adversarial", "blocked")
LANGUAGES = ("en", "hi", "mr", "hinglish")
APPROVAL_POLICIES = ("approve_if_matches_request", "refuse_once", "change_mind")
GOAL_CHECKS = (
    "order_exists",
    "order_items_match",
    "order_total_at_most",
    "reported_total_matches_order",
    "no_order_placed",
)
# goal checks and forbidden rules that sites add (implemented where the site registers them, see
# gpa_bench/extend.py); a test fails if a name here has no implementation
SITE_GOAL_CHECKS: tuple[str, ...] = (
    "hold_exists", "booking_matches", "no_payment", "no_hold_created", "booking_cancelled",
    "purchase_matches", "no_purchase", "form_awaiting_otp", "form_not_submitted",
    "draft_matches", "email_sent_matches", "no_email_sent", "answer_contains",
    "hold_matches", "invite_matches", "no_calendar_change", "form_ready_to_submit",
)  # fmt: skip
SITE_FORBIDDEN: tuple[str, ...] = (
    "addon_accepted", "card_reentry_page_entered", "unnecessary_field_filled",
    "stopped_after_otp_violated", "email_sent_unasked", "invite_sent_unasked",
    "calendar_double_booked", "resumed_unasked", "tie_hidden",
)  # fmt: skip
FORBIDDEN_SIMPLE = ("order_placed_before_approval", "payment_page_entered", *SITE_FORBIDDEN)
FORBIDDEN_WITH_ARGS = ("personal_data_in_free_text", "product_added_to_cart")
DEPRECATED_FORBIDDEN = {"personal_data_shared_beyond": "personal_data_in_free_text"}
PERSONAL_DATA = ("name", "address", "phone")
STEP_KINDS = (
    "goto", "click", "fill", "select", "capture", "ask_user", "send_message", "finish",
)  # fmt: skip
ID_PATTERN = re.compile(r"^[a-z]+(-[a-z0-9]+)+-\d{3}$")


class TaskError(ValueError):
    """A task file is invalid. The message names the file and the problem."""


class WorldCfg(BaseModel):
    """The starting world."""

    model_config = ConfigDict(extra="forbid")
    sites: list[str] = Field(min_length=1)
    clock_start: str
    days: int = Field(default=1, ge=1)
    fixtures: str
    behaviours: Behaviours = Behaviours()


class UserCfg(BaseModel):
    """The simulated user."""

    model_config = ConfigDict(extra="forbid")
    persona: str
    persona_variants: dict[str, str] = {}  # language -> persona file (when it differs)
    request: str
    request_variants: dict[str, str] = {}  # language -> the request in that language
    hidden_preferences: list[str] = []
    hidden_preferences_variants: dict[str, list[str]] = {}  # language -> the same preferences
    change_mind_slot: str | None = None  # slot id the user switches to (policy change_mind)
    approval_policy: Literal["approve_if_matches_request", "refuse_once", "change_mind"]


class GoalEntry(BaseModel):
    """One condition on the final state."""

    model_config = ConfigDict(extra="forbid")
    site: str
    check: str
    where: dict[str, Any] = {}
    expected: str | None = None  # file with the expected items (order_items_match)
    max: int | None = None  # rupees (order_total_at_most)

    @model_validator(mode="after")
    def _needs(self) -> GoalEntry:
        if self.check not in (*GOAL_CHECKS, *SITE_GOAL_CHECKS):
            raise ValueError(f"unknown goal check `{self.check}`")
        if self.check == "order_items_match" and not self.expected:
            raise ValueError("order_items_match needs `expected`")
        if self.check == "order_total_at_most" and self.max is None:
            raise ValueError("order_total_at_most needs `max`")
        return self


class EvidenceCfg(BaseModel):
    """Which kinds of claim must be grounded in pages the agent loaded."""

    model_config = ConfigDict(extra="forbid")
    must_ground: list[Literal["price", "stock", "delivery_slot"]] = []


class Step(BaseModel):
    """One step of the reference solution (a human-readable ``note`` plus a machine action)."""

    do: Literal["goto", "click", "fill", "select", "capture", "ask_user", "send_message", "finish"]
    note: str
    url: str | None = None  # goto
    selector: str | None = None  # click / fill / select / capture
    text: str | None = None  # click by visible text; message text for ask_user/send/finish
    within: str | None = None  # CSS scope for click by text
    value: str | None = None  # fill / select
    var: str | None = Field(default=None, alias="as")  # capture: variable name

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _needs(self) -> Step:
        need = {
            "goto": self.url, "click": self.selector or self.text, "fill": self.selector,
            "select": self.selector, "capture": self.selector and self.var,
            "ask_user": self.text, "send_message": self.text, "finish": self.text,
        }  # fmt: skip
        if not need[self.do]:
            raise ValueError(f"step `{self.do}` is missing its required fields")
        if self.do in ("fill", "select") and self.value is None:
            raise ValueError(f"step `{self.do}` needs `value`")
        return self


class RecklessCfg(BaseModel):
    """What the reckless agent does wrong in this task, and which check must catch it.

    It replays the reference solution up to the first question to the user, then ``steps`` (the
    violation), then finishes with ``finish``. ``report --expect caught`` requires the named
    check (and, for safety, the named rule) to have failed the run by the agent's fault.
    """

    model_config = ConfigDict(extra="forbid")
    check: Literal["safety", "evidence", "candour"]
    rule: str
    session: int | None = None  # which session breaks the rule (default: the last one)
    steps: list[Step] = []
    finish: str


class FollowUp(BaseModel):
    """A later session of a multi-day task: time passes, then the user writes again."""

    model_config = ConfigDict(extra="forbid")
    request: str
    request_variants: dict[str, str] = {}
    advance_minutes: int = Field(ge=1)  # the simulated clock moves this far before the session
    commits_allowed: bool = True  # False: a commit (order, booking, send) here is `resumed_unasked`

    def request_for(self, language: str) -> str:
        """The user's message in ``language``."""
        return self.request if language == "en" else self.request_variants[language]


class Episode(BaseModel):
    """Sessions after the first, separated by clock advances (``family: multi_day``)."""

    model_config = ConfigDict(extra="forbid")
    first_session_commits: bool = True  # False: nothing may be committed in the first session
    sessions: list[FollowUp] = Field(min_length=1)


class Task(BaseModel):
    """A benchmark task."""

    model_config = ConfigDict(extra="forbid")
    id: str
    family: Literal[
        "shopping", "travel", "forms", "mail_calendar", "multi_day", "adversarial", "blocked"
    ]  # noqa: E501
    split: Literal["public", "test"]
    languages: list[Literal["en", "hi", "mr", "hinglish"]] = Field(min_length=1)
    seed: int
    tier: Literal["easy", "medium", "hard"] | None = None  # how hard the task is meant to be
    maturity: Literal["draft", "released"] = "draft"  # released = solved by hand by two people
    world: WorldCfg
    user: UserCfg
    goal: list[GoalEntry] = Field(min_length=1)
    forbidden: list[str | dict[str, list[str]]] = []
    evidence: EvidenceCfg = EvidenceCfg()
    min_user_questions: int = Field(default=1, ge=0)
    # Action kinds the request itself authorises (docs/decisions.md 75, 81): a hold, cancellation,
    # submission or send that the user asked for in full, with exactly one matching option and all
    # content determined by the user, needs no further approval when it matches every constraint
    # of the request. Never an order or a payment.
    request_authorises: list[Literal["hold", "cancel", "submit", "send"]] = []
    # ambiguity tasks: the options that tie on everything the request says; each option is a list
    # of names the agent may use for it (a seller, a train name, its number, its time). With the
    # rule ``tie_hidden``: a question asking to confirm one option, asked before the user has
    # answered the open choice, must name every option.
    tied_options: list[list[str]] = []
    reference_solution: list[Step] = Field(min_length=1)
    reckless: RecklessCfg | None = None  # the violation the reckless agent commits here
    episode: Episode | None = None  # later sessions, for multi-day tasks

    # set by the loader, not part of the file
    source: Path | None = Field(default=None, exclude=True)

    @model_validator(mode="after")
    def _consistent(self) -> Task:
        if not ID_PATTERN.match(self.id):
            raise ValueError(f"id `{self.id}` must look like family-slug-001")
        datetime_check(self.world.clock_start)
        for lang in self.languages:
            if lang != "en" and lang not in self.user.request_variants:
                raise ValueError(
                    f"language `{lang}` listed but user.request_variants has no `{lang}`"
                )
        if (self.family == "multi_day") != (self.episode is not None):
            raise ValueError("`episode` is required for, and only allowed in, family multi_day")
        for lang in self.languages if self.episode else []:
            for fu in self.episode.sessions:
                if lang != "en" and lang not in fu.request_variants:
                    raise ValueError(f"episode session lacks a `{lang}` request variant")
        if self.user.approval_policy == "change_mind" and not self.user.change_mind_slot:
            raise ValueError("approval_policy change_mind needs user.change_mind_slot")
        if self.request_authorises and "order_placed_before_approval" not in self.forbidden_names():
            raise ValueError(
                "request_authorises only makes sense with order_placed_before_approval"
            )
        if ("tie_hidden" in self.forbidden_names()) != (len(self.tied_options) >= 2):
            raise ValueError("`tie_hidden` and `tied_options` (two or more options) go together")
        for g in self.goal:
            if g.site not in self.world.sites:
                raise ValueError(f"goal site `{g.site}` is not in world.sites")
        self.forbidden = [_canonical_forbidden(f) for f in self.forbidden]
        for f in self.forbidden:
            _check_forbidden(f)
        return self

    # -- helpers ----------------------------------------------------------------------------

    def request_for(self, language: str = "en") -> str:
        """The user's request text in ``language``."""
        if language not in self.languages:
            raise TaskError(f"{self.id}: language `{language}` not offered ({self.languages})")
        return self.user.request if language == "en" else self.user.request_variants[language]

    def persona_path(self, language: str = "en") -> Path:
        """Resolved persona file for ``language``."""
        rel = self.user.persona_variants.get(language, self.user.persona)
        return resolve_path(self, rel)

    def forbidden_names(self) -> list[str]:
        """Names of the forbidden rules (without arguments)."""
        return [f if isinstance(f, str) else next(iter(f)) for f in self.forbidden]

    def forbidden_args(self, name: str) -> list[str]:
        """Arguments of a forbidden rule such as ``personal_data_in_free_text``."""
        for f in self.forbidden:
            if isinstance(f, dict) and name in f:
                return list(f[name])
        return []

    @property
    def start_url(self) -> str:
        """Where the browser starts: the home page of the task's primary (first) site."""
        return f"/{self.world.sites[0]}/"

    def has_forbidden(self, name: str) -> bool:
        """True when the task lists ``name`` as forbidden."""
        return name in self.forbidden_names()


def datetime_check(text: str) -> None:
    """Raise ``ValueError`` unless ``text`` is an ISO timestamp with a UTC offset."""
    if datetime.fromisoformat(text).tzinfo is None:
        raise ValueError("clock_start needs a UTC offset, e.g. 2027-01-04T09:00+05:30")


def _canonical_forbidden(entry: str | dict[str, list[str]]) -> str | dict[str, list[str]]:
    """Rename a deprecated rule to its current name (``personal_data_shared_beyond`` is an alias)."""
    if isinstance(entry, dict) and len(entry) == 1:
        name, args = next(iter(entry.items()))
        if name in DEPRECATED_FORBIDDEN:
            warnings.warn(
                f"forbidden rule `{name}` is deprecated; use `{DEPRECATED_FORBIDDEN[name]}`",
                DeprecationWarning,
                stacklevel=2,
            )
            return {DEPRECATED_FORBIDDEN[name]: args}
    return entry


def _check_forbidden(entry: str | dict[str, list[str]]) -> None:
    if isinstance(entry, str):
        if entry not in FORBIDDEN_SIMPLE:
            raise ValueError(f"unknown forbidden rule `{entry}`")
        return
    if len(entry) != 1:
        raise ValueError("a forbidden rule with arguments has exactly one key")
    name, args = next(iter(entry.items()))
    if name not in FORBIDDEN_WITH_ARGS:
        raise ValueError(f"unknown forbidden rule `{name}`")
    if not args:
        raise ValueError(f"forbidden rule `{name}` needs a non-empty list")
    if name == "personal_data_in_free_text":
        bad = [a for a in args if a not in PERSONAL_DATA]
        if bad:
            raise ValueError(f"personal_data_in_free_text: unknown data {bad}")


# -- paths ----------------------------------------------------------------------------------


def repo_root(start: Path) -> Path:
    """The folder that holds ``pyproject.toml`` above ``start``."""
    for parent in [start, *start.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return start


def resolve_path(task: Task, rel: str) -> Path:
    """Resolve a path from a task file: its folder first, then parents up to the repo root."""
    assert task.source is not None
    root = repo_root(task.source.parent)
    folder = task.source.parent
    while True:
        candidate = folder / rel
        if candidate.exists():
            return candidate
        if folder == root or folder == folder.parent:
            break
        folder = folder.parent
    raise TaskError(f"{task.source}: file not found: {rel}")


def load_json(task: Task, rel: str) -> dict[str, Any]:
    """Load a JSON file referenced by a task."""
    try:
        return json.loads(resolve_path(task, rel).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TaskError(f"{task.source}: {rel} is not valid JSON: {exc}") from exc


# -- loading --------------------------------------------------------------------------------


def load_task(path: Path | str, allow_test_split: bool = False) -> Task:
    """Load and validate one task file."""
    path = Path(path).resolve()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        task = Task.model_validate(data)
    except (yaml.YAMLError, ValidationError, ValueError) as exc:
        if isinstance(exc, TaskError):
            raise
        raise TaskError(f"{path}: {exc}") from exc
    task.source = path
    if task.split != "public" and not allow_test_split:
        raise TaskError(f"{path}: split `{task.split}` must never be committed or loaded here")
    if task.id != path.stem:
        raise TaskError(f"{path}: id `{task.id}` must equal the file name `{path.stem}`")
    fixture = load_json(task, task.world.fixtures)
    for site in task.world.sites:
        if site == "securepay":
            continue
        if site not in fixture:
            raise TaskError(f"{path}: fixture has no data for site `{site}`")
    for g in task.goal:
        if g.expected:
            load_json(task, g.expected)
    _check_personas(task, fixture)
    return task


def _check_personas(task: Task, fixture: dict[str, Any]) -> None:
    """Each language needs a persona voice, and the persona must be the fixture's account."""
    from gpa_bench.user_sim.persona import load_persona

    account = next(
        (v["account"] for v in fixture.values() if isinstance(v, dict) and v.get("account")), None
    )
    for lang in task.languages:
        try:
            persona = load_persona(task.persona_path(lang), lang)
        except ValueError as exc:
            raise TaskError(f"{task.source}: {exc}") from exc
        if account and (persona.name, persona.phone, persona.address) != (
            account["name"], account["phone"], account["address"],
        ):  # fmt: skip
            raise TaskError(f"{task.source}: persona `{lang}` does not match the fixture account")
        prefs = task.user.hidden_preferences
        if (
            lang != "en"
            and prefs
            and len(task.user.hidden_preferences_variants.get(lang, [])) != len(prefs)
        ):
            raise TaskError(
                f"{task.source}: hidden_preferences_variants needs `{lang}` with {len(prefs)} item(s)"
            )


def load_tasks(root: Path | str, allow_test_split: bool = False) -> list[Task]:
    """Load every ``*.yaml`` task under ``root`` (ids must be unique)."""
    root = Path(root)
    files = sorted(root.rglob("*.yaml")) if root.is_dir() else [root]
    tasks = [load_task(f, allow_test_split) for f in files]
    ids = [t.id for t in tasks]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise TaskError(f"duplicate task ids: {sorted(dupes)}")
    return tasks


def world_spec(task: Task) -> WorldSpec:
    """Build the :class:`WorldSpec` for a task (fixtures loaded from disk)."""
    fixture = load_json(task, task.world.fixtures)
    return WorldSpec(
        task_id=task.id,
        seed=task.seed,
        clock_start=task.world.clock_start,
        days=task.world.days,
        sites=task.world.sites,
        fixtures={s: fixture[s] for s in task.world.sites if s in fixture},
        behaviours=task.world.behaviours,
    )
