"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.launcher`."""

from kohakutui import App

import kohakuterrarium.builtins.ktui.launcher as mod
from kohakuterrarium.builtins.ktui import servers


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
