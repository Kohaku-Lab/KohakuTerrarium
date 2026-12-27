"""Programs that KT would start, answered by the test."""

from collections.abc import Callable
from types import ModuleType
from typing import Any

import pytest

from kohakuterrarium.utils.outside import index


def answer_programs(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, run: Callable[..., Any]
) -> None:
    """Have ``run``, called as ``subprocess.run``, answer what ``module`` starts, and what is
    run for it to get libraries."""

    def outside(
        command: list[str], _url: str, _elsewhere: Any, slow: Any = None, **given: Any
    ) -> None:
        run(command, check=True, capture_output=True, **given)

    monkeypatch.setattr(module.subprocess, "run", run)
    monkeypatch.setattr(index, "run_outside", outside)
    monkeypatch.setattr(index, "pip_settings", dict)
