"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.model_names`."""

import threading

import pytest
import yaml

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.profiles.resolve import set_default_model
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature import model_names
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.parsed import ParsedFile

CREATURES = 4


@pytest.fixture
async def service(tmp_path):
    """A service whose creatures name no model, as on a server without one."""
    config = tmp_path / "probe"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: probe\nsystem_prompt: hi\ninput: {type: none}\noutput: {type: none}\n",
        encoding="utf-8",
    )
    async with Terrarium() as engine:
        for index in range(CREATURES):
            creature = await engine.add_creature(
                str(config), creature_id=f"c{index}", start=False
            )
            creature.agent._llm_identifier = ""
            creature.agent.llm = DeferredLLMProvider("no model yet")
        yield LocalTerrariumService(engine)


async def _names(service) -> set[str]:
    return {info.llm_name for info in await service.list_creatures()}


async def _every_read(service) -> None:
    await service.list_creatures()
    await service.get_creature_info("c0")
    await service.creature_status("c0")
    await service.status_snapshot()
    await service.runtime_graph_snapshot()


async def _asked_by_the_host(service) -> None:
    """The same questions, as a machine answers them."""
    adapter = TerrariumRuntimeAdapter(service.engine, _Node())
    one = {"creature_id": "c0"}
    for kind, body in (
        ("list_creatures", {}),
        ("get_creature_info", one),
        ("creature_status", one),
        ("status_snapshot", {}),
    ):
        message = AppMessage(
            namespace=adapter.NAMESPACE,
            type=kind,
            body=body,
            sender_node="host",
            request_id=None,
            in_reply_to=None,
        )
        assert "error" not in await adapter._dispatch(message)


class _Node:
    client_id = "machine"

    def register_app_extension(self, namespace, handler):
        pass


@pytest.mark.parametrize("read", [_every_read, _asked_by_the_host])
async def test_no_status_reads_settings_on_the_event_loop(service, monkeypatch, read):
    set_default_model("openrouter/mimo-v2.6-pro")
    profiles = config_dir() / "llm_profiles.yaml"
    profiles.write_text("{}", encoding="utf-8")
    readers, parse = [], ParsedFile.read

    def observed(self, path):
        # A prompt that is made anew meanwhile reads settings of its own.
        if path == profiles:
            readers.append(threading.get_ident())
        return parse(self, path)

    monkeypatch.setattr(ParsedFile, "read", observed)
    await read(service)
    assert readers and threading.get_ident() not in readers


async def test_a_listing_looks_equal_requests_up_once(service, monkeypatch):
    asked, find = [], model_names.find_model_name

    def observed(request):
        asked.append(request)
        return find(request)

    monkeypatch.setattr(model_names, "find_model_name", observed)
    await service.list_creatures()
    assert asked == [{}]
    service.engine.get_creature("c1").agent._llm_selector = "anthropic/claude-opus-4.7"
    assert await _names(service) == {"", "anthropic/claude-opus-4.7"}
    assert asked == [{}, {}, {"picked": "anthropic/claude-opus-4.7"}]


@pytest.mark.parametrize("by_hand", [False, True])
async def test_a_changed_default_model_is_seen_by_the_next_listing(service, by_hand):
    assert await _names(service) == {""}
    if by_hand:
        (config_dir() / "llm_profiles.yaml").write_text(
            yaml.safe_dump({"default_model": "openai/gpt-5.6-sol"}), encoding="utf-8"
        )
    else:
        set_default_model("openai/gpt-5.6-sol")
    assert await _names(service) == {"openai/gpt-5.6-sol"}
    status = await service.creature_status("c0")
    assert status["llm_name"] == "openai/gpt-5.6-sol"


async def test_a_model_switched_during_the_lookup_is_kept(service, monkeypatch):
    agent = service.engine.get_creature("c0").agent

    def switched_meanwhile(request):
        agent._llm_identifier = "openai/chosen"
        return "openai/default"

    monkeypatch.setattr(model_names, "find_model_name", switched_meanwhile)
    names = {info.creature_id: info.llm_name for info in await service.list_creatures()}
    assert names.pop("c0") == "openai/chosen"
    assert set(names.values()) == {"openai/default"}


async def test_a_failed_lookup_leaves_the_listing_usable(service, monkeypatch):
    def broken(request):
        raise ValueError("unreadable settings")

    monkeypatch.setattr(model_names, "find_model_name", broken)
    assert await _names(service) == {""}
