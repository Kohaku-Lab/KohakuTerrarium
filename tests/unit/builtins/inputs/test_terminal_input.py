"""Which inputs own the terminal."""

from kohakuterrarium.builtins.inputs.cli import CLIInput, NonBlockingCLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.inputs.terminal import reads_terminal
from kohakuterrarium.terminal.textual.input import TUIInput


def test_terminal_inputs_are_recognised():
    assert reads_terminal(CLIInput())
    assert reads_terminal(NonBlockingCLIInput())
    assert reads_terminal(TUIInput())
    assert not reads_terminal(NoneInput())
