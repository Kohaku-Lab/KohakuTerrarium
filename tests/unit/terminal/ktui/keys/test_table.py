"""One table for all keys: what is bound where, and that every action is known."""

import re
from pathlib import Path

import kohakuterrarium.terminal.ktui as ktui
from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.keys.table import (
    FULL_SCREEN,
    KEYS,
    bindings,
    grouped,
    markdown,
    page_bindings,
)
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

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

    def unbind(self, chord):
        del self.bound[chord]

    def add(self, spec, index=None):
        return self

    def update(self, **props):
        pass


def test_what_is_bound_is_the_table():
    app = _App()
    KtuiShell(None, "a", KtuiConfig(), app=app).keys.build()
    everywhere = {c: a for key in KEYS if not key.page for c, a in key.binds}
    assert app.bound == everywhere == bindings()


def test_answering_says_that_nothing_waits_only_while_nothing_is_open():
    app = _App()
    app.said = []
    app.notify = lambda text, level: app.said.append(text)
    shell = KtuiShell(None, "a", KtuiConfig(), app=app)
    shell._dialogs.append(None)
    shell.act("answer")
    assert app.said == []
    shell._dialogs.clear()
    shell.act("answer")
    assert app.said == ["nothing is waiting for you"]


def test_a_letter_is_bound_only_while_its_page_has_the_keys():
    """Bound anywhere else it would be taken from what is typed."""
    app = _App()
    keys = KtuiShell(None, "a", KtuiConfig(), app=app).keys
    letters = set(page_bindings("work"))
    assert {"s", "b", "o", "n"} <= letters and not letters & bindings().keys()

    def bound(**state):
        keys._bind_passing(KeyState(**state))
        return letters & app.bound.keys()

    assert bound(page="work") == letters
    for typing in (
        {"dialog": True},
        {"form": True},
        {"block": "text"},
        {"picking": True, "covered": True},
    ):
        # the palette has the arrows too, for its own list
        assert bound(page="work", **typing) <= {"up", "down"}, typing
    assert not bound(page="chat")
    # the same key does another thing on another page
    for page in ("work", "graph", "debug", "settings", "graph", "work"):
        keys._bind_passing(KeyState(page=page))
        assert page_bindings(page).items() <= app.bound.items(), page
    keys._bind_passing(KeyState(page="graph", writing=True))
    assert not page_bindings("graph").keys() & app.bound.keys(), "a name is typed"
    assert app.bound["esc"] == "escape"
    keys._bind_passing(KeyState(page="settings", form=True))
    own = page_bindings("settings").keys()
    assert "space" in own and not own & app.bound.keys(), "its fields are typed in"


def test_nothing_else_binds_a_key():
    """What is bound only while something is open is bound by the same module."""
    files = [p for p in SOURCE.rglob("*.py") if "app.bind(" in p.read_text("utf-8")]
    assert [p.relative_to(SOURCE).as_posix() for p in files] == ["keys/driver.py"]
    calls = re.findall(r"app\.bind\(([^)]*)\)", files[0].read_text("utf-8"))
    assert calls == ["chord, action", "chord, wanted[chord]"]


def test_every_action_is_one_the_shell_or_its_page_knows():
    shell = (SOURCE / "shell/shell.py").read_text("utf-8")
    everywhere = {a for a in bindings().values() if not a.startswith("page_")}
    assert {a for a in everywhere if f'"{a}"' not in shell} == set()
    for page in ("work", "settings"):
        known = (SOURCE / f"pages/{page}/{page}.py").read_text("utf-8")
        own = {a.removeprefix(f"{page}_") for a in page_bindings(page).values()}
        assert {a for a in own if f'"{a}"' not in known} == set()


def test_inline_leaves_the_full_screen_keys_out():
    assert FULL_SCREEN in dict(grouped(True))
    assert FULL_SCREEN not in dict(grouped(False))
    assert sum(len(keys) for _, keys in grouped()) == len(KEYS)


def test_the_readme_has_the_table():
    assert markdown() in (SOURCE / "README.md").read_text("utf-8")
