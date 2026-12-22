"""The ``KT_TEST_LLM_SCRIPT`` switch: every model of this process is a scripted one.

The variable names a ``{"script": [...]}`` file. While it is set, the provider
factories in ``bootstrap.llm`` answer from that file, no real provider can be
constructed, and external creature backends count as plain models. A process
that cannot do this ends. Child processes inherit the variable, and with it
the switch. The testing package is imported only while it is set.
"""

import importlib
import os
from collections.abc import Callable
from typing import Any, NoReturn

SCRIPT_ENV = "KT_TEST_LLM_SCRIPT"


class RealProviderBlocked(RuntimeError):
    """A real LLM provider was constructed while scripted models are required."""


def scripted_models() -> bool:
    """Whether this process must answer with scripted models."""
    return bool(os.environ.get(SCRIPT_ENV))


def refuse_real_provider(provider: object) -> None:
    """Raise when ``provider`` is constructed while scripted models are required."""
    if scripted_models():
        raise RealProviderBlocked(
            f"{type(provider).__name__} was constructed while {SCRIPT_ENV} is set; "
            "build models through kohakuterrarium.bootstrap.llm"
        )


def scripted_factory() -> Callable[..., Any]:
    """The factory that replaces every provider factory; ends the process without one."""
    path = os.environ.get(SCRIPT_ENV, "")
    try:
        seam = importlib.import_module("kohakuterrarium.testing.subprocess_seam")
        return seam.scripted_factory(path)
    except Exception as exc:
        stop(f"the scripted model cannot be used: {exc}")


def stop(problem: str) -> NoReturn:
    """End the process instead of answering with a real model."""
    raise SystemExit(
        f"{SCRIPT_ENV} is set, but {problem}\n"
        f"Nothing was sent to a model. Fix {SCRIPT_ENV} or unset it to use real models."
    )


__all__ = [
    "SCRIPT_ENV",
    "RealProviderBlocked",
    "refuse_real_provider",
    "scripted_factory",
    "scripted_models",
    "stop",
]
