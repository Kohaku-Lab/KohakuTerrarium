"""Programs that KT would start, answered by the test."""

from collections.abc import Callable
from types import ModuleType
from typing import Any

import pytest


def answer_programs(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, run: Callable[..., Any]
) -> None:
    """Have ``run``, called as ``subprocess.run``, answer what ``module`` starts."""

    def outside(command: list[str], _url: str, _elsewhere: Any, **given: Any) -> None:
        run(command, check=True, capture_output=True, **given)

    monkeypatch.setattr(module.subprocess, "run", run)
    monkeypatch.setattr(module, "run_outside", outside)
