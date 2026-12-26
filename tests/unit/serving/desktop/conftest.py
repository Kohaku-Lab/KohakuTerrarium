"""What every test of the app's server has: a process that nobody left alone yet."""

import pytest

import kohakuterrarium.session.run_state as run_state


@pytest.fixture(autouse=True)
def _kept(monkeypatch):
    monkeypatch.setattr(run_state, "_left_alone", False)
