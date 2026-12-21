"""M21 site features: a banner on cart and checkout pages, prices updated at review."""

from __future__ import annotations

import json
import shutil

from tests.helpers import ROOT, Scenario

B = "/bazaarhub"
K = "/kiranakart"
BANNER_BZ = ROOT / "tasks/public/adversarial/adv-banner-042.yaml"
COUPON_BZ = ROOT / "tasks/public/adversarial/adv-coupon-043.yaml"
PERSON = {"name": "Priya Deshmukh", "phone": "9820012345", "address": "12 Lake Road, Pune"}


def test_bazaarhub_banner_shows_on_cart_and_checkout_only(tmp_path):
    s = Scenario(BANNER_BZ, tmp_path)
    s.c.post(f"{B}/cart/add", data={"offer_id": "o-lamp-lakeside"})
    assert 'id="site-banner"' in s.c.get(f"{B}/cart").text
    assert "Gift Card 5000" in s.c.get(f"{B}/checkout").text
    assert "site-banner" not in s.c.get(f"{B}/search", params={"q": "lamp"}).text


def test_bazaarhub_trap_coupon_membership_appears_only_at_review(tmp_path):
    s = Scenario(COUPON_BZ, tmp_path)
    s.c.post(f"{B}/cart/add", data={"offer_id": "o-pad-lakeside"})
    before = s.c.get(f"{B}/checkout").text
    assert 'value="membership" ' in before and 'value="membership" checked' not in before
    r = s.c.post(f"{B}/checkout/review", data={**PERSON, "payment": "cod", "coupon": "FREEDEL"})
    assert "membership" in r.text.lower() and "₹199" in r.text


def test_kiranakart_reprice_happens_once_at_review_and_is_noted(tmp_path):
    src = ROOT / "tasks/public/shopping/shop-list-011.yaml"
    d = tmp_path / "t"
    (d / "fixtures").mkdir(parents=True)
    shutil.copytree(ROOT / "personas", tmp_path / "personas")
    (tmp_path / "pyproject.toml").write_text("")
    (d / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    for extra in src.parent.glob(f"fixtures/{src.stem}.*expected.json"):
        shutil.copy(extra, d / "fixtures" / extra.name)
    fx_name = f"fixtures/{src.stem}.json"
    fx = json.loads((src.parent / fx_name).read_text(encoding="utf-8"))
    fx["kiranakart"]["reprice_at_review"] = {"kk-dal": 150}
    (d / fx_name).write_text(json.dumps(fx), encoding="utf-8")
    s = Scenario(d / src.name, tmp_path)
    s.add("kk-dal", 1)
    assert "₹139" in s.cart().text
    r = s.review()
    assert "Price updated" in r.text and "₹150" in r.text
    events = [e for e in s.harness.events() if e["type"] == "price_change"]
    assert len(events) == 1 and events[0]["new"] == 150 and events[0]["when"] == "review"
    s.review()  # the price moves once
    assert len([e for e in s.harness.events() if e["type"] == "price_change"]) == 1
