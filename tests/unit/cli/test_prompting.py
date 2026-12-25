"""Questions of ``kt`` commands met by Ctrl-C or a closed standard input."""

import builtins

import pytest

from kohakuterrarium import cli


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
    assert cli.main() == 1
    assert "Cancelled" in capsys.readouterr().err


def test_an_interrupted_run_is_not_an_unanswered_question(monkeypatch):
    def interrupted(_args):
        raise KeyboardInterrupt

    monkeypatch.setattr("kohakuterrarium.cli.packages.packages.list_cli", interrupted)
    monkeypatch.setattr("sys.argv", ["kt", "list"])
    with pytest.raises(KeyboardInterrupt):
        cli.main()
