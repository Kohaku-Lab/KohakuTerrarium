"""Which inputs own the terminal, and taking it from one."""

from kohakuterrarium.builtins.inputs.cli import CLIInput, NonBlockingCLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.tui.input import TUIInput
from kohakuterrarium.terrarium.engine.cli.terminal_input import (
    reads_terminal,
    replace_input,
)


class _Agent:
    def __init__(self):
        self.input = CLIInput()
        self.commands_on = None

    def _init_user_commands(self):
        self.commands_on = self.input


def test_terminal_inputs_are_recognised():
    assert reads_terminal(CLIInput())
    assert reads_terminal(NonBlockingCLIInput())
    assert reads_terminal(TUIInput())
    assert not reads_terminal(NoneInput())


def test_the_replacement_gets_the_commands():
    agent = _Agent()
    replace_input(agent)
    assert isinstance(agent.input, NoneInput) and agent.commands_on is agent.input
    other = NoneInput()
    replace_input(agent, other)
    assert agent.input is other and agent.commands_on is other
