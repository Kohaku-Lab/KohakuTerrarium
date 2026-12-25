"""One table for all keys: when each is taken, and that every action is known."""

import re
from pathlib import Path

import pytest

import kohakuterrarium.terminal.ktui as ktui
from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.keys.table import (
    FULL_SCREEN,
    KEYS,
    NAMES,
    PICKING,
    grouped,
    markdown,
)
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

from tests.unit.terminal.ktui.keys.screen import Screen

SOURCE = Path(ktui.__file__).parent
PAGES = ("graph", "work", "debug", "settings")
EVERYWHERE = {c: a for k in KEYS if not k.page and not k.when for c, a in k.binds}


def _of(page: str) -> dict[str, str]:
    return {c: a for key in KEYS if key.page == page for c, a in key.binds}


@pytest.fixture(scope="module")
def screen():
    with Screen() as there:
        yield there


class _App:
    """Records what is said."""

    running = False

    def __init__(self):
        self.said: list[str] = []

    def notify(self, text, level):
        self.said.append(text)


def test_answering_says_that_nothing_waits_only_while_nothing_is_open():
    app = _App()
    shell = KtuiShell(None, "a", KtuiConfig(), app=app)
    shell._dialogs.append(None)
    shell.act("answer")
    assert app.said == []
    shell._dialogs.clear()
    shell.act("answer")
    assert app.said == ["nothing is waiting for you"]


@pytest.mark.parametrize("state", [{}, {"page": "work"}, {"dialog": True}])
def test_a_key_of_everywhere_acts_wherever_the_keys_are(screen, state):
    screen.stands(KeyState(**state))
    assert screen.after(*EVERYWHERE) == list(EVERYWHERE.values())


@pytest.mark.parametrize("page", PAGES)
def test_the_keys_of_a_page_act_while_it_has_the_keys(screen, page):
    """Anywhere else they would be taken from what is typed."""
    own = _of(page)
    assert own and not own.keys() & EVERYWHERE.keys()
    screen.stands(KeyState(page=page))
    assert screen.after(*own) == list(own.values())
    for elsewhere in (
        {"dialog": True},
        {"form": True},
        {"writing": True},
        {"block": "tree"},
    ):
        screen.stands(KeyState(page=page, **elsewhere))
        assert not set(screen.after(*own)) & set(own.values()), elsewhere


def test_an_open_palette_has_the_keys_of_its_list_and_the_input_the_letters(screen):
    screen.stands(KeyState(page="work", picking=True, covered=True))
    assert screen.after(*PICKING, "s", "b") == list(PICKING.values())
    screen.stands(KeyState())
    assert not set(screen.after(*PICKING)) & set(PICKING.values())


@pytest.mark.parametrize(
    "state, done",
    [
        ({"page": "graph"}, ["escape"]),
        ({"page": "graph", "writing": True}, ["escape"]),
        ({"form": True}, ["escape"]),
        ({"picking": True}, ["escape"]),
        ({}, ["escape"]),
        # it is closed by it
        ({"dialog": True, "page": "graph"}, []),
    ],
)
def test_esc_is_told_once_but_for_a_dialog(screen, state, done):
    screen.stands(KeyState(**state))
    assert screen.after("esc") == done
    screen.stands(KeyState())


@pytest.mark.parametrize("draft, queued, sends", [(0, 1, 1), (1, 1, 0), (0, 0, 0)])
def test_what_is_queued_is_sent_from_an_empty_input(screen, draft, queued, sends):
    screen.stands(KeyState(working="coder", draft=bool(draft), queued=queued))
    assert screen.after("ctrl+s") == ["send_queued"] * sends


def test_every_condition_asks_for_something_that_is_said_somewhere():
    """An unknown word in a condition would never hold."""
    said = set(KeyState().holds())
    plain = {"page": "work", "waiting": 2, "queued": 1, "chats": 2, "active": 1}
    source = (SOURCE / "keys/state.py").read_text("utf-8")
    said |= set(re.findall(r'^            "(\w+)":', source, re.M))
    for page in PAGES:
        said |= KeyState(**plain | {"page": page}).holds()
    known = "".join(
        (SOURCE / f"pages/{page}/{page}.py").read_text("utf-8") for page in PAGES
    )
    for name in NAMES - said:
        kind, _, what = name.partition("_")
        assert kind in ("can", "in"), name
        assert kind == "in" or re.search(rf"\b{what}\b", known), name


def test_every_action_is_one_the_shell_or_its_page_knows():
    shell = (SOURCE / "shell/shell.py").read_text("utf-8")
    everywhere = {a for a in EVERYWHERE.values() if not a.startswith("page_")}
    assert {a for a in everywhere if f'"{a}"' not in shell} == set()
    for page in ("work", "settings"):
        known = (SOURCE / f"pages/{page}/{page}.py").read_text("utf-8")
        own = {a.removeprefix(f"{page}_") for a in _of(page).values()}
        assert {a for a in own if f'"{a}"' not in known} == set()


def test_inline_leaves_the_full_screen_keys_out():
    assert FULL_SCREEN in dict(grouped(True))
    assert FULL_SCREEN not in dict(grouped(False))
    assert sum(len(keys) for _, keys in grouped()) == len(KEYS)


def test_the_readme_has_the_table():
    assert markdown() in (SOURCE / "README.md").read_text("utf-8")
