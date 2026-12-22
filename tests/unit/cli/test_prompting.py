"""Questions of ``kt`` commands met by Ctrl-C or a closed standard input."""

import builtins

import pytest

from kohakuterrarium.cli import _main


@pytest.mark.parametrize("stop", [EOFError, KeyboardInterrupt])
@pytest.mark.parametrize(
    "argv",
    [
        ["config", "provider", "add"],
        ["config", "key", "delete", "openai"],
    ],
)
def test_an_unanswered_question_ends_the_command_quietly(
    monkeypatch, capsys, argv, stop
):
    def unanswered(_prompt=""):
        raise stop

    monkeypatch.setattr(builtins, "input", unanswered)
    monkeypatch.setattr("sys.argv", ["kt", *argv])
    assert _main.main() == 1
    assert "Cancelled" in capsys.readouterr().err


def test_an_interrupted_run_is_not_an_unanswered_question(monkeypatch):
    def interrupted(_args):
        raise KeyboardInterrupt

    monkeypatch.setitem(_main.COMMANDS, "list", interrupted)
    monkeypatch.setattr("sys.argv", ["kt", "list"])
    with pytest.raises(KeyboardInterrupt):
        _main.main()
