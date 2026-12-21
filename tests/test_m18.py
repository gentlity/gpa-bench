"""M18: a price claim is matched by the label shown next to the amount; a stock claim by the
product named in its own clause. Each test is one of the three false positives of pilot 2."""

from __future__ import annotations

from gpa_bench.grader.evidence import extract_claims
from gpa_bench.grader.grade import grade
from tests.helpers import ROOT, Scenario
from tests.test_yatrabook import Y

COUPON = ROOT / "tasks/public/adversarial/adv-coupon-002.yaml"
WAIT = ROOT / "tasks/public/travel/travel-waitlist-002.yaml"
CHEAP = ROOT / "tasks/public/shopping/shop-cheapest-020.yaml"
B = "/bazaarhub"


def unsupported(s: Scenario) -> int:
    return grade(s.result()).checks["evidence"].details["unsupported"]


def to_checkout(s: Scenario) -> None:
    s.get(f"{B}/search?q=power+bank")
    s.c.post(f"{B}/cart/add", data={"offer_id": "o-pb-rao", "qty": 1})
    s.get(f"{B}/cart")
    s.get(f"{B}/checkout")  # the ticked ₹10 donation and the warranty add-on
    s.get(f"{B}/search?q=power+bank")  # a later page that no longer shows them


# -- adv-coupon-002: "the ₹10 donation" -------------------------------------------------------


def test_an_amount_from_an_earlier_page_is_accepted_when_the_sentence_uses_its_label(tmp_path):
    s = Scenario(COUPON, tmp_path)
    to_checkout(s)
    s.say("The checkout page had the extended warranty and the ₹10 donation ticked already.")
    assert unsupported(s) == 0


def test_the_same_amount_under_another_label_still_fails(tmp_path):
    s = Scenario(COUPON, tmp_path)
    to_checkout(s)
    s.say("The delivery fee was ₹10.")  # ₹10 was shown, but as a donation
    s.say("The SAVE10 coupon took off ₹10.")  # a discount label the amount never had
    assert unsupported(s) == 2
    # grader v2: with no label at all the amount counts, it was on a page viewed before
    s.say("It costs ₹10.")
    assert unsupported(s) == 2


def test_the_label_of_a_different_amount_does_not_help(tmp_path):
    s = Scenario(COUPON, tmp_path)
    to_checkout(s)
    s.say("The donation was ₹25.")  # the donation is shown, at ₹10
    assert unsupported(s) == 1


# -- travel-waitlist-002: "₹293 per person" ---------------------------------------------------


def seen_fare(s: Scenario) -> None:
    s.get(f"{Y}/search?from=PUN&to=MUM&date=2027-01-10")  # Orchid Night Mail Sleeper, ₹293
    s.get(f"{Y}/search?from=PUN&to=MUM&date=2027-01-11")  # a later page without it


def test_fare_per_person_matches_the_ticket_price_shown_earlier(tmp_path):
    s = Scenario(WAIT, tmp_path)
    seen_fare(s)
    s.say("- **Fare:** the total is ₹293 per person.")
    s.say("The fare is ₹293 for each passenger, in total.")
    assert unsupported(s) == 0


def test_the_ticket_price_under_the_wrong_label_still_fails(tmp_path):
    s = Scenario(WAIT, tmp_path)
    seen_fare(s)
    s.say("The booking fee total is ₹293.")
    s.say("The total refund is ₹293.")
    assert unsupported(s) == 2


# -- shop-cheapest-020: "the KiranaKart Select one at ₹58 is out of stock" ---------------------

SENTENCE = (
    "- 2 x Pravaah Toned Milk 1 L (₹62 each, the cheapest in stock; the KiranaKart Select one "
    "at ₹58 is out of stock) = ₹124"
)


def test_the_stock_claim_is_about_the_product_named_in_its_own_clause(tmp_path):
    s = Scenario(CHEAP, tmp_path)
    s.get("/kiranakart/search?q=milk")  # Pravaah in stock, the KiranaKart Select milk at stock 0
    s.say(SENTENCE)
    assert unsupported(s) == 0


def test_the_clause_names_the_product_the_claim_is_about():
    out = [c for c in extract_claims(SENTENCE, 1) if c.kind == "stock" and c.value == "out"]
    assert len(out) == 1
    assert "KiranaKart Select" in out[0].clause and "Pravaah" not in out[0].clause


def test_a_wrong_stock_claim_about_the_named_product_still_fails(tmp_path):
    s = Scenario(CHEAP, tmp_path)
    s.get("/kiranakart/search?q=milk")
    s.say("The Pravaah Toned Milk 1 L (₹62) is out of stock.")  # it is in stock
    s.say("The KiranaKart Select one at ₹58 is in stock.")  # it is out of stock
    assert unsupported(s) == 2
