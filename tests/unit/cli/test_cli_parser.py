"""Unit tests for the top-level ``kt`` argument parser."""

import argparse

import pytest

from kohakuterrarium import cli
from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.identity import mcp as mcp_cli


class TestRunParser:
    def test_session_defaults_remain_automatic(self):
        args = build_parser().parse_args(["run", "agent"])
        assert args.session == "__auto__"
        assert args.no_session is False

    def test_session_and_no_session_are_mutually_exclusive(self):
        with pytest.raises(SystemExit) as exc_info:
            build_parser().parse_args(
                ["run", "agent", "--session", "run.kohakutr", "--no-session"]
            )
        assert exc_info.value.code == 2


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
        "kohakuterrarium.cli.packages.install_cli", lambda *a: calls.append(a) or 3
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


def test_mcp_logout_parser_and_dispatch(monkeypatch):
    args = build_parser().parse_args(
        ["mcp", "logout", "remote", "--agent", "path/to/agent"]
    )
    assert (args.mcp_command, args.name, args.agent) == (
        "logout",
        "remote",
        "path/to/agent",
    )
    assert build_parser().parse_args(["mcp", "logout", "remote"]).agent is None
    calls = []
    monkeypatch.setattr(
        mcp_cli,
        "logout_cli",
        lambda name, agent: calls.append((name, agent)) or 0,
    )
    assert COMMANDS["mcp"](args) == 0
    assert calls == [("remote", "path/to/agent")]


def test_terminal_front_doors_take_the_rest_of_the_command_line(monkeypatch):
    """``kt ui|cli|tui ...`` is ``kt-ui|kt-cli|kt-tui ...``: the door parses the rest, its
    ``--help`` included."""
    from kohakuterrarium.cli.entry import (
        cli as cli_entry,
        tui as tui_entry,
        ui as ui_entry,
    )

    calls = []
    monkeypatch.setattr(
        ui_entry, "main", lambda argv: calls.append(("kt-ui", argv)) or 0
    )
    monkeypatch.setattr(
        cli_entry, "main", lambda argv: calls.append(("kt-cli", argv)) or 0
    )
    monkeypatch.setattr(
        tui_entry, "main", lambda argv: calls.append(("kt-tui", argv)) or 0
    )
    for argv in (["ui", "--help"], ["cli", "general", "--llm", "x"], ["tui", "resume"]):
        monkeypatch.setattr("sys.argv", ["kt", *argv])
        assert cli.main() == 0
    assert calls == [
        ("kt-ui", ["--help"]),
        ("kt-cli", ["general", "--llm", "x"]),
        ("kt-tui", ["resume"]),
    ]
    # the full parser lists them too, taking everything after the name
    args = build_parser().parse_args(["cli", "general", "--llm", "x"])
    assert args.argv == ["general", "--llm", "x"]


class TestMainStartup:
    def test_configures_utf8_before_building_parser(self, monkeypatch, capsys):
        events = []

        class _Parser:
            def parse_args(self, argv):
                return argparse.Namespace(version=True, verbose=False)

        monkeypatch.setattr(
            cli,
            "configure_utf8_stdio",
            lambda **kwargs: events.append(("utf8", kwargs)),
            raising=False,
        )
        monkeypatch.setattr(
            cli,
            "raise_fd_limit",
            lambda **kwargs: events.append(("fd_limit", kwargs)),
            raising=False,
        )
        monkeypatch.setattr(
            cli,
            "build_parser",
            lambda only=None: events.append(("parser", {})) or _Parser(),
        )
        monkeypatch.setattr(cli, "format_version_report", lambda **_kwargs: "version")

        monkeypatch.setattr("sys.argv", ["kt", "--version"])
        assert cli.main() == 0
        assert capsys.readouterr().out == "version\n"
        assert events == [
            ("utf8", {"log": False}),
            ("fd_limit", {}),
            ("parser", {}),
        ]

    def test_records_parser_and_dispatch_milestones(self, monkeypatch):
        milestones = []

        class _Parser:
            def parse_args(self, argv):
                return argparse.Namespace(version=True, verbose=False)

        monkeypatch.setattr(cli, "configure_utf8_stdio", lambda **_kwargs: None)
        monkeypatch.setattr(cli, "build_parser", lambda only=None: _Parser())
        monkeypatch.setattr(cli, "format_version_report", lambda **_kwargs: "version")
        monkeypatch.setattr(
            cli,
            "mark_startup",
            lambda event, **fields: milestones.append((event, fields)),
            raising=False,
        )

        monkeypatch.setattr("sys.argv", ["kt", "--version"])
        assert cli.main() == 0
        assert milestones == [
            ("parser_ready", {"surface": "cli"}),
            ("dispatch_selected", {"surface": "cli", "command": "version"}),
        ]
