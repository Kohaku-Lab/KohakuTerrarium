"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.keys.table`: one table for all keys."""

import re
from pathlib import Path

import pytest

import kohakuterrarium.builtins.ktui as ktui
from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.builtins.ktui.keys.table import (
    FULL_SCREEN,
    KEYS,
    bindings,
    grouped,
    markdown,
)
from kohakuterrarium.builtins.ktui.shell import KtuiShell

SOURCE = Path(ktui.__file__).parent


class _App:
    """Records what is bound."""

    running = False

    def __init__(self):
        self.bound: dict[str, str] = {}
        self.bottom = self

    def bind(self, chord, action):
        assert chord not in self.bound, chord
        self.bound[chord] = action

    def add(self, spec, index=None):
        return self

    def update(self, **props):
        pass


def test_what_is_bound_is_the_table():
    app = _App()
    KtuiShell(None, "a", KtuiConfig(), app=app).keys.build()
    assert app.bound == {c: a for key in KEYS for c, a in key.binds} == bindings()


def test_nothing_else_binds_a_key():
    """``esc`` alone is bound while a page is open, by the module that binds the table."""
    files = [p for p in SOURCE.rglob("*.py") if "app.bind(" in p.read_text("utf-8")]
    assert [p.relative_to(SOURCE).as_posix() for p in files] == ["keys/driver.py"]
    calls = re.findall(r"app\.bind\(([^)]*)\)", files[0].read_text("utf-8"))
    assert calls == ["chord, action", '"esc", "escape"']


@pytest.mark.parametrize("action", sorted(set(bindings().values())))
def test_every_action_is_one_the_shell_knows(action):
    known = (SOURCE / "shell.py").read_text("utf-8")
    assert f'"{action}"' in known or action.startswith("page_")


def test_inline_leaves_the_full_screen_keys_out():
    assert FULL_SCREEN in dict(grouped(True))
    assert FULL_SCREEN not in dict(grouped(False))
    assert sum(len(keys) for _, keys in grouped()) == len(KEYS)


def test_the_readme_has_the_table():
    assert markdown() in (SOURCE / "README.md").read_text("utf-8")
