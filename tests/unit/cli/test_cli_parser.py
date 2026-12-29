"""Unit tests for the top-level ``kt`` argument parser."""

import argparse

import pytest

from kohakuterrarium import cli
from kohakuterrarium.cli.commands import COMMANDS, build_parser


def _choices(parser):
    return next(a for a in parser._actions if a.dest == "command").choices


def _signature(parser):
    """Every option of a command and of its own subcommands."""
    return [
        (
            tuple(action.option_strings),
            action.dest,
            action.default,
            action.required,
            action.nargs,
            (
                {name: _signature(sub) for name, sub in action.choices.items()}
                if isinstance(action, argparse._SubParsersAction)
                else action.choices
            ),
        )
        for action in parser._actions
    ]


def test_a_command_has_the_same_options_built_alone_as_with_all_the_others():
    every = _choices(build_parser())
    assert set(every) == set(COMMANDS)
    for name in COMMANDS:
        alone = _choices(build_parser(name))
        assert _signature(alone[name]) == _signature(every[name]), name


def test_every_command_has_something_that_runs_it():
    for name, command in COMMANDS.items():
        assert callable(command.handler()), name


def test_a_command_gets_the_arguments_it_takes(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "kohakuterrarium.cli.packages.packages.install_cli",
        lambda *a: calls.append(a) or 3,
    )
    monkeypatch.setattr("sys.argv", ["kt", "install", "@x", "--name", "y", "-e"])
    assert cli.main() == 3
    assert calls == [("@x", True, "y", False)]


def test_an_unknown_command_is_answered_with_the_nearest_and_where_all_are(
    monkeypatch, capsys
):
    monkeypatch.setattr("sys.argv", ["kt", "lsit"])
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 2
    said = capsys.readouterr().err
    assert "lsit" in said and "kt list" in said and "kt --help" in said
    assert "marketplace" not in said


@pytest.mark.parametrize(
    "argv, names_mcp_serve",
    [
        (["mcp", "serve"], True),
        (["mcp", "serve", "setup", "--mode", "ngrok"], True),
        (["mcp", "lsit"], False),
    ],
)
def test_a_command_written_with_a_space_is_answered_with_its_name(
    monkeypatch, capsys, argv, names_mcp_serve
):
    monkeypatch.setattr("sys.argv", ["kt", *argv])
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 2
    said = capsys.readouterr().err
    assert argv[1] in said and "logout" in said
    assert ("kt mcp-serve" in said) is names_mcp_serve


@pytest.mark.parametrize("argv", [["--version"], ["--version", "list"]])
def test_version_wins_over_a_command(monkeypatch, capsys, argv):
    monkeypatch.setattr(cli, "format_version_report", lambda verbose: f"v {verbose}")
    monkeypatch.setattr("sys.argv", ["kt", *argv])
    assert cli.main() == 0
    assert capsys.readouterr().out == "v False\n"


@pytest.mark.parametrize(
    "line",
    [
        "run agent --session s.kohakutr --no-session",
        "resume s --task go --task-background-wait=-1",
        "run agent --task-background-wait=-1",
        "run agent --task-background-wait=nan",
        "run agent --task-background-wait=soon",
        "run agent --task-timeout=nan",
        "resume s --task go --task-timeout=-1",
        "run agent --task-timeout=-inf",
        "serve stop --timeout=nan",
        "serve restart --timeout=-1",
        "client --heartbeat-interval=nan",
        "client --heartbeat-interval=0",
        "client --heartbeat-interval=inf",
        "gems chat Ruby --collect=nan",
        "gems chat Ruby --collect=inf",
        "admin invitations create --expires-in-hours=0",
        "admin invitations create --expires-in-hours=-3",
        "client --token --name desk",
        "client --token",
        "mcp-serve start --public-origin https://example.com",
    ],
)
def test_options_that_make_no_sense_are_refused(line):
    with pytest.raises(SystemExit) as stopped:
        build_parser().parse_args(line.split())
    assert stopped.value.code == 2


@pytest.mark.parametrize(
    "line, option",
    [
        ("client --token KEY --name desk", "token"),
        ("lab-client --name desk --token KEY", "token"),
        ("serve start --lab-token KEY", "lab_token"),
        ("service install --client --host-token KEY", "host_token"),
    ],
)
@pytest.mark.parametrize("key", ["-Zk3f", "--k3f", "-", "k3f"])
def test_a_key_may_begin_with_any_letter_a_host_puts_there(line, option, key):
    args = build_parser().parse_args(line.replace("KEY", key).split())
    assert getattr(args, option) == key
    assert getattr(args, "name", None) in (None, "desk")


def test_the_output_is_utf8_before_anything_is_said(monkeypatch):
    done = []
    monkeypatch.setattr(cli, "configure_utf8_stdio", lambda **_: done.append("utf8"))
    monkeypatch.setattr(cli, "lift_process_limits", lambda: done.append("files"))
    monkeypatch.setattr(cli, "format_version_report", lambda **_: done.append("said"))
    monkeypatch.setattr("sys.argv", ["kt", "--version"])
    assert cli.main() == 0 and done == ["utf8", "files", "said"]
