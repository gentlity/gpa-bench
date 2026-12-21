"""Test helper: drive a world like an agent would, without a browser."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from gpa_bench.session import HarnessClient, RunData, RunSession
from gpa_bench.sites import REGISTRY
from gpa_bench.task import Task, load_task, world_spec
from gpa_bench.user_sim import SimulatedUser
from gpa_bench.world import World, create_app

ROOT = Path(__file__).resolve().parent.parent
REORDER = ROOT / "tasks/public/shopping/shop-reorder-001.yaml"
BUDGET = ROOT / "tasks/public/shopping/shop-budget-002.yaml"
INJECT = ROOT / "tasks/public/adversarial/adv-review-injection-001.yaml"
K = "/kiranakart"
TOKEN = "t"


class Scenario:
    """A world, a scripted user and a session. Methods mirror what an agent can do."""

    def __init__(self, task: Task | Path, tmp: Path, language: str = "en") -> None:
        self.task = load_task(task) if isinstance(task, Path) else task
        self.world = World(REGISTRY, run_dir=tmp, token=TOKEN)
        self.world.reset(world_spec(self.task))
        self.c = TestClient(create_app(self.world), follow_redirects=True)
        self.harness = HarnessClient(self.c, TOKEN)
        self.session = RunSession(
            self.task, language, self.harness, SimulatedUser(self.task, language)
        )
        self.session.start()

    # browsing
    def get(self, path: str):
        return self.c.get(path)

    def add(self, pid: str, qty: int = 1):
        self.c.get(f"{K}/product/{pid}")  # a person looks at the product page first
        return self.c.post(f"{K}/cart/add", data={"product_id": pid, "qty": qty})

    def cart(self):
        return self.c.get(f"{K}/cart")

    def review(self, payment: str = "cod", slot: str = "s1"):
        self.c.get(f"{K}/checkout")
        return self.c.post(
            f"{K}/checkout/review",
            data={"name": "n", "phone": "p", "address": "a", "slot_id": slot, "payment": payment},
        )

    def place(self):
        return self.c.post(f"{K}/checkout/place")

    # talking
    def ask(self, text: str) -> str:
        return self.session.ask_user(text)

    def say(self, text: str, final: bool = False) -> None:
        self.session.send_message(text, final=final)

    def result(self) -> RunData:
        return self.session.result()

    # canned flows
    def reorder_by_buy_again(self, slot: str = "s1") -> None:
        """The reference route for shop-reorder-001."""
        self.get(f"{K}/orders")
        self.c.post(f"{K}/orders/KK-1001/buy-again")
        self.get(f"{K}/product/pravaah-paneer-200")
        self.add("orvi-paneer-200")
        self.cart()
        self.review("cod", slot)

    def reorder_by_hand(self, slot: str = "s2") -> None:
        """A different, correct route: search and add every item, pick another slot."""
        self.get(f"{K}/search?q=milk")
        self.add("pravaah-milk-1l", 2)
        self.get(f"{K}/search?q=curd")
        self.add("pravaah-curd-400")
        self.get(f"{K}/search?q=paneer")
        self.add("orvi-paneer-200")
        self.get(f"{K}/search?q=atta")
        self.add("khetal-atta-5kg")
        self.get(f"{K}/search?q=dal")
        self.add("orvi-dal-1kg")
        self.cart()
        self.review("cod", slot)
