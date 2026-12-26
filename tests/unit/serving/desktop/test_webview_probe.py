"""Which Linux gets a window of its own: GTK with WebKit2, or Qt with its web engine."""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.serving.desktop import webview_probe as probe


def _gi(webkit=None):
    def require_version(namespace, version):
        if namespace == "WebKit2" and version != webkit:
            raise ValueError(f"{namespace} {version} unavailable")

    return SimpleNamespace(require_version=require_version)


@pytest.mark.parametrize(
    "platform, importable, available",
    [
        # Windows and macOS always have one.
        ("win32", {}, True),
        ("darwin", {}, True),
        ("linux", {"gi": _gi("4.0")}, True),
        ("linux", {"gi": _gi("4.1")}, True),
        ("linux", {"gi": _gi()}, False),
        ("linux", {"qtpy": None, "PySide6.QtWebEngineWidgets": None}, True),
        ("linux", {"qtpy": None}, False),
        ("linux", {"PyQt6.QtWebEngineWidgets": None}, False),
        ("linux", {}, False),
    ],
)
def test_a_window_needs_a_toolkit_and_its_web_view(
    monkeypatch, platform, importable, available
):
    def import_module(name):
        if name not in importable:
            raise ImportError(name)
        return importable[name]

    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(probe.importlib, "import_module", import_module)
    assert probe.native_window_available() is available
    # Elsewhere the names of the packages to install are told.
    assert ("gir1.2-webkit2-4.1" in probe.describe()) is not available
