"""What is said on leaving a session that runs in a server."""

import pytest

pytest.importorskip("kohakutui")

from kohakuterrarium.builtins.ktui.servers import DEFAULT_URL  # noqa: E402
from kohakuterrarium.terrarium.engine.cli.ktui_remote import attach_note  # noqa: E402


def test_the_command_attaches_to_the_same_server(monkeypatch):
    monkeypatch.setenv("KT_SERVER_URL", DEFAULT_URL)
    assert attach_note(DEFAULT_URL, "s1").endswith("  kt attach s1")
    other = "http://127.0.0.1:9123"
    assert attach_note(other, "s1").endswith(f"  kt attach s1 --url {other}")
