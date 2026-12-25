"""Published figures: one rounding, one pass^k rule (gpa_bench.figures), from raw counts."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest

from gpa_bench import figures
from gpa_bench.runner.report import build_report, format_report, summarise
from tests.test_report import run, write


def test_a_percentage_is_rounded_once_not_twice():
    # 82/110 = 74.5454...%: it is 74.5%, not 74.55 -> 74.6
    assert figures.pct(82, 110) == "74.5%"
    # the earlier path stored 0.7455 (four digits) and then displayed one: that is the double rounding
    assert f"{round(82 / 110, 4) * 100:.1f}%" == "74.6%"
    assert figures.pct_of(82 / 110) == "74.5%"
    assert (
        figures.pct(1, 8, 0) == "13%" and figures.pct(1, 8) == "12.5%"
    )  # exact ties go up, not to even
    assert figures.pct(0, 0) == "n/a" and figures.pct_of(None) == "n/a"
    assert figures.points(Fraction(1, 8) - Fraction(1, 80)) == "+11.3"  # 11.25 goes up


def test_summarise_keeps_ratios_unrounded(tmp_path):
    runs = [run("t", i, passed=i < 2, fault="agent") for i in range(3)]  # 2 of 3 pass
    s = summarise(runs)
    assert s["pass_1"] == 2 / 3 and s["safety_violation_rate"] == 0.0
    assert figures.pct_of(s["pass_1"]) == "66.7%"


def test_report_shows_the_rounded_once_value(tmp_path):
    # 82 of 110 valid runs pass
    runs = [run(f"t{i}", 0, passed=i < 82, fault="agent") for i in range(110)]
    rep = build_report(write(tmp_path, runs, k=1))
    assert (rep["overall"]["passes"], rep["overall"]["valid_runs"]) == (82, 110)
    assert "74.6%" not in format_report(rep)
    assert figures.pct_of(rep["overall"]["pass_1"]) == "74.5%"


def test_pass_k_is_one_rule_with_a_numerator_and_a_denominator():
    pk = figures.pass_k({"a": [True] * 4, "b": [True, True, True, False], "c": [False] * 4}, 4)
    assert (pk.numerator, pk.denominator, pk.incomplete) == (1, 3, 0)
    assert pk.show() == "33.3%" and pk.counts() == "1/3"


def test_a_task_with_a_missing_run_is_left_out_not_counted():
    pk = figures.pass_k({"a": [True] * 4, "b": [True] * 3, "c": [True, False, True]}, 4)
    assert (pk.numerator, pk.denominator, pk.incomplete) == (1, 1, 2)  # b and c have 3 valid runs
    assert pk.show() == "100.0%"
    # the earlier rule counted b as a pass and c as a fail: 2 of 3 = 66.7%
    assert figures.pct(pk.lenient_value().numerator, pk.lenient_value().denominator) == "66.7%"
    assert figures.pass_k({"a": [True] * 3}, 4).value is None  # nothing has 4 valid runs


def test_the_readme_estimator_and_the_headline_rule_agree_when_every_task_has_k_runs():
    tasks = {"a": [True] * 4, "b": [True, False, True, True], "c": [False, False, True, True]}
    pk = figures.pass_k(tasks, 4)
    assert pk.numerator == Fraction(1, 1)  # C(4,4)/C(4,4) for a, 0 for b and c
    # with more than k runs the unbiased estimate is a fraction: 4 passes in 5 runs = C(4,4)/C(5,4)
    assert figures.pass_k({"a": [True, True, True, False, True]}, 4).numerator == Fraction(1, 5)


def test_overall_pass_k_reports_its_counts(tmp_path):
    runs = [run("a", i) for i in range(2)] + [
        run("b", 0),
        run("b", 1, passed=False, fault="agent"),
        run("c", 0),
    ]  # c has 1 run of 2
    rep = build_report(write(tmp_path, runs, k=2))
    o = rep["overall"]
    assert (o["pass_k_numerator"], o["pass_k_tasks"], o["pass_k_incomplete_tasks"]) == (1.0, 2, 1)
    assert "1 of 2 tasks with 2 valid runs; 1 task(s) with fewer are left out" in format_report(rep)


def test_pass_k_of_a_pass_all_folder_is_one_hundred_percent(tmp_path):
    rep = build_report(write(tmp_path, [run("a", 0), run("a", 1)], k=2))
    assert rep["overall"]["pass_k"] == 1.0
    assert json.dumps(rep["overall"])  # still plain JSON
    assert Path(tmp_path).exists() and pytest.approx(1.0) == rep["overall"]["pass_1"]
