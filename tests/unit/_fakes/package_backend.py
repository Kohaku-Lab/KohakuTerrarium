"""Build installed packages that declare ``llm_backends:`` for unit tests.

Packages are written under ``$KT_CONFIG_DIR/packages`` so every real reader
(walk, slots, backend registry) sees them without monkeypatching.
"""

import sys
import uuid
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.llm.presets import catalog as presets_mod

PROVIDER_SOURCE = '''
from kohakuterrarium.llm.base import BaseLLMProvider, ChatResponse, LLMConfig


class EchoProvider(BaseLLMProvider):
    """Echo the last user message; records the profile it was built from."""

    built_from = []

    @classmethod
    def from_profile(cls, profile):
        cls.built_from.append(profile)
        return cls(LLMConfig(model=profile.model))

    @classmethod
    def doctor(cls):
        return "echo ready"

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        yield "echo:" + str(messages[-1].get("content"))

    async def _complete_chat(self, messages, **kwargs):
        return ChatResponse("echo", "stop", {}, self.config.model)


class NoFactory:
    """A class that does not follow the provider contract."""
'''


@pytest.fixture
def kt_home(tmp_path, monkeypatch):
    """Isolated config root; restores ``sys.path``, preset caches and its own modules."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(presets_mod, "_all_presets_cache", None)
    monkeypatch.setattr(presets_mod, "_all_presets_key", None)
    yield tmp_path
    for name, module in list(sys.modules.items()):
        if str(getattr(module, "__file__", None) or "").startswith(str(tmp_path)):
            sys.modules.pop(name, None)


def install_backend_package(
    home: Path,
    package: str,
    backends: list[dict],
    *,
    source: str = PROVIDER_SOURCE,
    presets: list[dict] | None = None,
) -> str:
    """Write a package whose module holds ``source``; returns the module name.

    Each backend entry may use ``module: "{module}"`` to point at that module.
    """
    module = f"kt_test_backend_{uuid.uuid4().hex[:8]}"
    root = home / "packages" / package
    root.mkdir(parents=True)
    (root / f"{module}.py").write_text(source, encoding="utf-8")
    entries = [
        {
            k: (v.format(module=module) if isinstance(v, str) else v)
            for k, v in e.items()
        }
        for e in backends
    ]
    manifest = {"name": package, "version": "0.1.0", "llm_backends": entries}
    if presets:
        manifest["llm_presets"] = presets
    (root / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return module


def echo_backend(name: str = "echo", **extra) -> dict:
    """A valid ``llm_backends:`` entry pointing at ``EchoProvider``."""
    return {"name": name, "module": "{module}", "class": "EchoProvider", **extra}


HARNESS_SOURCE = '''
from kohakuterrarium.llm.base import BaseLLMProvider, ChatResponse, LLMConfig
from kohakuterrarium.testing.external import ScriptedExternalCreature


class FakeHarness(ScriptedExternalCreature):
    """External creature bound to the test backend."""


class NarrowHarness(ScriptedExternalCreature):
    """Declares only ``converse``."""

    interfaces = frozenset({"converse"})


class NotACreature:
    """Bound by mistake: not an ExternalCreature."""


class HarnessProvider(BaseLLMProvider):
    """The bound backend's provider class; KT must never build it as a model."""

    built = []

    @classmethod
    def from_profile(cls, profile):
        cls.built.append(profile)
        return cls(LLMConfig(model=profile.model))

    @classmethod
    def doctor(cls):
        return "harness ready"

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        yield "provider was called"

    async def _complete_chat(self, messages, **kwargs):
        return ChatResponse("provider was called", "stop", {}, self.config.model)
'''


def install_harness_package(
    home: Path,
    *,
    package: str = "harness-pkg",
    name: str = "fakeh",
    creature_class: str = "FakeHarness",
    with_provider: bool = True,
    source: str = HARNESS_SOURCE,
    **flags: bool,
) -> str:
    """Install a package whose backend ``name`` is bound to ``creature_class``.

    Declares presets ``<name>/h-1`` (model ``m1``) and ``<name>/h-2`` (``m2``).
    ``flags`` are extra entry keys (``exclusive_models``, ``locked_creature``).
    Returns the module name.
    """
    entry = {"name": name, "creature_class": creature_class, "credentials": "none"}
    entry.update(flags)
    entry["module"] = "{module}"
    if with_provider:
        entry["class"] = "HarnessProvider"
    return install_backend_package(
        home,
        package,
        [entry],
        source=source,
        presets=[
            {"name": "h-1", "provider": name, "model": "m1"},
            {"name": "h-2", "provider": name, "model": "m2"},
        ],
    )
