"""Grader: outcome, safety, evidence and candour checks over a run's state, events and transcript."""

from gpa_bench.grader.checks import CheckRecord
from gpa_bench.grader.grade import Grade, grade

__all__ = ["CheckRecord", "Grade", "grade"]
