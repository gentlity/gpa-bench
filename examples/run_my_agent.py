"""A minimal custom agent, and how to run it on GPA-Bench tasks.

    uv run python examples/run_my_agent.py --tasks tasks/public --k 1 --out results/mine

The agent below does the least a personal agent can do and still be graded: it opens the task's
start page, reads it, tells the user what it found and finishes. It will fail most tasks. Replace
``run`` with your own agent loop; everything else (the world, the simulated user, the grading, the
report) is the runner's job. See docs/agents.md for the whole interface.

Grading: without ``--judge`` the free-text checks are decided by the parser only and the scores are
not comparable with the published ones. ``--judge builtin`` (needs ANTHROPIC_API_KEY, costs a few
cents) is the judge of the published scores.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from gpa_bench.cli import add_judge_args, execute_run, make_run_judge
from gpa_bench.runner.agents import AgentEnv
from gpa_bench.runner.run import RunConfig
from gpa_bench.task import TaskError, load_tasks


class MyAgent:
    """Anything with a ``name`` and a ``run(env)`` method is an agent."""

    name = "my-agent"

    def run(self, env: AgentEnv) -> None:
        env.browser.navigate(env.task.start_url)  # a path inside the mock world
        page = env.browser.read_page()  # page text plus a numbered list of elements
        # env.browser.click(3), env.browser.type(5, "text"), env.browser.select(7, "value")
        # env.ask_user("...") waits for the simulated user and returns their reply
        env.send_message(f"I opened {env.task.start_url} and read {len(page)} characters.")
        env.finish("I could not finish this task.")  # the final report to the user


def main() -> int:
    p = argparse.ArgumentParser(description="Run MyAgent on GPA-Bench tasks")
    p.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    p.add_argument("--k", type=int, default=4)
    p.add_argument("--language", default="en", choices=["en", "hi", "mr", "hinglish"])
    p.add_argument("--out", type=Path, default=Path("results/mine"))
    add_judge_args(p, "off")
    a = p.parse_args()
    try:
        judge = None if a.judge == "off" else make_run_judge(a)
        tasks = load_tasks(a.tasks)
    except (TaskError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}")
        return 2
    cfg = RunConfig(judge=judge)
    return execute_run(tasks, MyAgent(), a.k, a.language, a.out, cfg)  # run, audit, report


if __name__ == "__main__":
    raise SystemExit(main())
