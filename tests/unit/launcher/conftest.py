"""The launcher sets variables for the program it starts; no test hands them on."""

import pytest


@pytest.fixture(autouse=True)
def _launcher_variables(monkeypatch):
    # ``delenv`` restores only a variable that was there.
    for name in ("KT_LAUNCHER_EXEC", "PYTHONNOUSERSITE"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
