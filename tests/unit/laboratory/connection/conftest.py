"""The intervals in which KT looks and tries again, short enough for a test."""

import pytest

from kohakuterrarium.laboratory.adapters.terrarium import broadcast
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.studio.sessions import parts


@pytest.fixture(autouse=True)
def short_intervals(monkeypatch):
    monkeypatch.setattr(parts, "LOOK_AGAIN_SECONDS", (0.1, 1.0))
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    monkeypatch.setattr(broadcast, "HOST_SECONDS", 1.0)
