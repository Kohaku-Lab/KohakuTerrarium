"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.start.launcher`."""

import asyncio
import os
import time

import pytest
from kohakutui import App

import kohakuterrarium.terminal.ktui.start.launcher as mod
from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.protocol import Desk
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import session_ids, waiting_copies
from kohakuterrarium.studio.persistence.projects import mark_sessions, session_marks
from kohakuterrarium.studio.persistence.recently_deleted import days
from kohakuterrarium.studio.persistence.session_index.said import finding
from kohakuterrarium.terminal.ktui import said_search
from kohakuterrarium.terminal.ktui.remote import servers
from kohakuterrarium.terminal.ktui.start import starting
from kohakuterrarium.terminal.ktui.start.saved_actions import Asking, delete_asked
from kohakuterrarium.terminal.select.select import Runnable, RunnableGroup
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.waiting import wait_until


async def test_with_nothing_to_start_it_says_so_after_the_screen_is_given_back(
    monkeypatch, capsys
):
    monkeypatch.setattr(mod, "_runnable_items", list)
    app = App(backend="test", size=(80, 20), interrupt="event")
    assert await mod.launch("http://127.0.0.1:1", app) == ("install", mod.STARTER)
    assert not app.running
    assert capsys.readouterr().out == "", "text printed under the app is lost"


def test_only_a_server_on_this_machine_must_take_the_connection_at_once():
    waits = {
        url: servers.client_of(url).timeout.connect
        for url in ("http://127.0.0.1:1", "http://localhost:1", "https://kt.example")
    }
    here = waits["http://127.0.0.1:1"]
    # Only Windows does not refuse a closed port at once.
    assert here == waits["http://localhost:1"] and (here < 1) == (os.name == "nt")
    assert waits["https://kt.example"] == 5


def _saved(folder, name, files=(), said=("hello",)):
    path = folder / f"{name}.kohakutr"
    store = SessionStore(str(path))
    store.init_meta(name, "agent", "/p", "/w", ["ann"])
    for file in files:
        store.write_artifact(file, b"x" * 2048)
        pearl = new_version(file, "image", "Cat", file, media_type="image/png")
        store.append_event("ann", "pearl_version", pearl)
    for text in said:
        store.append_event("ann", "user_input", {"content": text})
    store.close()
    return path


@pytest.fixture
def dialog(monkeypatch, tmp_path):
    """Answer the dialogs of ``delete`` by keys, and return what they showed."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    # What is deleted at once asks what of it goes.
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)
    app = App(backend="test", size=(100, 24), interrupt="event")
    app.start()

    async def run(name, *keys, team=()):
        ui = Asking(app.run_dialog_async, app.notify)
        task = asyncio.create_task(delete_asked(ui, name, team))
        await wait_until(lambda: f"Delete {name}?" in "\n".join(app.screen()))
        shown = "\n".join(app.screen())
        app.inject(*({"key": key} for key in keys), {"key": "enter"})
        await asyncio.wait_for(task, 30)
        return shown

    yield run
    app.stop()


async def test_the_files_of_a_deleted_session_go_only_when_chosen(dialog, tmp_path):
    picture = "generated_images/cat.png"
    paths = {
        name: _saved(tmp_path, name, [picture]) for name in ("one", "two", "three")
    }
    shown = await dialog("one")
    assert "pictures, videos and other files: 1 (2 KB)" in shown
    assert "pearls" in shown and "copy on" not in shown
    assert paths["one"].exists(), "enter alone goes back"
    await dialog("two", "left", "left")
    await dialog("three", "left")
    assert not paths["two"].exists() and not paths["three"].exists()
    assert (tmp_path / "two.artifacts" / picture).exists()
    assert not (tmp_path / "three.artifacts").exists()


async def test_the_desktops_of_a_deleted_session_go_only_when_chosen(
    dialog, tmp_path, monkeypatch
):
    place = FakePlace()
    monkeypatch.setitem(known._PLACES, place.id, place)
    note_used(place.id)
    for name in ("one", "two", "other"):
        path = _saved(tmp_path, name)
        (session,) = session_ids([path])
        await place.open(Desk(session, name))
    shown = await dialog("one", "left", "left")
    assert "Its creatures' desktops: 1." in shown
    await dialog("two", "left")
    assert {desk.creature for desk in await place.desks()} == {"one", "other"}


async def test_the_choice_is_there_only_where_it_does_something(dialog, tmp_path):
    plain, source = _saved(tmp_path, "plain"), _saved(tmp_path, "source", ["a.png"])
    store = SessionStore(str(source))
    store.fork(str(tmp_path / "copy.kohakutr"), at_event_id=1).close()
    store.close()
    shown = await dialog("plain", "left")
    assert "files" not in shown and not plain.exists()
    shown = await dialog("source", "left")
    assert "they stay" in shown and "with these" not in shown
    assert not source.exists() and (tmp_path / "source.artifacts" / "a.png").exists()


async def test_the_files_on_another_machine_can_go_too(dialog, tmp_path):
    (tmp_path / "mirror").mkdir()
    for name, keys in (("far", ("left",)), ("away", ("left", "left"))):
        store = SessionStore(str(_saved(tmp_path / "mirror", name)))
        store.meta["on_node"] = "w1"
        store.close()
        shown = await dialog(name, *keys)
        assert "w1 may have pictures" in shown and "with these" in shown
    asked = {copy.session_ids: copy.artifacts for copy in waiting_copies(tmp_path)}
    assert asked == {("far",): True, ("away",): False}


async def test_a_session_on_two_machines_is_deleted_whole(dialog, tmp_path):
    (tmp_path / "mirror").mkdir()
    near = _saved(tmp_path, "near", ["cat.png"])
    far = _saved(tmp_path / "mirror", "far")
    store = SessionStore(str(far))
    store.meta["on_node"] = "w1"
    store.close()
    shown = await dialog("near", "left", team=("near", "far"))
    assert "other files: 1 (2 KB)" in shown and "copy on w1" in shown
    assert not near.exists() and not far.exists()
    assert [copy.session_ids for copy in waiting_copies(tmp_path)] == [("far",)]


async def test_what_can_be_started_stands_under_a_name_that_says_so(monkeypatch):
    """Not under the names of the packages it comes from."""
    ready = [
        RunnableGroup(source, (Runnable(f"/{name}", name, "creature", source),))
        for source, name in (("local", "helper"), ("kt-biome", "swe"))
    ]

    monkeypatch.setattr(starting, "enumerate_runnables", lambda: ready)
    app = App(backend="test", size=(100, 24), interrupt="event")
    task = asyncio.create_task(mod.launch("http://127.0.0.1:1", app))
    await wait_until(lambda: "kt-biome" in "\n".join(app.screen()))
    shown = "\n".join(app.screen())
    groups = [row for row in shown.splitlines() if "│ start something new" in row]
    assert len(groups) == 1 and "kt-biome · " in shown
    app.inject({"key": "esc"})
    assert await asyncio.wait_for(task, 30) is None


KEYS = {"enter", "left", "right", "esc", "ctrl+c", "down", "backspace"}


@pytest.fixture
async def choose(monkeypatch, tmp_path):
    """Opens the launcher on the sessions of ``tmp_path``; returns what the keys chose."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(mod, "_runnable_items", list)

    async def run(*steps):
        app = App(backend="test", size=(100, 24), interrupt="event")
        task = asyncio.create_task(mod.launch("http://127.0.0.1:1", app))
        await wait_until(lambda: app.running, what="the launcher")
        try:
            for shown, *keys in steps:
                await wait_until(
                    lambda text=shown: text in "\n".join(app.screen()), what=shown
                )
                given = (("key" if key in KEYS else "text", key) for key in keys)
                app.inject(*(dict([pair]) for pair in given))
            return await asyncio.wait_for(task, 30)
        finally:
            app.stop()

    return run


async def test_enter_goes_on_with_a_session_and_right_shows_what_else(choose, tmp_path):
    path = _saved(tmp_path, "cat")
    assert await choose(("hello", "enter")) == ("resume", str(path))
    answer = await choose(
        ("hello", "right"), ("delete", "esc"), ("type to search", "ctrl+c")
    )
    assert answer is None, "ctrl+c leaves as esc does"
    assert path.exists()


async def test_a_session_is_pinned_put_away_and_brought_back(choose, tmp_path):
    _saved(tmp_path, "cat")

    def entry(place: int) -> tuple[str, ...]:
        return ("Session hello", *["down"] * place, "enter")

    answer = await choose(
        ("type to search", "right"),
        entry(2),
        ("pinned ·", "right"),
        entry(3),
        ("archived sessions", "right"),
        entry(3),
        ("recent", "esc"),
    )
    assert answer is None
    marks = session_marks()
    assert (marks.pinned, marks.hidden) == ({"cat"}, set())

    _saved(tmp_path, "dog")
    mark_sessions(["dog"], {"hidden": True})
    answer = await choose(
        ("type to search", "left", "down", "right", "right"),
        entry(2),
        ("pinned · archived ·", "esc"),
    )
    assert answer is None, "the list opens again among those put away"


async def test_a_deleted_session_is_brought_back_from_the_list(choose, tmp_path):
    path = _saved(tmp_path, "cat", ["cat.png"])
    picture = tmp_path / "cat.artifacts" / "cat.png"
    answer = await choose(
        ("type to search", "right"),
        ("Session hello", *["down"] * 4, "enter"),
        ("brought back for 30 days", "left", "enter"),
        ("1 session", "enter"),
        ("30 days left", "enter"),
        ("Bring back", "enter"),
        ("recent", "esc"),
    )
    assert answer is None and path.exists() and picture.exists()


async def test_one_that_is_open_elsewhere_says_so_and_the_list_stays(choose, tmp_path):
    store = SessionStore(str(_saved(tmp_path, "cat")), writer_lock=True)
    try:
        said = ("open in another window",), ("type to search", "esc")
        assert await choose(("hello", "enter"), *said) is None
    finally:
        store.close()


async def test_words_said_in_the_middle_find_a_session_and_the_place_is_shown(
    choose, tmp_path, monkeypatch
):
    """Sessions that no search has read yet are read, one after the other. The pin of the
    one that is found stays on it."""
    monkeypatch.setattr(finding, "_ROUND_SECONDS", 1e-6)
    trace = "Traceback\n" + "  File x\n" * 900 + "TimeoutError: the walrus is late"
    path = _saved(tmp_path, "s-long", said=["start", trace, *["go on"] * 9])
    for n in range(5):
        _saved(tmp_path, f"s-{n}", said=["start", f"a lamp {n}"])
    mark_sessions(["s-long"], {"pinned": True})
    found = ("pinned · TimeoutError: the walrus is late", "enter")
    assert await choose(("start", "late walrus"), found) == ("resume", str(path))
    # Nothing is typed any more: every session is there again, as it was.
    steps = ("start", "zebra"), ("no matches", *["backspace"] * 5)
    assert await choose(*steps, ("recent", "esc")) is None


async def test_the_list_stays_on_the_session_chosen_while_more_are_found(
    choose, tmp_path, monkeypatch
):
    monkeypatch.setattr(said_search, "PAUSE_SECONDS", 0.5)
    talks = ["one lamp"], ["two lamps"], ["start", "a lamp in the attic", "thanks"]
    for n, said in enumerate(talks):
        path = _saved(tmp_path, f"s-{n}", said=said)
        os.utime(path, (time.time() - 60 * n,) * 2)
    steps = ("two lamps", "lamp", "down"), ("in the attic", "enter")
    assert await choose(*steps) == ("resume", str(tmp_path / "s-1.kohakutr"))
