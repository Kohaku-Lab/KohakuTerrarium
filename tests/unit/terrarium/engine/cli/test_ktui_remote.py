"""What is said on leaving a session that runs in a server."""

import pytest

pytest.importorskip("kohakutui")

from kohakuterrarium.builtins.ktui.servers import DEFAULT_URL  # noqa: E402
from kohakuterrarium.terrarium.engine.cli import ktui_remote  # noqa: E402
from kohakuterrarium.terrarium.engine.cli.ktui_remote import attach_note  # noqa: E402


def test_the_command_attaches_to_the_same_server(monkeypatch):
    monkeypatch.setenv("KT_SERVER_URL", DEFAULT_URL)
    assert attach_note(DEFAULT_URL, "s1").endswith("  kt attach s1")
    other = "http://127.0.0.1:9123"
    assert attach_note(other, "s1").endswith(f"  kt attach s1 --url {other}")


async def test_a_creature_that_moved_leads_to_its_session(monkeypatch, capsys):
    shown = []

    async def once(url, here, renderer, jumped, first):
        shown.append((here.session_id, here.creature, here.draft, jumped, first))
        if here.session_id == "s1":
            return 0, "left s1", ktui_remote.Next("s2", "scout_1", "look here")
        return 0, attach_note(url, "s3"), None  # A merge ended it meanwhile.

    monkeypatch.setattr(ktui_remote, "_attach_once", once)
    assert (
        await ktui_remote.attach_ktui("http://box:9", "s1", "keeper", first="/invite")
        == 0
    )
    assert shown == [
        ("s1", "keeper", "", False, "/invite"),
        ("s2", "scout_1", "look here", True, ""),
    ]
    said = capsys.readouterr().out
    assert "s3 keeps running" in said and "left s1" not in said
