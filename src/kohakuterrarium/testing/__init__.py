"""Provide deterministic builders, recorders, and scripted LLMs for tests.

Names load on first use: ``testing.llm`` alone does not import the harness.
"""

import importlib
from typing import Any

_EXPORTS = {
    "ScriptedLLM": "llm",
    "ScriptEntry": "llm",
    "OutputRecorder": "output",
    "EventRecorder": "events",
    "RecordedEvent": "events",
    "TestAgentBuilder": "agent",
    "TestTerrariumBuilder": "terrarium",
    "LLM_FACTORY_TARGETS": "llm_seam",
    "RealProviderBlocked": "llm_seam",
    "install_llm_seam": "llm_seam",
    "real_llm_providers": "llm_seam",
}

__all__ = list(_EXPORTS)


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f"{__name__}.{module}"), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
