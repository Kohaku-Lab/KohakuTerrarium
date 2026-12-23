"""A machine whose registry gives file types that other programs wrote there."""

import mimetypes

import pytest

WRITTEN = {
    ".js": "text/plain",
    ".mjs": "text/plain",
    ".css": "application/x-css",
    ".svg": "text/plain",
    ".html": "application/x-page",
    ".png": "image/x-png",
    ".webp": "application/x-picture",
}


@pytest.fixture
def written_types(monkeypatch):
    """``mimetypes`` as it is after reading such a registry; undone after the test."""
    types = mimetypes.MimeTypes()
    for suffix, kind in WRITTEN.items():
        types.add_type(kind, suffix)
    monkeypatch.setattr(mimetypes, "inited", True)
    monkeypatch.setattr(mimetypes, "_db", types)
    monkeypatch.setattr(mimetypes, "types_map", types.types_map[True])
    assert mimetypes.guess_type("a.js")[0] == "text/plain"
    return WRITTEN
