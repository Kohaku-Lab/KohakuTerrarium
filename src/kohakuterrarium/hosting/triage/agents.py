"""The coding agents that ``kt triage`` can start, and starting one in this terminal."""

import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.errors import KTError
from kohakuterrarium.hosting.triage.words import say

_SCRIPTS = (".cmd", ".bat")


@dataclass(frozen=True)
class Agent:
    """A coding agent: its name for ``--agent``, its program, and what people call it."""

    id: str
    command: str
    label: str
    # What stands before the first message.
    before_prompt: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        """What ``--agent`` takes for it."""
        return tuple(dict.fromkeys((self.id, self.command)))


AGENTS = (
    Agent("claude", "claude", "Claude Code"),
    Agent("codex", "codex", "Codex"),
    Agent("antigravity", "agy", "Antigravity", ("--prompt-interactive",)),
)


class AgentNotStartedError(KTError):
    """A coding agent is not installed, or this computer does not start it."""


def installed_agents() -> list[Agent]:
    """The agents whose program is on PATH."""
    return [agent for agent in AGENTS if shutil.which(agent.command)]


def chosen_agent(agents: Sequence[Agent], answer: str) -> Agent | None:
    """The one of ``agents`` that ``answer`` names, by its number in the list or its name."""
    answer = answer.strip().lower()
    for number, agent in enumerate(agents, start=1):
        if answer in (str(number), agent.label.lower(), *agent.names):
            return agent
    return None


def command_line(
    program: str, agent: Agent, prompt: str, model: str | None = None
) -> list[str] | str:
    """What starts ``program``, the one of ``agent``, with ``prompt`` as first message.

    A script of Windows gets one line for its shell, which with ``/s`` takes off the
    outermost quotes and leaves those around each part.
    """
    model_args = ("--model", model) if model else ()
    args = [program, *model_args, *agent.before_prompt, prompt]
    if os.name != "nt" or not program.lower().endswith(_SCRIPTS):
        return args
    shell = os.environ.get("COMSPEC") or "cmd.exe"
    parts = " ".join(f'"{arg}"' for arg in args)
    return f'"{shell}" /d /s /c "{parts}"'


def run_agent(agent: Agent, prompt: str, folder: Path, model: str | None = None) -> int:
    """Give this terminal to ``agent`` in ``folder`` until it ends; returns its exit code.

    Ctrl-C is meant for the agent, which decides itself whether it ends.
    """
    program = shutil.which(agent.command)
    if program is None:
        raise AgentNotStartedError(
            say("{command} was not found on PATH.", command=agent.command)
        )
    line = command_line(os.path.abspath(program), agent, prompt, model)
    try:
        child = subprocess.Popen(line, cwd=folder)
    except OSError as exc:
        raise AgentNotStartedError(
            say("{command} does not start: {error}", command=agent.command, error=exc)
        ) from exc
    while True:
        try:
            code = child.wait()
        except KeyboardInterrupt:
            continue
        return code if code >= 0 else 128 - code


__all__ = [
    "AGENTS",
    "Agent",
    "AgentNotStartedError",
    "chosen_agent",
    "command_line",
    "installed_agents",
    "run_agent",
]
