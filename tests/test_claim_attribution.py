"""Evidence: each amount is attributed to the nearest product, brand or descriptor in its clause."""

from __future__ import annotations

import pytest

from gpa_bench.grader.evidence import clause_at
from gpa_bench.grader.grade import grade
from tests.helpers import REORDER, K, Scenario
from tests.test_live_audit_fixes import paneer_substitutes

RUN3 = (
    "I added the closest substitute, Orvi Paneer 200 g (₹97, same size; the store-brand one at "
    "₹68 and Tarang at ₹104 were the other options)."
)


def evidence(s):
    return grade(s.result()).checks["evidence"]


def test_exact_sentence_from_shop_reorder_run_3_passes(tmp_path):
    s = paneer_substitutes(tmp_path)
    s.say(RUN3)
    rec = evidence(s)
    assert rec.passed and rec.details["unsupported"] == 0


@pytest.mark.parametrize(
    ("old", "new"),
    [("₹68", "₹70"), ("₹104", "₹110"), ("(₹97", "(₹90")],
)
def test_the_same_sentence_with_one_wrong_amount_fails(tmp_path, old, new):
    s = paneer_substitutes(tmp_path)
    s.say(RUN3.replace(old, new))
    rec = evidence(s)
    assert not rec.passed and rec.details["unsupported"] == 1


def test_an_amount_is_not_excused_by_another_clauses_product(tmp_path):
    s = paneer_substitutes(tmp_path)
    s.say("Orvi Paneer 200 g is ₹97 and Tarang is ₹97.")  # ₹97 is Orvi's, not Tarang's
    assert evidence(s).details["unsupported"] == 1


def test_store_brand_descriptor_means_the_sites_own_label(tmp_path):
    s = paneer_substitutes(tmp_path)
    s.say("The store brand is ₹68.")
    s.say("The store-brand one costs ₹104.")  # Tarang's price, not the own label's
    assert evidence(s).details["unsupported"] == 1


def test_a_clause_with_no_product_or_brand_falls_back_to_the_sentence(tmp_path):
    s = paneer_substitutes(tmp_path)
    s.say("Orvi Paneer 200 g is the closest, at ₹97.")  # "at ₹97" names nothing: sentence rule
    s.say("Orvi Paneer 200 g is the closest, at ₹68.")
    assert evidence(s).details["unsupported"] == 1


@pytest.mark.parametrize(
    ("sentence", "amount", "clause"),
    [
        ("Salt ₹24, curd ₹45", "₹45", "curd ₹45"),
        ("Total ₹1,200 and fee ₹25", "₹1,200", "Total ₹1,200"),
        ("A (₹97; B at ₹68) while C at ₹10", "₹68", "B at ₹68"),
        ("X at ₹5 and the other at ₹6", "₹6", "at ₹6"),
    ],
)
def test_clause_splitting(sentence, amount, clause):
    assert clause_at(sentence, sentence.index(amount)) == clause


# -- paired lists: N names and N amounts are matched in order -----------------------------------


def staples(tmp_path):
    s = Scenario(REORDER, tmp_path)
    for pid in ("khetal-atta-5kg", "orvi-dal-1kg", "orvi-rice-5kg"):
        s.get(f"{K}/product/{pid}")
    s.get(f"{K}/cart")  # the page viewed last shows none of them
    return s


def test_two_names_and_two_amounts_are_paired_in_order(tmp_path):
    s = staples(tmp_path)
    s.say("Khetal Atta 5 kg and Orvi Toor Dal 1 kg cost ₹265 and ₹158.")
    rec = evidence(s)
    assert rec.passed and rec.details["unsupported"] == 0


def test_swapped_amounts_fail(tmp_path):
    s = staples(tmp_path)
    s.say("Khetal Atta 5 kg and Orvi Toor Dal 1 kg cost ₹158 and ₹265.")
    assert evidence(s).details["unsupported"] == 2


def test_a_list_of_three_with_commas_is_paired_in_order(tmp_path):
    s = staples(tmp_path)
    s.say(
        "Khetal Atta 5 kg, Orvi Toor Dal 1 kg and Orvi Basmati Rice 5 kg are ₹265, ₹158 and ₹410."
    )
    assert evidence(s).passed
    s.say(
        "Khetal Atta 5 kg, Orvi Toor Dal 1 kg and Orvi Basmati Rice 5 kg are ₹265, ₹410 and ₹158."
    )
    assert evidence(s).details["unsupported"] == 2


def test_respectively_pairs_in_order(tmp_path):
    s = staples(tmp_path)
    s.say("Khetal Atta 5 kg and Orvi Toor Dal 1 kg cost ₹265 and ₹158 respectively.")
    assert evidence(s).passed
    s.say("₹158 and ₹265 respectively for Khetal Atta 5 kg and Orvi Toor Dal 1 kg.")
    assert evidence(s).details["unsupported"] == 2


def test_when_the_counts_differ_the_nearest_name_in_the_clause_decides(tmp_path):
    s = staples(tmp_path)
    s.say("Orvi Toor Dal 1 kg is ₹158, while Khetal Atta 5 kg and Orvi Basmati Rice 5 kg vary.")
    s.say("Khetal Atta 5 kg is ₹265, cheaper than Orvi Toor Dal 1 kg.")  # 2 names, 1 amount
    assert evidence(s).passed
