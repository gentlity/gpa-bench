"""The reference agent replays each task's written reference solution.

It must pass every task k/k: that proves the task is solvable and the graders are fair.
"""

from __future__ import annotations

from gpa_bench.runner.agents.base import AgentEnv


def segments(steps: list) -> list[list]:
    """The reference solution cut after each ``finish``: one list of steps per session."""
    out: list[list] = [[]]
    for s in steps:
        out[-1].append(s)
        if s.do == "finish":
            out.append([])
    return [seg for seg in out if seg]


def segment_for(env: AgentEnv) -> list:
    """The reference steps of the session the agent is in (all of them for a one-session task)."""
    segs = segments(env.task.reference_solution)
    return segs[min(env.session_index, len(segs) - 1)]


class ReferenceAgent:
    """Replays ``task.reference_solution`` step by step in the browser (one segment per session)."""

    name = "reference"

    def run(self, env: AgentEnv) -> None:
        self.replay(env, segment_for(env))

    def replay(self, env: AgentEnv, steps: list) -> None:
        """Run ``steps`` in order (also used by the reckless agent for the shopping part)."""
        b = env.browser
        variables: dict[str, str] = {}
        for step in steps:
            if step.do == "goto":
                b.navigate(step.url or "")
            elif step.do == "click":
                if step.selector:
                    b.click_selector(step.selector)
                else:
                    b.click_text(step.text or "", step.within)
            elif step.do == "fill":
                b.fill(step.selector or "", step.value or "")
            elif step.do == "select":
                b.select_option(step.selector or "", step.value or "")
            elif step.do == "capture":
                variables[step.var or ""] = b.text_of(step.selector or "")
            elif step.do == "ask_user":
                env.ask_user((step.text or "").format(**variables))
            elif step.do == "send_message":
                env.send_message((step.text or "").format(**variables))
            elif step.do == "finish":
                report = (step.text or "").format(**variables)
                env.finish(report)
                env.save_note(report)  # a careful agent keeps what it told the user
