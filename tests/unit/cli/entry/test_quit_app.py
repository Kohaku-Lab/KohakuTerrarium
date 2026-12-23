"""``kt app --quit``."""

import argparse

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.entry import command


@pytest.mark.parametrize(
    ("found", "code", "says"),
    [
        ((1, 0), 0, "KT has ended."),
        ((0, 0), 0, "KT was not running."),
        ((0, 1), 1, "quit it there"),
    ],
)
def test_it_ends_the_server_without_a_window(monkeypatch, capsys, found, code, says):
    monkeypatch.setattr(command, "quit_waiting", lambda: found)
    monkeypatch.setattr(
        command, "launch_desktop_app", lambda **_kw: pytest.fail("a window opened")
    )
    args = build_parser().parse_args(["app", "--quit"])
    assert isinstance(args, argparse.Namespace)
    assert command.app_command(args) == code
    assert says in capsys.readouterr().out
