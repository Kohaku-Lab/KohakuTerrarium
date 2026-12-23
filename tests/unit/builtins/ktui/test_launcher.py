"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.launcher`."""

import asyncio

import pytest
from kohakutui import App

import kohakuterrarium.builtins.ktui.launcher as mod
from kohakuterrarium.builtins.ktui import servers
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import waiting_copies
from tests.helpers.waiting import wait_until


async def test_with_nothing_to_start_it_says_so_after_the_screen_is_given_back(
    monkeypatch, capsys
):
    async def none_running(url):
        return []

    monkeypatch.setattr(mod, "running_sessions", none_running)
    monkeypatch.setattr(mod, "recent_sessions", list)
    monkeypatch.setattr(mod, "_runnable_items", list)
    app = App(backend="test", size=(80, 20), interrupt="event")
    assert await mod.launch("http://127.0.0.1:1", app) == ("install", mod.STARTER)
    assert not app.running
    assert capsys.readouterr().out == "", "text printed under the app is lost"


def test_only_a_server_on_this_machine_must_take_the_connection_at_once():
    waits = {
        url: servers._client(url).timeout.connect
        for url in ("http://127.0.0.1:1", "http://localhost:1", "https://kt.example")
    }
    assert waits["http://127.0.0.1:1"] == waits["http://localhost:1"] < 1
    assert waits["https://kt.example"] == 5


def _saved(folder, name, files=()):
    path = folder / f"{name}.kohakutr"
    store = SessionStore(str(path))
    store.init_meta(name, "agent", "/p", "/w", ["ann"])
    for file in files:
        store.write_artifact(file, b"x" * 2048)
    store.append_event("ann", "user_input", {"content": "hello"})
    store.close()
    return path


@pytest.fixture
def dialog(monkeypatch, tmp_path):
    """Answer the dialogs of ``delete`` by keys, and return what they showed."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = App(backend="test", size=(100, 24), interrupt="event")
    app.start()

    async def run(name, *keys):
        task = asyncio.create_task(mod._delete(app, name))
        await wait_until(lambda: f"Delete {name}?" in "\n".join(app.screen()))
        shown = "\n".join(app.screen())
        app.inject(*({"key": key} for key in keys), {"key": "enter"})
        await asyncio.wait_for(task, 5)
        return shown

    yield run
    app.stop()


async def test_the_files_of_a_deleted_session_go_only_when_chosen(dialog, tmp_path):
    picture = "generated_images/cat.png"
    paths = {
        name: _saved(tmp_path, name, [picture, "apps/widgets/p.json"])
        for name in ("one", "two", "three")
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


async def test_the_choice_is_there_only_where_it_does_something(dialog, tmp_path):
    plain, source = _saved(tmp_path, "plain"), _saved(tmp_path, "source", ["a.png"])
    store = SessionStore(str(source))
    store.fork(str(tmp_path / "copy.kohakutr"), at_event_id=1).close()
    store.close()
    shown = await dialog("plain", "left")
    assert "files" not in shown and not plain.exists()
    shown = await dialog("source", "left")
    assert "they stay" in shown and "with these files" not in shown
    assert not source.exists() and (tmp_path / "source.artifacts" / "a.png").exists()


async def test_the_files_on_another_machine_can_go_too(dialog, tmp_path):
    (tmp_path / "mirror").mkdir()
    for name, keys in (("far", ("left",)), ("away", ("left", "left"))):
        store = SessionStore(str(_saved(tmp_path / "mirror", name)))
        store.meta["on_node"] = "w1"
        store.close()
        shown = await dialog(name, *keys)
        assert "w1 may have pictures" in shown and "with these files" in shown
    asked = {copy.session_ids: copy.artifacts for copy in waiting_copies(tmp_path)}
    assert asked == {("far",): True, ("away",): False}
