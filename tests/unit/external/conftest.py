"""Shared builders for the external-creature unit tests."""

from contextlib import closing
from typing import Any

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.types import ToolConfigItem
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.external import ScriptedExternalCreature
from kohakuterrarium.testing.output import OutputRecorder

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


class Plain(ScriptedExternalCreature):
    """Only ``converse``: every other interface takes the core default."""

    interfaces = frozenset({"converse"})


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


def build(
    cls: type = ScriptedExternalCreature,
    *,
    turns: list | None = None,
    tools: list[str] = (),
    **kwargs: Any,
) -> tuple[Any, MetaRecorder]:
    """A creature with a metadata-capturing output and no input module."""
    out = MetaRecorder()
    config = AgentConfig(
        name="ext",
        system_prompt="You are {{ agent_name }}.",
        tools=[ToolConfigItem(name=t, type="builtin") for t in tools],
    )
    creature = cls(
        config, input_module=NoneInput(), output_module=out, turns=turns, **kwargs
    )
    return creature, out


def silent() -> dict[str, Any]:
    """The modules of an agent that nobody writes to or reads from."""
    return {"input_module": NoneInput(), "output_module": NoneOutput()}


def install_echo(home, **settings) -> None:
    """Install a backend bound to no creature class, with the model ``echo/e``."""
    install_backend_package(
        home,
        "p",
        [echo_backend(**settings)],
        presets=[{"name": "e", "provider": "echo", "model": "m"}],
    )


@pytest.fixture
def store(tmp_path):
    with closing(SessionStore(str(tmp_path / "ext.kohakutr"))) as s:
        yield s


def events_of(store: SessionStore, *types: str) -> list[dict]:
    """The recorded events of the creature, of ``types`` only when given."""
    return [e for e in store.get_events("ext") if not types or e["type"] in types]
