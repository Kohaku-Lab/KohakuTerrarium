"""The commands that open a conversation: ``kt ui``, ``kt cli``, ``kt tui`` and the same
in one word. What they start, in which surface, and with which options."""

import os
import sys

import pytest

from kohakuterrarium import cli as kt
from kohakuterrarium.cli.entry import cli, tui, ui
from kohakuterrarium.cli.resume import resume
from kohakuterrarium.cli.run import run
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.terminal.launch.ktui_support import RENDERER_ENV
from kohakuterrarium.terminal.select import cli as inline_list

pytest.importorskip("kohakutui")

DOORS = {"kt-ui": ui.main, "kt-cli": cli.main, "kt-tui": tui.main}


@pytest.fixture
def opened(monkeypatch):
    """What was started or resumed, with its options."""
    seen = []
    monkeypatch.setattr(
        run, "run_agent_cli", lambda what, *_a, **k: seen.append(("run", what, k)) or 0
    )
    monkeypatch.setattr(
        resume,
        "resume_cli",
        lambda what, pwd, *_a, **k: seen.append(("resume", what, k | {"pwd": pwd}))
        or 0,
    )
    # A door writes it; the fixture takes that back.
    monkeypatch.setenv(RENDERER_ENV, "")
    return seen


@pytest.fixture
def without_kohakutui(monkeypatch):
    monkeypatch.setitem(sys.modules, "kohakutui", None)


def _at_terminal(monkeypatch, there=True):
    for name in ("stdin", "stdout"):
        monkeypatch.setattr(f"sys.{name}.isatty", lambda: there, raising=False)


@pytest.mark.parametrize(
    ("door", "remembered", "renderer"),
    [
        ("kt-ui", "hybrid", ""),
        ("kt-cli", "inline", "inline"),
        ("kt-cli", "hybrid", "hybrid"),
        # kt-cli stays in the scrollback.
        ("kt-cli", "fullscreen", "hybrid"),
        ("kt-tui", "inline", "fullscreen"),
        ("kt-tui --inline", "hybrid", "inline"),
    ],
)
def test_each_door_opens_ktui_in_its_own_renderer(
    opened, monkeypatch, door, remembered, renderer
):
    monkeypatch.setattr(ui, "remembered_renderer", lambda: remembered)
    name, *flags = door.split()
    assert DOORS[name](["general", *flags]) == 0
    assert DOORS[name](["resume", "mine", "--last", *flags]) == 0
    (_, what, options), (_, which, resumed) = opened
    assert (what, options["io_mode"]) == ("general", "ktui")
    assert (which, resumed["io_mode"], resumed["last"]) == ("mine", "ktui", True)
    assert os.environ[RENDERER_ENV] == renderer


@pytest.mark.parametrize(("door", "mode"), [("kt-cli", "cli"), ("kt-tui", "tui")])
def test_without_kohakutui_the_surface_before_it_opens(
    opened, without_kohakutui, monkeypatch, door, mode
):
    """Typed as ``kt-cli …`` and as ``kt cli …``."""
    more = "--no-session --llm m --add a --add b --channel c"
    for argv in ([door, "x"], ["kt", mode, "x"]):
        monkeypatch.setattr("sys.argv", [*argv, *more.split()])
        assert (DOORS[door]() if argv[0] == door else kt.main()) == 0
        verb, what, options = opened.pop()
        assert (verb, what, options["io_mode"]) == ("run", "x", mode)
        assert (options["llm"], options["session"]) == ("m", None)
        assert options["extra_creatures"] == ["a", "b"]
        assert options["extra_channels"] == ["c"]
    for words, file in (("x", "__auto__"), ("x --session s.kohakutr", "s.kohakutr")):
        DOORS[door](words.split())
        assert opened.pop()[2]["session"] == file

    DOORS[door]("resume mine --llm m --pwd /w".split())
    verb, what, options = opened.pop()
    assert (verb, what, options["io_mode"]) == ("resume", "mine", mode)
    assert (options["llm"], options["pwd"], options["last"]) == ("m", "/w", False)
    DOORS[door](["resume"])
    assert opened.pop()[1] is None


@pytest.mark.parametrize("missing", [False, True])
def test_the_usage_names_the_command_as_it_is_typed_after_kt(
    monkeypatch, capsys, missing
):
    if missing:
        monkeypatch.setitem(sys.modules, "kohakutui", None)
    for door in ("ui", "cli", "tui"):
        monkeypatch.setattr("sys.argv", ["kt", door, "x", "--no-such-option"])
        with pytest.raises(SystemExit) as left:
            kt.main()
        assert left.value.code == 2
        said = capsys.readouterr().err
        assert f"kt {door} " in said and f"kt-{door}" not in said


def test_kt_ui_says_what_is_missing(opened, without_kohakutui, capsys):
    assert ui.main(["general"]) == 1 and opened == []
    said = capsys.readouterr().err
    assert "not installed" in said and "kohakutui" in said.splitlines()[-1]


def test_without_a_name_one_chooses_from_the_list(
    opened, without_kohakutui, monkeypatch, capsys
):
    creature = packages_dir() / "pack" / "creatures" / "a"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text("name: a\n", encoding="utf-8")
    manifest = creature.parents[1] / "kohaku.yaml"
    manifest.write_text("name: pack\ncreatures: [{name: a}]\n", encoding="utf-8")
    chosen = []
    monkeypatch.setattr(
        inline_list,
        "run_cli_picker",
        lambda groups: chosen and groups[0].creatures[0].ref,
    )

    # Nobody could choose there.
    _at_terminal(monkeypatch, False)
    assert cli.main([]) == 2 and "kt run @" in capsys.readouterr().out
    _at_terminal(monkeypatch)
    assert cli.main([]) == 0 and opened == []
    chosen.append(True)
    assert cli.main([]) == 0
    assert opened.pop()[1] == "@pack/creatures/a"
