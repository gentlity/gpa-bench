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


def test_all_four_passed_is_a_pass_and_only_that():
    ak = figures.pass_all_k({"a": [True] * 4, "b": [True, True, True, False], "c": [False] * 4}, 4)
    assert (ak.passed, ak.failed, ak.unknown) == (1, 2, 0)
    assert ak.show() == "33.3%" and ak.counts() == "1/3" and ak.lower == ak.upper


def test_a_missing_run_with_a_failure_is_settled_as_failed():
    ak = figures.pass_all_k(
        {"a": [True] * 4, "b": [True, False, True]}, 4
    )  # b: 3 valid runs, one failed
    assert figures.task_status([True, False, True]) == "failed"
    assert (ak.passed, ak.failed, ak.unknown) == (1, 1, 0) and ak.show() == "50.0%"


def test_a_missing_run_with_no_failure_is_unknown_and_shown_as_a_range():
    ak = figures.pass_all_k({"a": [True] * 4, "b": [True] * 3, "c": [False] * 4}, 4)
    assert figures.task_status([True] * 3) == "unknown"
    assert (ak.passed, ak.failed, ak.unknown) == (1, 1, 1)
    assert ak.lower == Fraction(1, 3) and ak.upper == Fraction(2, 3)
    assert ak.show() == "33.3%-66.7%" and ak.counts() == "1-2/3"
    # a task with no valid run at all is unknown too
    assert figures.pass_all_k({"a": [True] * 4}, 4, ["a", "z"]).unknown == 1


def test_the_unbiased_estimate_is_a_different_thing_with_its_own_name():
    u = figures.unbiased_pass_k(
        {"a": [True] * 4, "b": [True, True, True, False, True], "c": [True] * 3}
    )
    assert (u.numerator, u.denominator, u.incomplete) == (
        Fraction(6, 5),
        2,
        1,
    )  # 1 + 1/5; c left out
    assert figures.unbiased_pass_k({"a": [True] * 3}).value is None


def test_overall_pass_k_reports_tasks_passed_failed_and_unknown(tmp_path):
    runs = [run("a", i) for i in range(2)] + [
        run("b", 0),
        run("b", 1, passed=False, fault="agent"),
        run("c", 0),
    ]
    rep = build_report(write(tmp_path, runs, k=2))  # c has 1 run of 2 and no failure: unknown
    o = rep["overall"]
    assert (o["pass_k_passed"], o["pass_k_failed"], o["pass_k_unknown"], o["pass_k_tasks"]) == (
        1,
        1,
        1,
        3,
    )
    assert (o["pass_k"], o["pass_k_upper"]) == (1 / 3, 2 / 3)
    text = format_report(rep)
    assert "1 of 3 tasks passed; 1 failed; 1 unknown" in text and "as passed 67%" in text


def test_pass_k_of_a_pass_all_folder_is_one_hundred_percent(tmp_path):
    rep = build_report(write(tmp_path, [run("a", 0), run("a", 1)], k=2))
    assert rep["overall"]["pass_k"] == 1.0
    assert json.dumps(rep["overall"])  # still plain JSON
    assert Path(tmp_path).exists() and pytest.approx(1.0) == rep["overall"]["pass_1"]
