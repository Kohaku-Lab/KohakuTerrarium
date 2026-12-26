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
    "importable, available",
    [
        ({"gi": _gi("4.0")}, True),
        ({"gi": _gi("4.1")}, True),
        ({"gi": _gi()}, False),
        ({"qtpy": None, "PySide6.QtWebEngineWidgets": None}, True),
        ({"qtpy": None}, False),
        ({"PyQt6.QtWebEngineWidgets": None}, False),
        ({}, False),
    ],
)
def test_a_window_needs_a_toolkit_and_its_web_view(monkeypatch, importable, available):
    def import_module(name):
        if name not in importable:
            raise ImportError(name)
        return importable[name]

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(probe.importlib, "import_module", import_module)
    assert probe.native_window_available() is available
    # Elsewhere the names of the packages to install are told.
    assert ("gir1.2-webkit2-4.1" in probe.describe()) is not available
