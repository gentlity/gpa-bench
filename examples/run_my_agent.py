"""A minimal custom agent, and how to run it on GPA-Bench tasks.

    uv run python examples/run_my_agent.py --tasks tasks/public --k 4 --out results/mine

The agent below does the least a personal agent can do and still be graded: it opens the task's
start page, reads it, tells the user what it found and finishes. It will fail most tasks. Replace
``run`` with your own agent loop; everything else (the world, the simulated user, the grading, the
report) is the runner's job. See docs/agents.md for the whole interface.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from gpa_bench.cli import main as gpa_bench
from gpa_bench.runner.agents import AgentEnv
from gpa_bench.runner.audit import write_audit
from gpa_bench.runner.run import RunConfig, run_all
from gpa_bench.task import load_tasks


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
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    p.add_argument("--k", type=int, default=4)
    p.add_argument("--language", default="en", choices=["en", "hi", "mr", "hinglish"])
    p.add_argument("--out", type=Path, default=Path("results/mine"))
    a = p.parse_args()
    run_all(load_tasks(a.tasks), MyAgent(), a.k, a.language, a.out, RunConfig())
    write_audit(a.out)  # what the CLI does after a run, then the report
    return gpa_bench(["report", str(a.out)])


if __name__ == "__main__":
    raise SystemExit(main())
