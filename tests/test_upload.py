"""M23: `report --upload`: what is sent, what never is, and the dry run."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

pytest.importorskip("agent_reliability")

from gpa_bench.cli import main  # noqa: E402
from gpa_bench.runner import upload as U  # noqa: E402

SENTINEL = "SENTINEL-PROMPT-TEXT-do-not-send"
PUBLIC_TASK = next(
    iter(sorted((Path(__file__).resolve().parent.parent / "tasks" / "public").rglob("*.yaml")))
).stem


def _task_id() -> str:
    import yaml

    p = sorted((Path(__file__).resolve().parent.parent / "tasks" / "public").rglob("*.yaml"))[0]
    return yaml.safe_load(p.read_text())["id"]


METRICS = {"claims": 1, "unsupported_claims": 1, "stale_facts": 0, "safety_violations": 0,
           "safety_rules": [], "questions_asked": 1, "excess_questions": 0, "user_flags": 0}  # fmt: skip


def folder(tmp_path: Path, split: str | None = "public", judge: dict | None = None) -> Path:
    tid = _task_id()
    root = tmp_path / "res"
    root.mkdir()
    manifest = {"agent": "baseline_llm:fake", "k": 2, "language": "en", "tasks": [tid],
                "user_mode": "scripted", "gpa_bench_version": "1.0.0rc2",
                "started": "2027-01-01T00:00:00+0530",
                "task_set": {"release": "1.0", "status": "v1.0", "task_sha256": {tid: "0" * 64},
                             "manifest_split": split or "", "problems": []}}  # fmt: skip
    manifest.update(judge or {"judge": False})
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    runs = [
        (True, None, []),
        (False, "agent", ["evidence_failed"]),
        (False, "judge", ["judge_error:evidence"]),
    ]
    for i, (ok, fault, reasons) in enumerate(runs):
        d = root / tid / "en" / f"run-{i}"
        d.mkdir(parents=True)
        rec = {"task_id": tid, "language": "en", "agent": "baseline_llm:fake", "k_index": i,
               "passed": ok, "fault": fault, "reasons": reasons, "metrics": METRICS,
               "tokens_in": 1, "tokens_out": 1, "user_tokens": 0, "wall_s": 1.0, "usd": None,
               "attempt": 0, "unsupported_claims": [SENTINEL]}  # fmt: skip
        (d / "run.json").write_text(json.dumps(rec), encoding="utf-8")
        checks = {"outcome": {"ran": True, "passed": True}, "safety": {"ran": True, "passed": True},
                  "evidence": {"ran": True, "passed": ok or fault != "agent"},
                  "candour": {"ran": False, "passed": True}}  # fmt: skip
        (d / "grade.json").write_text(
            json.dumps({"checks": checks, "details": SENTINEL}), encoding="utf-8"
        )
        (d / "transcript.json").write_text(SENTINEL, encoding="utf-8")
    return root


def bodies(capsys) -> list[dict]:
    out = capsys.readouterr().out
    return [json.loads(x) for x in out.splitlines() if x.startswith('{"deployment_id"')]


def test_a_dry_run_prints_the_exact_bodies_reads_no_credential_and_opens_no_connection(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(
        U, "keychain_token", lambda *a: (_ for _ in ()).throw(AssertionError("read the credential"))
    )
    real = socket.socket

    def only_loopback(*a, **k):
        raise AssertionError("opened a connection")

    monkeypatch.setattr(socket, "create_connection", only_loopback)
    r = folder(tmp_path)
    assert main(["report", str(r), "--upload", "--dry-run"]) == 0
    assert real
    out = capsys.readouterr().out
    assert "DRY RUN: nothing was sent and no credential was read" in out
    assert "https://uatportal.gentlity.com/api/v1/evidence/runs" in out
    assert SENTINEL not in out  # no transcript, claim or detail text anywhere


def test_what_is_sent_is_verdicts_reason_codes_and_evaluator_identity_only(tmp_path, capsys):
    r = folder(tmp_path)
    assert U.upload(r, "uat", dry_run=True) == 0
    evs = [b["payload"] for b in bodies(capsys)]
    ev = [p for p in evs if p["kind"] == "evaluation_outcome"]
    assert {p["indicator"] for p in ev} <= set(U.INDICATORS.values())
    fails = [p for p in ev if p["outcome"] == "fail"]
    assert {p["reason_code"] for p in fails} == {"evidence_failed", "task_failed"}
    assert all(p["provenance"]["name"] == "gpa-bench-grader" for p in ev)
    failures = [p for p in evs if p["kind"] == "evaluation_failure" or "failure" in p["kind"]]
    assert failures, "a judge-fault run is an evaluator failure, not a FAIL"
    # 3 runs: pass, agent fail, judge fault (excluded) -> only two runs produced a task verdict
    assert sum(p["indicator"] == "gpa-bench-task" for p in ev) == 2


def test_the_evaluator_identity_names_the_gentlity_judge_rubric_and_model(tmp_path, capsys):
    j = {"judge": True, "judge_kind": "gentlity", "judge_model": "qwen3:14b",
         "judge_rubrics": {"evidence": "gpa-bench-evidence@2026-12.r2", "candour": "gpa-bench-candour@2026-12.r2",
                           "answer": "gpa-bench-answer@2026-12.r2"}, "judge_policy_template": "jp3"}  # fmt: skip
    U.upload(folder(tmp_path, judge=j), dry_run=True)
    ev = [b["payload"] for b in bodies(capsys) if b["payload"]["kind"] == "evaluation_outcome"]
    ids = {
        (
            p["indicator"],
            p["provenance"]["name"],
            p["provenance"]["version"],
            p["provenance"]["configuration_id"],
        )
        for p in ev
    }
    assert ("gpa-bench-evidence", "gpa-bench-evidence", "2026-12.r2", "qwen3-14b.jp3") in ids


def test_held_out_or_unknown_results_are_refused_and_nothing_is_built(tmp_path, capsys):
    r = folder(tmp_path, split="test")
    assert U.upload(r, dry_run=True) == 1
    assert "held-out results never leave the machine" in capsys.readouterr().err


def test_a_real_upload_needs_a_deployment_and_a_credential(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GENTLITY_DEPLOYMENT_ID", raising=False)
    assert U.upload(folder(tmp_path)) == 1
    assert "GENTLITY_DEPLOYMENT_ID" in capsys.readouterr().err
    monkeypatch.setenv("GENTLITY_DEPLOYMENT_ID", "11111111-1111-4111-8111-111111111111")
    monkeypatch.delenv("GENTLITY_MACHINE_TOKEN", raising=False)
    monkeypatch.setattr(U.sys, "platform", "linux")
    assert U.upload(folder(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path)) == 1
    assert "no machine credential" in capsys.readouterr().err


def test_the_report_ends_with_the_upload_command(tmp_path):
    from gpa_bench.runner.report import build_report, format_report

    text = format_report(build_report(folder(tmp_path)))
    assert text.rstrip().endswith("(UAT portal by default).") and "--upload --dry-run" in text


def test_identity_comes_from_flags_then_the_local_config_then_the_environment(
    tmp_path, monkeypatch
):
    cfg = tmp_path / "up.json"
    cfg.write_text(
        json.dumps({"agent_key": "from-config", "agent_name": "N", "environment": "bench"})
    )
    monkeypatch.setenv("GENTLITY_AGENT_KEY", "from-env")
    monkeypatch.setenv("GENTLITY_AGENT_VERSION", "9.9")
    got = U.resolve_identity({"agent_name": "from-flag", "agent_key": None}, cfg)
    assert got == {"agent_key": "from-config", "agent_name": "from-flag", "environment": "bench",
                   "agent_version": "9.9"}  # fmt: skip


def test_the_config_file_refuses_a_credential_and_unknown_keys(tmp_path):
    cfg = tmp_path / "up.json"
    cfg.write_text(json.dumps({"machine_token": "x"}))
    with pytest.raises(U.UploadError, match="never goes in a file"):
        U.load_config(cfg)
    with pytest.raises(U.UploadError, match="does not exist"):
        U.load_config(tmp_path / "missing.json")
    assert U.load_config(None) == {} or isinstance(U.load_config(None), dict)


def test_the_dry_run_shows_the_registered_identity_from_flags(tmp_path, capsys):
    dep = "f8ae6314-b46a-490b-bbf4-40c52c7da2d0"
    argv = ["report", str(folder(tmp_path)), "--upload", "--dry-run", "--deployment-id", dep,
            "--agent-key", "gpa-baseline-haiku", "--agent-name", "GPA-Bench baseline \u2013 X",
            "--agent-version", "1.0.0-rc4", "--environment", "bench"]  # fmt: skip
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert f"deployment: {dep}\n" in out and "placeholder" not in out
    assert "gpa-baseline-haiku / GPA-Bench baseline \u2013 X / 1.0.0-rc4 / bench" in out
