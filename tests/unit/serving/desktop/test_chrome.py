"""Platform gating for optional desktop chrome."""

import sys
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop import chrome as desktop_chrome


class _Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self


def test_non_windows_does_not_load_winforms_or_touch_window(monkeypatch):
    monkeypatch.setattr(desktop_chrome.sys, "platform", "linux")
    desktop_chrome.configure_desktop_chrome(object())
    assert "kohakuterrarium.serving.desktop.titlebar" not in sys.modules


def test_old_document_bridge_calls_cannot_overwrite_new_document(monkeypatch):
    event_module = pytest.importorskip("webview.event")
    bridge = pytest.importorskip("webview.util").js_bridge_call
    monkeypatch.setattr(desktop_chrome.sys, "platform", "win32")
    monkeypatch.setattr(desktop_chrome, "_enable_per_monitor_dpi", lambda: True)
    queue, applied = [], []
    queued = threading.Event()
    returned = threading.Event()

    def enqueue(dark, is_current):
        queue.append((dark, is_current))
        queued.set()
        return True

    window = SimpleNamespace(
        _functions={},
        _js_api=None,
        _desktop_titlebar=SimpleNamespace(set_dark=enqueue),
        evaluate_js=lambda script: returned.set() if '"late_old"' in script else None,
    )
    window.expose = lambda *functions: window._functions.update(
        {f.__name__: f for f in functions}
    )
    window.events = SimpleNamespace(
        **{
            name: event_module.Event(window, True)
            for name in ("before_show", "before_load", "loaded")
        }
    )
    desktop_chrome.configure_desktop_chrome(window)
    window.events.before_load.set()
    bridge(window, "set_desktop_theme", [False, 1], "old")
    assert queued.wait(2)
    queued.clear()
    window.events.before_load.set()
    bridge(window, "set_desktop_theme", [True, 2], "new")
    assert queued.wait(2)
    for dark, is_current in reversed(queue):
        if is_current():
            applied.append(dark)
    assert applied == [True]
    returned.clear()
    bridge(window, "set_desktop_theme", [False, 1], "late_old")
    assert returned.wait(2)
    assert len(queue) == 2


def test_the_page_can_only_name_a_theme_of_its_own_document(monkeypatch):
    monkeypatch.setattr(desktop_chrome.sys, "platform", "win32")
    monkeypatch.setattr(desktop_chrome, "_enable_per_monitor_dpi", lambda: True)
    page, applied = [], []
    names = ("before_show", "before_load", "loaded")
    events = SimpleNamespace(**{name: _Event() for name in names})
    window = SimpleNamespace(events=events, expose=page.append)
    desktop_chrome.configure_desktop_chrome(window)
    (set_theme,) = page
    assert set_theme(True, 0) is False
    window._desktop_titlebar = SimpleNamespace(
        set_dark=lambda dark, is_current: applied.append(dark) or is_current()
    )
    given = [("false", 0), (False, "0"), (False, 1), (False, 0)]
    assert [set_theme(*one) for one in given] == [False, False, False, True]
    assert applied == [False]
    # Loaded only once the window is shown, on Windows alone.
    assert "kohakuterrarium.serving.desktop.titlebar" not in sys.modules
