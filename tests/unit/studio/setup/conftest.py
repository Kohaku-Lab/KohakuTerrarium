"""What setup offers and asks depends on the sessions there are."""

import pytest


@pytest.fixture(autouse=True)
def sessions(monkeypatch, tmp_path):
    """The folder of the sessions, without any of anybody else."""
    folder = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    return folder
