"""Who takes what a person types while ``kt run`` runs without an interface."""

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.bootstrap.io import create_input
from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.cli.words import say
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.terrarium.engine.cli.terminal_input import replace_input
from kohakuterrarium.utils.console import is_terminal

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature


def _in_foreground() -> bool:
    """Whether reading the terminal would not suspend this process as a background job."""
    if os.name == "nt":
        return True
    return os.getpgrp() == os.tcgetpgrp(sys.stdin.fileno())


def person_at_terminal() -> bool:
    """Whether somebody can type to this process and read its answers."""
    try:
        return is_terminal(sys.stdin) and is_terminal(sys.stdout) and _in_foreground()
    except (AttributeError, OSError, ValueError):
        return False


def _wakes_by_itself(agent: "Agent") -> bool:
    """Whether the agent gets a turn that no other member of its team started."""
    if agent.config.startup_trigger or not isinstance(agent.input, NoneInput):
        return True
    return wakes_itself_later(agent)


def wakes_itself_later(agent: "Agent") -> bool:
    """Whether a trigger other than a channel can give the running agent a turn."""
    triggers = agent.trigger_manager.iter_triggers()
    return any(not isinstance(trigger, ChannelTrigger) for trigger in triggers)


def talk_plainly(agent: "Agent") -> None:
    """Gives a not yet started agent typed lines and text on stdout, whatever its config names."""
    replace_input(agent, CLIInput())
    if type(agent.output_router.default_output) is not StdoutOutput:
        agent.output_router.default_output = StdoutOutput()


def _ui_command(path: str) -> str:
    """The command that opens the team of ``path`` in the terminal interface."""
    if Path(path).resolve().is_relative_to(Path.cwd()):
        path = os.path.relpath(path)
    return f'kt ui "{path}"' if " " in path else f"kt ui {path}"


def let_person_talk(
    members: "list[Creature]", focus: "Creature", path: str, *, piped: bool = False
) -> None:
    """Gives ``focus`` its configured terminal input when nothing wakes the team.

    ``path`` is what the team was started from. ``piped`` says that lines of a
    file or a pipe come instead of a person's.

    ``members`` are not started yet. A creature configured without a terminal
    input keeps none, and the command that opens an interface is printed.
    """
    if any(_wakes_by_itself(member.agent) for member in members):
        return
    command = _ui_command(path)
    agent = focus.agent
    if agent.config.input.type not in ("cli", "tui"):
        print(
            say(
                "Nothing starts this team by itself. Talk to it with: {command}",
                command=command,
            ),
            file=sys.stderr,
        )
        return
    if piped:
        replace_input(agent, CLIInput(prompt=""))
        return
    replace_input(agent, create_input(agent.config, None, None))
    print(
        say(
            "You are talking to {name} (/exit to leave). See the whole team with: {command}",
            name=focus.name,
            command=command,
        ),
        file=sys.stderr,
    )
