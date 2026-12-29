"""``kt triage`` — investigate a KohakuTerrarium problem with a coding agent."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.cli.triage.agents import (
    TRIAGE_AGENTS,
    TriageAgent,
    TriageAgentUnavailableError,
    detect_installed_agents,
    pick_agent,
    resolve_agent_state_dir,
    resolve_spawn_command,
    run_interactive_session,
)
from kohakuterrarium.cli.triage.playbook import build_triage_launch_prompt
from kohakuterrarium.cli.triage.session import TriageSession, write_triage_session


def _quote_word(word: str) -> str:
    """Quote one CLI argument for display in a re-run command."""
    if os.name == "nt":
        return subprocess.list2cmdline([word])
    return shlex.quote(word)


def describe_triage_files(session: TriageSession) -> list[str]:
    """Lines naming the written prompt and context files."""
    return [
        "The triage prompt and machine context were written to:",
        f"  {session.prompt_file_path}",
        f"  {session.context_file_path}",
    ]


def format_rerun_command(
    agent_id: str, *, home_dir: str = "", model: str | None = None
) -> str:
    """Build a copy-pasteable ``kt triage`` command selecting ``agent_id``."""
    parts = ["kt", "triage"]
    if home_dir:
        parts.extend(["--home-dir", _quote_word(home_dir)])
    parts.extend(["--agent", _quote_word(agent_id)])
    if model:
        parts.extend(["--model", _quote_word(model)])
    return " ".join(parts)


def _launched_as(
    *, home_dir: str = "", agent: str | None = None, model: str | None = None
) -> str:
    """Summarize how ``kt triage`` was invoked for ``context.md``."""
    parts = ["kt", "triage"]
    if home_dir:
        parts.extend(["--home-dir", _quote_word(home_dir)])
    if agent:
        parts.extend(["--agent", _quote_word(agent)])
    if model:
        parts.extend(["--model", _quote_word(model)])
    return " ".join(parts)


def triage_cli(
    *,
    agent: str | None = None,
    model: str | None = None,
    home_dir: str = "",
) -> int:
    """Write triage context + playbook and launch a coding agent CLI in that folder."""
    home = Path(home_dir) if home_dir else None
    session = write_triage_session(
        home,
        launched_as=_launched_as(home_dir=home_dir, agent=agent, model=model),
    )

    installed = detect_installed_agents()
    selected: TriageAgent | None = None

    if agent is not None:
        selected = next((one for one in installed if one.id == agent), None)
        if selected is None:
            command = next(
                (one.command for one in TRIAGE_AGENTS if one.id == agent), agent
            )
            raise TriageAgentUnavailableError(command)
    elif len(installed) == 1:
        selected = installed[0]
    elif len(installed) > 1:
        if not is_terminal(sys.stdin) or not is_terminal(sys.stdout):
            reruns = [
                f"  {format_rerun_command(one.id, home_dir=home_dir, model=model)}"
                for one in installed
            ]
            lines = [
                "Multiple supported agent CLIs are installed and this shell is not an interactive terminal.",
                "",
                "Re-run with one of:",
                *reruns,
                "",
                *describe_triage_files(session),
                "",
                "Or paste the prompt file into any coding agent to run triage by hand.",
            ]
            print("\n".join(lines), file=sys.stderr)
            return 1
        selected = pick_agent(installed)
        if selected is None:
            print("\nNo agent started.")
            return 0

    if selected is None:
        lines = [
            "No supported agent CLI (claude, codex, agy) was found on this machine.",
            "",
            *describe_triage_files(session),
            "",
            "Paste the prompt file into any coding agent to run triage by hand.",
        ]
        print("\n".join(lines))
        return 0

    launch_prompt = build_triage_launch_prompt(session.prompt_file_path)
    argv = resolve_spawn_command(selected, launch_prompt, model=model)
    print(f"Starting {selected.label}. It will ask what went wrong.\n")
    exit_code = run_interactive_session(argv, cwd=session.session_dir)
    if exit_code != 0:
        state_dir = resolve_agent_state_dir(selected)
        lines = [
            "",
            f"{selected.label} exited with code {exit_code}.",
            "",
            f"{selected.label} keeps its state in {state_dir}.",
            f"If that drive is out of space, free some up or set {selected.state_dir_env} to a folder on another drive.",
            "",
            *describe_triage_files(session),
            "",
            f"To retry, start `{selected.command}` yourself with any flags it suggested, or use any coding agent, and give it this prompt:",
            launch_prompt,
        ]
        print("\n".join(lines))
    return exit_code


def dispatch_triage(args) -> int:
    """Dispatch parsed ``kt triage`` arguments."""
    return triage_cli(
        agent=args.agent,
        model=args.model,
        home_dir=getattr(args, "home_dir", "") or "",
    )


__all__ = [
    "describe_triage_files",
    "dispatch_triage",
    "format_rerun_command",
    "triage_cli",
]
