"""``kt`` alone, and what ``kt-ui`` starts on a new install."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium import cli
from kohakuterrarium.cli.entry import first, follow, start, ui
from kohakuterrarium.cli.setup import prompts
from kohakuterrarium.packages.locations import project_dir
from kohakuterrarium.studio.setup import start as first_start
from kohakuterrarium.studio.setup import state
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.terrarium.engine.cli import ktui_support


@pytest.fixture
def opened(monkeypatch):
    """What ``kt`` alone opens, in a terminal."""
    calls: list[str] = []
    monkeypatch.setattr("sys.argv", ["kt"])
    monkeypatch.setattr(start, "in_terminal", lambda: True)
    monkeypatch.setattr(start, "ktui_unavailable", lambda: "")
    monkeypatch.setattr(start, "open_ui", lambda argv: calls.append("ktui") or 0)
    monkeypatch.setattr(start, "guided_setup", lambda: calls.append("setup") or 0)
    monkeypatch.setattr(
        start, "resolve_then_run", lambda ref, io_mode: calls.append(io_mode) or 0
    )
    return calls


def test_kt_alone_opens_the_terminal_ui(opened, monkeypatch, capsys):
    assert cli.main() == 0 and opened == ["ktui"]
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("piped", ["stdin", "stdout"])
def test_a_script_or_a_pipe_gets_the_help(opened, monkeypatch, capsys, piped):
    monkeypatch.setattr(start, "in_terminal", prompts.in_terminal)
    monkeypatch.setenv("NO_COLOR", "1")
    for name in ("stdin", "stdout"):
        tty = name != piped
        monkeypatch.setattr(f"sys.{name}.isatty", lambda tty=tty: tty, raising=False)
    assert cli.main() == 0 and opened == []
    assert "usage: kt" in capsys.readouterr().out


def test_without_kohakutui_the_questions_and_the_plain_chat_open(
    opened, monkeypatch, capsys
):
    monkeypatch.setattr(start, "ktui_unavailable", lambda: "not installed")
    cli.main()
    state.update(dismissed=True)
    capsys.readouterr()
    cli.main()
    assert opened == ["setup", "cli"]
    # What adds ktui is said, for an update from KT 2 does not bring it.
    assert "not installed" in capsys.readouterr().err


@pytest.fixture
def home(monkeypatch, tmp_path):
    """The user's home folder as the current one: no place to work in."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(first_start, "ready_made_available", lambda: True)
    monkeypatch.setattr(first_start, "ensure_bundled", lambda _name: True)
    return tmp_path


def test_a_new_install_starts_in_the_practice_folder_until_it_answered(home):
    flow = SetupFlow()
    assert first.first_session(flow) == first_start.READY_CREATURE
    assert Path(os.getcwd()) == first_start.practice_folder().resolve()
    assert state.load().begun and flow.needed()
    flow.first_answer()
    assert first.first_session(flow) == ""


def test_a_package_that_must_be_fetched_is_left_to_the_launcher(home, monkeypatch):
    monkeypatch.setattr(first_start, "ready_made_available", lambda: False)
    assert first.first_session(SetupFlow()) == ""
    assert Path(os.getcwd()) == home and not state.load().begun


def test_what_ktui_asks_for_runs_next(monkeypatch, tmp_path):
    ran: list[tuple] = []
    folders: list[Path] = []
    here = Path.cwd()

    def run(creature, *_args, **options):
        ran.append((creature, options["io_mode"], ktui_support.take_next_draft()))
        folders.append(Path.cwd())
        ktui_support.request_session("saved")
        return 0

    def resume(session, *_args, **options):
        ran.append((session, options["io_mode"], options["llm"]))
        return 3

    monkeypatch.setattr(follow, "run_agent_cli", run)
    monkeypatch.setattr(follow, "resume_cli", resume)

    def begin():
        ktui_support.request_creature("@pkg/creatures/a", "what I typed", str(tmp_path))
        return 0

    assert follow.run_and_follow(begin, llm="p/m") == 3
    assert ran == [
        ("@pkg/creatures/a", "ktui", "what I typed"),
        ("saved", "ktui", "p/m"),
    ]
    assert folders == [tmp_path] and Path.cwd() == here


@pytest.fixture
def ran(monkeypatch):
    """What ``kt-ui`` runs, in a terminal."""
    tty = SimpleNamespace(isatty=lambda: True)
    streams = SimpleNamespace(stdin=tty, stdout=tty, stderr=sys.stderr)
    monkeypatch.setattr(ui, "sys", streams)
    monkeypatch.setattr(ui, "ktui_unavailable", lambda: "")
    refs: list[str] = []
    monkeypatch.setattr(ui, "_run", lambda ns, ref: refs.append(ref) or 0)
    return refs


def test_kt_ui_starts_the_first_creature_or_the_launcher(ran, monkeypatch):
    async def launch(_url):
        ran.append("launcher")

    monkeypatch.setattr(ui, "launch", launch)
    monkeypatch.setattr(ui, "first_session", lambda _flow: "@a/creatures/b")
    ui.main([])
    monkeypatch.setattr(ui, "first_session", lambda _flow: "")
    ui.main([])
    assert ran == ["@a/creatures/b", "launcher"]


@pytest.fixture
def nothing_installed(home, monkeypatch):
    """No package here, and none may be fetched."""

    async def launch(_url):
        return ("install", f"@{first_start.STARTER_PACKAGE}")

    def refuse(*_args, **_options):
        raise AssertionError("nothing may be installed")

    monkeypatch.setattr(first_start, "ready_made_available", lambda: False)
    monkeypatch.setattr(first_start, "ensure", refuse)
    monkeypatch.setattr(ui, "install_cli", refuse)
    monkeypatch.setattr(ui, "launch", launch)


def test_kt_ui_goes_on_without_the_package(ran, nothing_installed, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _question: "n")
    assert ui.main([]) == 0
    assert ran == [first_start.OWN_CREATURE]
    assert (project_dir() / "creatures" / first_start.OWN_NAME).is_dir()
    assert Path(os.getcwd()) == first_start.practice_folder().resolve()
    assert "`kt install @kt-biome` adds it later" in capsys.readouterr().out

    # The next time it starts at once, without the question.
    monkeypatch.setattr("builtins.input", lambda _question: pytest.fail("asked again"))
    assert ui.main([]) == 0 and ran == [first_start.OWN_CREATURE] * 2


@pytest.mark.parametrize("key", [EOFError, KeyboardInterrupt])
def test_ctrl_c_at_the_question_leaves(ran, nothing_installed, monkeypatch, key):
    def leave(_question):
        raise key

    monkeypatch.setattr("builtins.input", leave)
    assert ui.main([]) == 0
    assert ran == [] and not state.load().creature
