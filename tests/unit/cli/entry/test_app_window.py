"""``kt app`` of a KT without pywebview: no window can come, and it says what to do."""

import json
import sys

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.entry import command, extras


def _uv(prefix, own):
    tool = f"[tool]\nrequirements = [{own}]\n"
    (prefix / "uv-receipt.toml").write_text(tool, encoding="utf-8")


def _pipx(prefix):
    main = {"main_package": {"package": "kohakuterrarium", "suffix": "-beta"}}
    (prefix / "pipx_metadata.json").write_text(json.dumps(main), encoding="utf-8")


def _one_line(prefix):
    python = extras.terminal_dir() / "python" / "python"
    extras.sys.executable = str(python)
    extras.is_launcher_install = lambda: True


def _desktop_app(prefix):
    extras.is_launcher_install = lambda: True


@pytest.mark.parametrize(
    ("installed", "says"),
    [
        (lambda prefix: None, f"{sys.executable} -m pip install "),
        (
            lambda prefix: _uv(
                prefix, '{ name = "kohakuterrarium", extras = ["ktui"] }'
            ),
            'uv tool install "kohakuterrarium[desktop,ktui]"',
        ),
        (
            # installing it anew from PyPI would replace the checkout
            lambda prefix: _uv(
                prefix, '{ name = "kohakuterrarium", editable = "/src/kt" }'
            ),
            f"{sys.executable} -m pip install ",
        ),
        (_pipx, 'pipx inject kohakuterrarium-beta "pywebview'),
        (_one_line, "python -m pip install "),
        (_desktop_app, "open KohakuTerrarium itself"),
    ],
    ids=["pip", "uv tool", "uv tool from source", "pipx", "one line", "desktop app"],
)
def test_without_pywebview_it_says_how_to_get_the_window(
    monkeypatch, capsys, tmp_path, installed, says
):
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setitem(sys.modules, "pip", sys)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(sys, "executable", sys.executable)
    monkeypatch.setattr(extras, "is_launcher_install", lambda: False)
    monkeypatch.setattr(command, "native_window_available", lambda: True)
    monkeypatch.setattr(
        command, "launch_desktop_app", lambda **_kw: pytest.fail("a process started")
    )
    installed(tmp_path)

    assert command.app_command(build_parser().parse_args(["app"])) == 1

    said = capsys.readouterr().err
    assert says in said
    assert "kt web" in said
