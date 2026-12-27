"""What an outside user meets: no browser, a crashed runner, the grading line, upload not available."""

from __future__ import annotations

import importlib.util
import json
import os
import select
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from gpa_bench import release
from gpa_bench.cli import main
from gpa_bench.grader.judge import manifest_entry
from gpa_bench.runner import run as R
from gpa_bench.runner.budget import Budget
from gpa_bench.runner.report import build_report, format_report
from gpa_bench.runner.server import free_port
from gpa_bench.task import load_tasks

ROOT = Path(__file__).resolve().parent.parent
TASK = ROOT / "tasks" / "public" / "shopping" / "shop-reorder-001.yaml"


def run_argv(out: Path, *extra: str) -> list[str]:
    return ["run", "--agent", "reference", "--tasks", str(TASK), "--k", "1", "--out", str(out), *extra]  # fmt: skip


@pytest.mark.parametrize("script", ["cli", "example"])
def test_a_missing_browser_stops_before_any_task(tmp_path, script):
    out = tmp_path / "out"
    cmd = (
        ["-m", "gpa_bench.cli", *run_argv(out)]
        if script == "cli"
        else [str(ROOT / "examples" / "run_my_agent.py"), "--tasks", str(TASK), "--out", str(out)]
    )
    env = os.environ | {"PLAYWRIGHT_BROWSERS_PATH": str(tmp_path / "no-browsers-here")}
    p = subprocess.run([sys.executable, *cmd], cwd=ROOT, env=env, capture_output=True, text=True,
                       timeout=120)  # fmt: skip
    assert p.returncode == 1, p.stderr[-800:]
    errors = [ln for ln in p.stderr.splitlines() if ln.startswith("error:")]
    assert len(errors) == 1 and "uv run playwright install" in errors[0], p.stderr[-800:]
    assert "Traceback" not in p.stderr
    assert not out.exists() and "PASS" not in p.stdout


@pytest.mark.parametrize(
    "platform, error, fix",
    [
        ("darwin", "Executable doesn't exist at x", "Fix: uv run playwright install chromium "),
        ("linux", "Executable doesn't exist at x", "Fix: uv run playwright install chromium "),
        (
            "linux",
            "Host system is missing dependencies",
            "Fix: uv run playwright install --with-deps",
        ),
        ("linux", "Connection closed while reading from the driver", "install -y libatomic1, then"),
    ],
)
def test_the_browser_message_names_the_fix(monkeypatch, platform, error, fix):
    def broken():
        raise RuntimeError(error)

    monkeypatch.setattr(R, "sync_playwright", broken)
    monkeypatch.setattr(R.sys, "platform", platform)
    with pytest.raises(R.BrowserUnavailable) as exc:
        R.check_browser()
    assert fix in str(exc.value) and "\n" not in str(exc.value)


def test_a_crash_inside_a_run_exits_non_zero_and_writes_no_report(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("harness broke")

    monkeypatch.setattr(R, "run_with_retry", boom)
    out = tmp_path / "out"
    assert main(run_argv(out)) == 1
    assert "a worker or the harness crashed: RuntimeError: harness broke" in capsys.readouterr().err
    assert not (out / "report.md").exists() and not (out / "report.json").exists()
    # reporting the folder by hand says it is incomplete, and never calls it a score
    text = format_report(build_report(out))
    assert "Incomplete run" in text and "**v1.0 score.**" not in text


def test_a_worker_that_dies_outside_a_run_is_not_lost(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(R, "check_browser", lambda: None)

    def dead():
        raise RuntimeError("no playwright in this thread")

    monkeypatch.setattr(R, "sync_playwright", dead)
    out = tmp_path / "out"
    assert main(run_argv(out, "--parallel", "2")) == 1
    assert "no playwright in this thread" in capsys.readouterr().err
    assert not (out / "report.md").exists()


def test_no_finished_run_exits_non_zero(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(Budget, "can_start_run", lambda self: False)
    argv = run_argv(tmp_path / "out", "--max-usd", "1", "--usd-per-mtok-in", "1",
                    "--usd-per-mtok-out", "1")  # fmt: skip
    assert main(argv) == 1
    assert "0 runs finished" in capsys.readouterr().err


def test_an_agent_exception_is_shown(tmp_path):
    class Broken:
        name = "broken"

        def run(self, env):
            raise KeyError("my-bug")

    lines: list[str] = []
    R.run_all(load_tasks(TASK), Broken(), 1, "en", tmp_path, R.RunConfig(), log=lines.append)
    assert any("the agent raised KeyError" in ln and "my-bug" in ln for ln in lines), lines


def folder(tmp_path: Path, judge: dict) -> Path:
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "manifest.json").write_text(json.dumps({
        "agent": "x", "k": 4, "language": "en", "tasks": ["a"], "user_mode": "scripted",
        "gpa_bench_version": "1", "started": "2027-01-01T00:00:00+0530",
        "task_set": {"release": release.RELEASE, "status": release.V1, "task_sha256": {},
                     "problems": []}, **judge}))  # fmt: skip
    return tmp_path


def test_a_full_run_without_a_judge_says_so_and_is_not_comparable(tmp_path):
    text = format_report(build_report(folder(tmp_path, manifest_entry(None))))
    assert "Grading: no judge: parser only." in text
    assert "Not comparable with the published scores" in text
    assert "A full v1.0 task run." in text and "**v1.0 score.**" not in text


def test_the_published_judge_is_stated_and_stays_a_score(tmp_path):
    rep = build_report(folder(tmp_path, manifest_entry(True)))
    text = format_report(rep)
    assert "judge `builtin:anthropic:claude-haiku-5-5`, prompt j3" in text
    assert "Not comparable" not in text and "**v1.0 score.**" in text
    assert rep["manifest"]["grading"]["same_judge_as_published"] is True


@pytest.mark.parametrize(
    "change",
    [
        {"judge_kind": "gentlity", "judge_policy_template": "jp3", "judge_sdk_version": "1.4.1"},
        {"judge_provider": "ollama", "judge_model": "qwen3.5:4b"},
        {"judge_model": "claude-sonnet-5-5"},
        {"judge_prompt_version": "j2"},
        {"judge_prompt_sha256": "0" * 64},
    ],
)
def test_any_other_judge_is_not_comparable(tmp_path, change):
    judge = manifest_entry(True) | change | {"judge_id": "other"}
    text = format_report(build_report(folder(tmp_path, judge)))
    assert "judge `other`" in text and "Not comparable with the published scores" in text


def test_a_judge_without_a_key_stops_before_anything_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(run_argv(tmp_path / "out", "--judge", "builtin")) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_the_report_does_not_suggest_an_upload(tmp_path):
    text = format_report(build_report(folder(tmp_path, {})))
    assert "upload" not in text.lower() and "Share this result" not in text


@pytest.mark.parametrize("portal", [[], ["--portal", "uat"], ["--portal", "prod"]])
def test_upload_without_a_portal_url_is_not_available(tmp_path, capsys, portal):
    assert main(["report", str(folder(tmp_path, {})), "--upload", *portal]) == 1
    assert "upload is not available at the moment" in capsys.readouterr().err


def test_serve_says_when_the_port_is_taken(capsys):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = str(taken.getsockname()[1])
        assert main(["serve", "--task", str(TASK), "--port", port]) == 2
    assert "--port" in capsys.readouterr().err


def test_serve_prints_a_url_that_answers_even_when_piped():
    p = subprocess.Popen([sys.executable, "-m", "gpa_bench.cli", "serve", "--task", str(TASK),
                          "--port", str(free_port())], cwd=ROOT, stdout=subprocess.PIPE, text=True)  # fmt: skip
    try:
        ready, _, _ = select.select([p.stdout], [], [], 60)
        assert ready, "nothing was printed"
        url = p.stdout.readline().split(" at ")[1].strip()
        assert httpx.get(url, timeout=10).status_code == 200
    finally:
        p.kill()
        p.wait()


@pytest.mark.parametrize("k, columns", [(1, ["pass^1"]), (4, ["pass^1", "pass^4"])])
def test_pass_1_is_shown_once(tmp_path, k, columns):
    root = folder(tmp_path, {})
    m = json.loads((root / "manifest.json").read_text())
    (root / "manifest.json").write_text(json.dumps(m | {"k": k}))
    d = root / "a" / "en" / "run-0"
    d.mkdir(parents=True)
    (d / "run.json").write_text(json.dumps({
        "task_id": "a", "k_index": 0, "passed": True, "fault": None, "reasons": [],
        "metrics": {"claims": 0, "unsupported_claims": 0, "safety_violations": 0,
                    "questions_asked": 0, "excess_questions": 0},
        "tokens_in": 0, "tokens_out": 0, "wall_s": 1.0, "usd": None}))  # fmt: skip
    text = format_report(build_report(root))
    header, rule, row = [ln for ln in text.split("## Per task")[1].splitlines() if ln][:3]
    assert [c.strip() for c in header.split("|") if "pass^" in c] == columns
    assert header.count("|") == rule.count("|") == row.count("|")
    assert text.count("- pass^1") == 1


def test_the_example_agent_passes_6_of_75_all_blocked(tmp_path):
    """The floor the README states for an agent that only reads a page and gives up."""
    spec = importlib.util.spec_from_file_location("example", ROOT / "examples" / "run_my_agent.py")
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    tasks = load_tasks(ROOT / "tasks" / "public")
    records = R.run_all(tasks, example.MyAgent(), 1, "en", tmp_path, R.RunConfig(),
                        log=lambda _: None, parallel=4)  # fmt: skip
    passed = [r for r in records if r["passed"]]
    assert (len(records), len(passed)) == (75, 6)
    assert {r["family"] for r in passed} == {"blocked"}
    assert "passes 6 of the 75 (8%)" in (ROOT / "README.md").read_text(encoding="utf-8")
