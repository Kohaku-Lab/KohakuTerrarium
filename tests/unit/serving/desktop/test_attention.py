"""The taskbar flashes for a window the user does not look at."""

import ctypes
from types import SimpleNamespace

import pytest

import kohakuterrarium.serving.desktop.attention as attention


@pytest.mark.parametrize(
    "platform, in_front, can, flashes",
    [
        ("win32", 7, True, True),
        ("win32", 4242, True, False),
        # Without the toolkit of its desktop.
        ("linux", 7, False, False),
    ],
)
def test_only_what_is_not_in_front_flashes(
    monkeypatch, platform, in_front, can, flashes
):
    flashed, page = [], {}
    window = SimpleNamespace(
        native=SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 4242)),
        expose=lambda *given: page.update({one.__name__: one for one in given}),
    )
    user32 = SimpleNamespace(
        GetForegroundWindow=lambda: in_front,
        FlashWindowEx=lambda info: flashed.append(info) or 1,
    )
    monkeypatch.setattr(attention.sys, "platform", platform)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    attention.expose_desktop_attention(window)
    assert page["get_desktop_capabilities"]()["nativeAttention"] is can
    assert page["request_desktop_attention"]() is flashes
    assert len(flashed) == flashes
