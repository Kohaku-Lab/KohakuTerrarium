"""``kt triage``: write the facts of this KT, choose an agent, and give it the terminal."""

import sys
from collections.abc import Sequence

from kohakuterrarium.hosting.triage.agents import (
    AGENTS,
    Agent,
    chosen_agent,
    installed_agents,
    run_agent,
)
from kohakuterrarium.hosting.triage.folder import PLAYBOOK_FILE, Written, write_folder
from kohakuterrarium.hosting.triage.words import say
from kohakuterrarium.utils.config_dir import with_home
from kohakuterrarium.utils.console import is_terminal

_PROMPT = (
    "Read {file} and follow it: it is your KohakuTerrarium triage playbook, and it "
    "starts with asking the user what went wrong."
)


def triage(
    wanted: str | None = None, model: str | None = None, trouble: Sequence[str] = ()
) -> int:
    """Run ``kt triage`` with the agent named ``wanted``; returns the exit code.

    ``trouble`` is what keeps the rest of KT from starting.
    """
    written = write_folder(trouble)
    installed = installed_agents()
    if wanted:
        agent = chosen_agent(AGENTS, wanted)
    elif len(installed) < 2:
        agent = next(iter(installed), None)
    elif is_terminal(sys.stdin) and is_terminal(sys.stdout):
        if (agent := _ask(installed)) is None:
            print(say("No agent was started."))
            return 0
    else:
        print("\n".join(_which_one(installed, model, written)), file=sys.stderr)
        return 1
    if agent is None:
        found = say("Claude Code, Codex and Antigravity were not found on PATH.")
        print("\n".join((found, *_by_hand(written))))
        return 0
    print(say("Starting {agent}. It will ask what went wrong.", agent=agent.label))
    # The file by its bare name: the agent starts beside it.
    prompt = _PROMPT.format(file=PLAYBOOK_FILE)
    if code := run_agent(agent, prompt, written.folder, model):
        ended = say("{agent} ended with code {code}.", agent=agent.label, code=code)
        print("\n".join(("", ended, *_by_hand(written))))
    return code


def _ask(agents: Sequence[Agent]) -> Agent | None:
    """The agent the user picks; None when they leave the question."""
    listed = [f"  [{n}] {agent.label}" for n, agent in enumerate(agents, start=1)]
    print("\n".join((say("Which agent shall look for the fault?"), *listed)))
    while True:
        try:
            answer = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if agent := chosen_agent(agents, answer):
            return agent


def _which_one(
    agents: Sequence[Agent], model: str | None, written: Written
) -> list[str]:
    named = f' --model "{model}"' if model else ""
    commands = [with_home(f"kt triage --agent {agent.id}{named}") for agent in agents]
    return [
        say("Several agents are installed. Name one:"),
        *(f"  {command}" for command in commands),
        *_by_hand(written),
    ]


def _by_hand(written: Written) -> list[str]:
    """How any agent can be given the same."""
    return [
        "",
        say("Any coding agent can do it: open it in this folder"),
        f"  {written.folder}",
        say("and give it this message:"),
        f"  {_PROMPT.format(file=written.playbook)}",
    ]


__all__ = ["triage"]
