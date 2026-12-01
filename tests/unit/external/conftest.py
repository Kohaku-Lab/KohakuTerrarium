"""Shared builders for the external-creature unit tests."""

import asyncio
from contextlib import closing
from typing import Any

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.types import ToolConfigItem
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.external import ScriptedExternalCreature
from kohakuterrarium.testing.output import OutputRecorder

from tests.unit._fakes.package_backend import kt_home  # noqa: F401


class MetaRecorder(OutputRecorder):
    """OutputRecorder that also keeps activity metadata."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: list[tuple[str, dict]] = []

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        self.on_activity(activity_type, detail)
        self.meta.append((activity_type, dict(metadata)))

    def of(self, activity_type: str) -> list[dict]:
        return [m for t, m in self.meta if t == activity_type]


def config(name: str = "ext", *, tools: list[str] = (), **kwargs: Any) -> AgentConfig:
    return AgentConfig(
        name=name,
        system_prompt=kwargs.pop("system_prompt", "You are {{ agent_name }}."),
        tools=[ToolConfigItem(name=t, type="builtin") for t in tools],
        **kwargs,
    )


def build(
    cls: type = ScriptedExternalCreature,
    *,
    turns: list | None = None,
    tools: list[str] = (),
    **kwargs: Any,
) -> tuple[Any, MetaRecorder]:
    """A creature with a metadata-capturing output and no input module."""
    out = MetaRecorder()
    cfg_kwargs = {
        k: kwargs.pop(k)
        for k in list(kwargs)
        if k in {"system_prompt", "output_wiring", "default_plugins"}
    }
    creature = cls(
        config(tools=tools, **cfg_kwargs),
        input_module=NoneInput(),
        output_module=out,
        turns=turns,
        **kwargs,
    )
    return creature, out


@pytest.fixture
def store(tmp_path):
    with closing(SessionStore(str(tmp_path / "ext.kohakutr"))) as s:
        yield s


def events_of(store: SessionStore, name: str = "ext") -> list[dict]:
    return list(store.get_events(name))


async def until(condition, *, steps: int = 500) -> None:
    """Yield to the loop until ``condition()`` holds (bounded)."""
    for _ in range(steps):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition was not reached")
