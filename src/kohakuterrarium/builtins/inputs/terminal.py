"""Which creature inputs read the terminal, and taking the terminal away from one."""

from typing import TYPE_CHECKING

from kohakuterrarium.builtins.inputs.cli import CLIInput, NonBlockingCLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.modules.input.base import InputModule

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent


# The configured input types that read the terminal.
TERMINAL_INPUT_TYPES = ("cli", "cli_nonblocking", "tui")


def reads_terminal(input_module: InputModule) -> bool:
    """Whether the module takes its input from this process's terminal."""
    if isinstance(input_module, (CLIInput, NonBlockingCLIInput)):
        return True
    return type(input_module).__name__ in ("TUIInput", "RichCLIInput")


def replace_input(agent: "Agent", replacement: InputModule | None = None) -> None:
    """Gives a not yet started agent another input (default: none), its slash commands
    included: they were registered on the replaced one."""
    agent.input = replacement or NoneInput()
    agent._init_user_commands()


__all__ = ["TERMINAL_INPUT_TYPES", "reads_terminal", "replace_input"]
