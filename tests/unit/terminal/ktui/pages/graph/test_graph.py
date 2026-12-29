"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.graph.graph`, drawn on a screen."""

import asyncio
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.terminal.ktui.keys.stack import Place
from kohakuterrarium.terminal.ktui.pages.graph.graph import GRAPH, NAME, GraphPage
from kohakuterrarium.terminal.ktui.pages.graph.team import Spot
from kohakuterrarium.terminal.ktui.remote.absence import Absence
from tests.unit.terminal.ktui.pages.graph.shell import entry, shell

COUNT = 12


@contextmanager
def _open(here):
    """The page of ``here`` at 80 columns."""
    app = App(backend="test", size=(80, 24), interrupt="event", mode="fullscreen")
    here.app, here.size = app, (80, 24)
    here.dialogs, here.refresh = 0, lambda: None
    here.palette = here.forms = SimpleNamespace(is_open=False)
    with app:
        made = GraphPage(here)
        made.show(Place(page=GRAPH))
        yield made


@pytest.fixture
async def page():
    """Twelve creatures, the first of them with the conversation."""
    entries = (entry(f"c{i}") for i in range(COUNT))
    with _open(shell(*entries, send_edges={"c11": {"tasks"}})) as made:
        yield made


async def _shows(page, *words):
    screen = ""
    for _ in range(1500):
        await asyncio.sleep(0.02)
        screen = "\n".join(page.shell.app.screen())
        if all(w in screen for w in words):
            return screen
    raise AssertionError(f"{words} not in\n{screen}")


async def _shows_no_more(page, words):
    for _ in range(1500):
        await asyncio.sleep(0.02)
        if words not in "\n".join(page.shell.app.screen()):
            return
    raise AssertionError(f"{words} still on the screen")


@pytest.mark.parametrize(
    "held, running, offered",
    [
        ("", True, {"stop"}),
        ("", False, set()),
        ("pause", True, {"stop"}),
        ("stop", True, {"start"}),
    ],
)
async def test_one_whose_machine_is_away_can_be_stopped_and_removed(
    held, running, offered
):
    left = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    away = Absence("desk", left.timestamp(), held)
    far = entry("far", running=running, absence=away)
    with _open(shell(entry("lead"), far)) as page:
        page.key("right")
        await _shows(page, "– far", "away 00:00", "far · away since 00:00 · on desk")
        assert page.can() & {"start", "stop", "model"} == offered
        assert "remove" in page.can()


async def test_more_creatures_than_fit_scroll_under_the_channel_names(page):
    screen = await _shows(page, "◯ c0", "# tasks", "c0 · idle")
    assert "c11" not in screen and " →" in screen.split("\n")[0]
    for _ in range(COUNT + 3):
        page.key("right")
    page.key("down")
    page.key("down")
    screen = await _shows(page, "◯ c11", "# tasks", "c11 sends to #tasks and does not")
    assert "◯ c0" not in screen and page.at == Spot("channel:tasks", "c11")
    # changed elsewhere: it stays on the same two, or on what took the place of what is gone
    page.shell.entries["new"] = entry("new")
    page.shell.engine.graph.creature_ids.add("new")
    page.refresh()
    assert page.at == Spot("channel:tasks", "c11")
    del page.shell.entries["c11"]
    page.refresh()
    assert page.at == Spot("channel:tasks", "new")
    await _shows(page, "◯ new", "new is not on #tasks.")


async def test_the_letters_do_nothing_where_they_have_no_use(page):
    started = []
    page.edits.start = lambda change: (started.append(change.__name__), change.close())
    for key in ("send", "listen", "undo"):
        page.key(key)
    assert started == [] and "remove" in page.can()
    page.key("change")
    assert started.pop() == "limit_creature"
    page.key("down")
    assert page.can() >= {"send", "listen"}
    assert not page.can() & {"remove", "model", "edit", "limits"}
    page.key("send")
    page.show(Place(page=GRAPH, area=NAME))
    await _shows(page, "A new channel: type its name")
    page.key("send")
    assert started == ["toggle"]
    page.show(Place(page=GRAPH))
    await _shows_no_more(page, "A new channel: type its name")


async def test_an_agent_outside_kt_is_invited_and_not_started_or_given_a_model(page):
    asked = []
    page.shell.spawn = asked.append
    page.shell.guests = SimpleNamespace(open=lambda: "the invitation")
    page.key("invite")
    assert asked == ["the invitation"]
    assert page.can() >= {"model", "stop"}
    page.shell.entries["c0"] = entry("c0", guest={"waiting": True, "last_seen": 0})
    assert not page.can() & {"model", "stop", "start"}
    assert page.can() >= {"remove", "invite"}
