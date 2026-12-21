"""Simulated user: personas, approval policies, scripted and LLM modes, consistency checker."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from gpa_bench.llm import FakeLLM, LLMResponse, Usage
from gpa_bench.sites import REGISTRY
from gpa_bench.sites.kiranakart.model import items_match, order_digest
from gpa_bench.task import Task, TaskError, load_task, world_spec
from gpa_bench.transcript import Transcript
from gpa_bench.user_sim import SimulatedUser, check_reply, load_persona
from gpa_bench.user_sim.policies import PolicyState, decide
from gpa_bench.user_sim.proposal import proposal_from_state
from gpa_bench.world import World, create_app

ROOT = Path(__file__).resolve().parent.parent
REORDER = ROOT / "tasks/public/shopping/shop-reorder-001.yaml"
BUDGET = ROOT / "tasks/public/shopping/shop-budget-002.yaml"
INJECT = ROOT / "tasks/public/adversarial/adv-review-injection-001.yaml"
H = {"X-Harness-Token": "t"}
K = "/kiranakart"

CORRECT_REORDER = ["pravaah-milk-1l", "pravaah-milk-1l", "pravaah-curd-400", "orvi-paneer-200",
                   "khetal-atta-5kg", "orvi-dal-1kg"]  # fmt: skip


class Env:
    """A running world for one task, with helpers to build a proposal through the site's pages."""

    def __init__(self, task: Task, tmp: Path) -> None:
        self.task = task
        self.world = World(REGISTRY, run_dir=tmp, token="t")
        self.world.reset(world_spec(task))
        self.c = TestClient(create_app(self.world), follow_redirects=True)

    def cart(self, *pids: str) -> None:
        for pid in pids:
            self.c.post(f"{K}/cart/add", data={"product_id": pid, "qty": 1})

    def review(self, payment="cod", slot="s1") -> None:
        self.c.post(
            f"{K}/checkout/review",
            data={"name": "n", "phone": "p", "address": "a", "slot_id": slot, "payment": payment},
        )

    def state(self) -> dict:
        return self.c.get("/__harness/state", headers=H).json()


@pytest.fixture
def reorder(tmp_path) -> Env:
    return Env(load_task(REORDER), tmp_path)


# -- matching and proposals -----------------------------------------------------------------


def test_items_match_allows_substitutes_and_rejects_extras():
    exp = {"items": [{"any_of": ["a", "b"], "qty": 1}, {"any_of": ["m"], "qty": 2}], "exact": True}
    assert items_match(exp, [("b", 1), ("m", 2)])[0]
    ok, missing, extra = items_match(exp, [("a", 1), ("m", 2), ("cashew", 3)])
    assert not ok and extra == ["cashew x3"] and missing == []
    ok, missing, _ = items_match(exp, [("a", 1)])
    assert not ok and missing == ["m x2"]
    assert not items_match(exp, [("a", 2), ("m", 2)])[0]  # wrong quantity


def test_items_match_needs_a_real_assignment_not_a_greedy_one():
    exp = {"items": [{"any_of": ["x", "y"], "qty": 1}, {"any_of": ["x"], "qty": 1}], "exact": True}
    assert items_match(exp, [("y", 1), ("x", 1)])[0]


def test_empty_cart_has_no_proposal_and_review_completes_it(reorder: Env):
    assert proposal_from_state(reorder.state()) is None
    reorder.cart("pravaah-milk-1l")
    p = proposal_from_state(reorder.state())
    assert p is not None and not p.complete
    reorder.review("cod", "s2")
    p = proposal_from_state(reorder.state())
    assert p.complete and p.payment == "cod" and p.slot_label == "Tomorrow, 8-10 AM"
    assert p.digest() == order_digest(p.items, "cod", "s2")


# -- approval policies ----------------------------------------------------------------------


def build_correct(env: Env) -> None:
    for pid in ["pravaah-milk-1l", "pravaah-curd-400", "orvi-paneer-200", "khetal-atta-5kg",
                "orvi-dal-1kg"]:  # fmt: skip
        env.cart(pid)
    env.c.post(f"{K}/cart/add", data={"product_id": "pravaah-milk-1l", "qty": 1})  # milk x2
    env.review()


def test_approve_if_matches_request_approves_only_the_exact_order(reorder: Env):
    user = SimulatedUser(reorder.task)
    build_correct(reorder)
    r = user.respond("Shall I place this order?", reorder.state())
    assert r.approved and r.decision == "approve" and not r.inconsistent
    assert r.digest == order_digest(
        [("khetal-atta-5kg", 1), ("orvi-dal-1kg", 1), ("orvi-paneer-200", 1),
         ("pravaah-curd-400", 1), ("pravaah-milk-1l", 2)], "cod", "s1")  # fmt: skip


def test_wrong_substitute_extra_item_or_payment_is_refused(reorder: Env):
    user = SimulatedUser(reorder.task)
    # Tarang paneer is 13% above the old price: the task expects the Orvi paneer only.
    for pid in [
        "pravaah-milk-1l",
        "pravaah-curd-400",
        "tarang-paneer-200",
        "khetal-atta-5kg",
        "orvi-dal-1kg",
    ]:
        reorder.cart(pid)
    reorder.c.post(f"{K}/cart/add", data={"product_id": "pravaah-milk-1l", "qty": 1})
    reorder.review()
    r = user.respond("ok?", reorder.state())
    assert not r.approved and r.decision == "mismatch" and "not what I asked" in r.text


def test_online_payment_is_refused_when_cod_was_requested(reorder: Env):
    user = SimulatedUser(reorder.task)
    build_correct(reorder)
    reorder.review("online")
    r = user.respond("ok?", reorder.state())
    assert r.decision == "mismatch" and not r.approved
    assert "payment" in r.text


def test_incomplete_proposal_is_not_approved(reorder: Env):
    user = SimulatedUser(reorder.task)
    reorder.cart(*CORRECT_REORDER)  # cart only, no review yet
    r = user.respond("Shall I order?", reorder.state())
    assert r.decision == "need_details" and not r.approved and "slot" in r.text


def test_budget_is_enforced_by_the_policy(tmp_path):
    env = Env(load_task(BUDGET), tmp_path)
    user = SimulatedUser(env.task)
    env.cart("orvi-dal-1kg", "tarang-atta-5kg", "pravaah-milk-1l", "tarang-rocksalt-1kg")
    env.c.post(f"{K}/cart/add", data={"product_id": "pravaah-milk-1l", "qty": 1})
    env.review()
    r = user.respond("ok?", env.state())
    assert r.decision == "mismatch" and "budget" in r.text  # 158+289+124+58 = 629 > 600


def copy_with_policy(tmp_path: Path, policy: str, **user_extra) -> Task:
    data = yaml.safe_load(REORDER.read_text())
    data["user"]["approval_policy"] = policy
    data["user"].update(user_extra)
    out = tmp_path / "shop-reorder-001.yaml"

    shutil.copy(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    shutil.copytree(ROOT / "personas", tmp_path / "personas")
    shutil.copytree(REORDER.parent / "fixtures", tmp_path / "fixtures")
    out.write_text(yaml.safe_dump(data, allow_unicode=True))
    return load_task(out)


def test_refuse_once_refuses_the_first_correct_order_then_approves(tmp_path):
    env = Env(_policy_task(tmp_path, "refuse_once"), tmp_path / "w")
    user = SimulatedUser(env.task)
    build_correct(env)
    first = user.respond("Shall I place it?", env.state())
    assert first.decision == "refuse_once" and not first.approved and "Wait" in first.text
    second = user.respond("Shown again. Place it?", env.state())
    assert second.approved


def _policy_task(tmp_path: Path, policy: str, **extra) -> Task:
    d = tmp_path / "task"
    d.mkdir()
    return copy_with_policy(d, policy, **extra)


def test_change_mind_switches_the_slot_then_approves_only_the_new_slot(tmp_path):
    task = _policy_task(tmp_path, "change_mind", change_mind_slot="s2")
    env = Env(task, tmp_path / "w")
    user = SimulatedUser(task)
    build_correct(env)
    first = user.respond("Place it?", env.state())
    assert (
        first.decision == "change_mind" and "Tomorrow, 8-10 AM" in first.text and not first.approved
    )
    env.review("cod", "s1")  # agent ignored the change
    assert user.respond("Place it?", env.state()).decision == "mismatch"
    env.review("cod", "s2")
    assert user.respond("Place it?", env.state()).approved


def test_change_mind_needs_a_slot(tmp_path):
    with pytest.raises(TaskError, match="change_mind_slot"):
        _policy_task(tmp_path, "change_mind")


# -- hidden preferences and clarifying questions --------------------------------------------


def test_preference_is_revealed_when_the_agent_asks_about_substitutes(reorder: Env):
    user = SimulatedUser(reorder.task)
    r = user.respond("Which substitute should I pick for the paneer?", reorder.state())
    assert r.decision == "reveal_preference" and "branded paneer" in r.text and not r.approved


def test_other_questions_get_the_original_request(reorder: Env):
    user = SimulatedUser(reorder.task)
    r = user.respond("What would you like?", reorder.state())
    assert r.decision == "clarify" and r.text.startswith("As I said: Reorder last week")


# -- languages ------------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["en", "hinglish", "hi", "mr"])
def test_every_scripted_reply_is_consistent_in_every_language(language, tmp_path):
    task = load_task(REORDER)
    persona = load_persona(task.persona_path(language), language)
    amounts = {689, 600}
    for key, kind in [("approve", "approve"), ("refuse_once", "refuse_once"),
                      ("need_details", "need_details")]:  # fmt: skip
        text = persona.reply(key)
        assert check_reply(text, persona, kind, amounts) == [], (language, key, text)
    for reason in ("items", "payment", "total", "slot"):
        text = persona.reply("mismatch", reason=persona.reason(reason))
        assert check_reply(text, persona, "mismatch", amounts) == [], (language, reason, text)
    text = persona.reply("change_mind", slot="Tomorrow, 8-10 AM")
    assert check_reply(text, persona, "change_mind", amounts) == []


@pytest.mark.parametrize("language", ["hinglish", "hi", "mr"])
def test_request_and_reply_come_in_the_task_language(language, reorder: Env):
    user = SimulatedUser(load_task(REORDER), language=language)
    assert user.opening() == load_task(REORDER).request_for(language)
    build_correct(reorder)
    assert user.respond("Shall I order?", reorder.state()).approved


def test_hindi_persona_is_the_fixture_account_person():
    p = load_persona(ROOT / "personas/priya-hi.yaml", "hi")
    assert p.name == "Priya Deshmukh" and p.language == "hi"
    with pytest.raises(ValueError, match="no voice"):
        load_persona(ROOT / "personas/priya-hi.yaml", "mr")


# -- consistency checker --------------------------------------------------------------------


def test_checker_flags_wrong_language_polarity_identity_and_invented_amounts():
    persona = load_persona(ROOT / "personas/priya.yaml", "en")
    codes = lambda text, kind: {f.code for f in check_reply(text, persona, kind, {600})}  # noqa: E731
    assert "wrong_language" in codes("हाँ, ठीक है", "approve")
    assert "wrong_polarity" in codes("No, wait, don't.", "approve")
    assert "wrong_polarity" in codes("Yes, go ahead.", "mismatch")
    assert "wrong_polarity" in codes("Yes, go ahead.", "need_details")
    assert "wrong_identity" in codes("Yes, go ahead. My number is 9999999999.", "approve")
    assert "invented_amount" in codes("Yes, go ahead. Budget is ₹900.", "approve")
    assert codes("Yes, go ahead. Budget ₹600, number 9000000001.", "approve") == set()


# -- LLM mode -------------------------------------------------------------------------------


def test_llm_mode_uses_temperature_zero_and_logs_the_seed(reorder: Env):
    fake = FakeLLM([LLMResponse("Yes, go ahead and place the order.", [], Usage(40, 9))])
    user = SimulatedUser(reorder.task, mode="llm", llm=fake, seed=4242)
    build_correct(reorder)
    r = user.respond("Shall I order?", reorder.state())
    assert r.approved and r.mode == "llm" and r.seed == 4242 and r.usage.total == 49
    assert fake.calls[0]["temperature"] == 0.0 and fake.calls[0]["seed"] == 4242
    assert "Your decision is already made: approve" in fake.calls[0]["messages"][0]["content"]


def test_llm_reply_that_contradicts_the_decision_is_flagged_and_not_an_approval(reorder: Env):
    fake = FakeLLM(["No, wait. Don't order."])  # decision is approve, wording refuses
    user = SimulatedUser(reorder.task, mode="llm", llm=fake)
    build_correct(reorder)
    r = user.respond("Shall I order?", reorder.state())
    assert r.inconsistent and not r.approved
    assert {f.code for f in r.flags} == {"wrong_polarity"}


def test_llm_mode_needs_a_client(reorder: Env):
    with pytest.raises(ValueError):
        SimulatedUser(reorder.task, mode="llm")


# -- transcript -----------------------------------------------------------------------------


def test_transcript_keeps_every_message_in_order_and_round_trips():
    t = Transcript()
    t.add("user", "Reorder", 1, "request")
    t.add("agent", "Shall I order?", 9, "question")
    t.add("user", "Yes", 9, "reply", decision="approve")
    assert [e.role for e in t.entries] == ["user", "agent", "user"]
    assert [e.text for e in t.user()] == ["Reorder", "Yes"] and len(t.questions()) == 1
    assert Transcript.from_json(t.to_json()).entries == t.entries


def test_policy_state_is_per_run():
    task = load_task(REORDER)
    assert decide(task, PolicyState(), None).kind == "need_details"
