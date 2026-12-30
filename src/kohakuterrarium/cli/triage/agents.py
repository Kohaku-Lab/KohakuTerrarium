"""Coding-agent discovery, selection, and interactive launch for ``kt triage``."""

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from kohakuterrarium.errors import KTError


@dataclass(frozen=True)
class TriageAgent:
    """An external coding-agent CLI that ``kt triage`` can launch."""

    id: str
    command: str
    label: str
    state_dir_env: str
    default_state_dir: str
    prompt_args: tuple[str, ...] = ()


TRIAGE_AGENTS: tuple[TriageAgent, ...] = (
    TriageAgent(
        id="claude",
        command="claude",
        label="Claude Code",
        state_dir_env="CLAUDE_CONFIG_DIR",
        default_state_dir=".claude",
    ),
    TriageAgent(
        id="codex",
        command="codex",
        label="Codex",
        state_dir_env="CODEX_HOME",
        default_state_dir=".codex",
    ),
    TriageAgent(
        id="antigravity",
        command="agy",
        label="Antigravity",
        state_dir_env="GEMINI_HOME",
        default_state_dir=".gemini",
        prompt_args=("--prompt-interactive",),
    ),
)

AGENT_IDS: tuple[str, ...] = tuple(agent.id for agent in TRIAGE_AGENTS)
_WIN_BATCH_SUFFIXES = (".cmd", ".bat")


class TriageAgentUnavailableError(KTError):
    """Raised when an explicitly requested agent CLI is not on ``PATH``."""

    def __init__(self, command: str) -> None:
        self.command = command
        super().__init__(f"`{command}` is not installed or was not found on PATH.")


class TriageAgentSpawnError(KTError):
    """Raised when spawning the selected agent CLI fails."""

    def __init__(self, command: str, detail: str) -> None:
        self.command = command
        super().__init__(f"Could not start `{command}`: {detail}")


def resolve_agent_state_dir(agent: TriageAgent) -> str:
    """Return the state directory of ``agent`` (env override or home default)."""
    explicit = os.environ.get(agent.state_dir_env, "").strip()
    if explicit:
        return explicit
    return str(Path.home() / agent.default_state_dir)


def detect_installed_agents(
    agents: Sequence[TriageAgent] = TRIAGE_AGENTS,
) -> list[TriageAgent]:
    """Return all supported triage agents whose command is currently on ``PATH``."""
    return [agent for agent in agents if shutil.which(agent.command) is not None]


def match_agent_answer(
    agents: Sequence[TriageAgent], answer: str
) -> TriageAgent | None:
    """Match a user's picker input by 1-based number or case-insensitive agent id."""
    trimmed = answer.strip()
    if not trimmed:
        return None
    for index, agent in enumerate(agents, start=1):
        if str(index) == trimmed:
            return agent
    lowered = trimmed.lower()
    for agent in agents:
        if agent.id == lowered:
            return agent
    return None


def pick_agent(
    agents: Sequence[TriageAgent],
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> TriageAgent | None:
    """Prompt the user to pick one of ``agents``; return ``None`` on cancel/EOF."""
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    menu = "\n".join(
        f"  [{index}] {agent.label}" for index, agent in enumerate(agents, start=1)
    )
    while True:
        writer.write(f"Run triage with:\n{menu}\n> ")
        writer.flush()
        try:
            line = reader.readline()
        except KeyboardInterrupt:
            return None
        if not line or "\x03" in line:
            return None
        picked = match_agent_answer(agents, line)
        if picked is not None:
            return picked


def resolve_spawn_command(
    agent: TriageAgent,
    launch_prompt: str,
    *,
    model: str | None = None,
) -> list[str]:
    """Build the command-line argv for launching ``agent`` from another ``cwd``."""
    found = shutil.which(agent.command)
    executable = os.path.abspath(found) if found is not None else agent.command
    args = [
        *(("--model", model) if model else ()),
        *agent.prompt_args,
        launch_prompt,
    ]
    if sys.platform == "win32" and executable.lower().endswith(_WIN_BATCH_SUFFIXES):
        comspec = os.environ.get("ComSpec") or "cmd.exe"
        return [comspec, "/d", "/c", executable, *args]
    return [executable, *args]


def _terminate_child(child: subprocess.Popen[bytes]) -> None:
    """Stop a running child process (and its tree on Windows) gracefully."""
    if child.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            child.wait(timeout=3)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        child.terminate()
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
    except OSError:
        pass


def run_interactive_session(argv: Sequence[str], *, cwd: Path) -> int:
    """Hand the terminal to the agent CLI and return its process exit code."""
    try:
        child = subprocess.Popen(list(argv), cwd=str(cwd))
    except OSError as exc:
        raise TriageAgentSpawnError(argv[0], str(exc)) from exc
    try:
        code = child.wait()
    except KeyboardInterrupt:
        _terminate_child(child)
        return 130
    return code if code >= 0 else 1


__all__ = [
    "AGENT_IDS",
    "TRIAGE_AGENTS",
    "TriageAgent",
    "TriageAgentSpawnError",
    "TriageAgentUnavailableError",
    "detect_installed_agents",
    "match_agent_answer",
    "pick_agent",
    "resolve_agent_state_dir",
    "resolve_spawn_command",
    "run_interactive_session",
]
