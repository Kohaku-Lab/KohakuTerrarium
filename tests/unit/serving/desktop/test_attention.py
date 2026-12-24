"""The taskbar flashes for a window the user does not look at."""

import ctypes
from types import SimpleNamespace

import pytest

import kohakuterrarium.serving.desktop.attention as attention


@pytest.fixture
def page():
    """A window and what its page can call."""
    functions = {}
    window = SimpleNamespace(
        native=SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 4242)),
        expose=lambda *given: functions.update({one.__name__: one for one in given}),
    )
    attention.expose_desktop_attention(window)
    return functions


@pytest.mark.parametrize("in_front, flashes", [(7, True), (4242, False)])
def test_windows_flashes_only_what_is_not_in_front(
    monkeypatch, page, in_front, flashes
):
    flashed = []
    user32 = SimpleNamespace(
        GetForegroundWindow=lambda: in_front,
        FlashWindowEx=lambda info: flashed.append(info) or 1,
    )
    monkeypatch.setattr(attention.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    assert page["get_desktop_capabilities"]()["nativeAttention"] is True
    assert page["request_desktop_attention"]() is flashes
    assert len(flashed) == flashes


def test_missing_native_capability_degrades_safely(monkeypatch, page):
    monkeypatch.setattr(attention.sys, "platform", "linux")
    assert page["get_desktop_capabilities"]() == {
        "surface": "desktop",
        "protocol": 1,
        "nativeAttention": False,
        "staysForGem": True,
    }
    assert page["request_desktop_attention"]() is False
