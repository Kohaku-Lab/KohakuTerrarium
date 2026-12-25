"""The terminal speaks English in these tests, whatever this computer speaks."""

import pytest

from kohakuterrarium.utils.wording.language import prefer


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    yield
    prefer(None)
