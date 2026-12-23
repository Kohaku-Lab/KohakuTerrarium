"""Unit tests for :mod:`kohakuterrarium.core.agent.model`."""

import json
import types

import httpx
import pytest
from openai import AsyncOpenAI

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import model as am
from kohakuterrarium.core.agent import model_name
from kohakuterrarium import Agent, Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.agent.history.compact import AgentCompactMixin
from kohakuterrarium.core.agent.history.selection import (
    load_model_selection,
    restore_selections,
)
from kohakuterrarium.core.agent.model import AgentModelMixin
from kohakuterrarium.laboratory.identity_cache import IdentityCache
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import (
    PROVIDER_KEY_MAP,
    clear_api_key_resolver,
    register_api_key_resolver,
    save_api_key,
)
from kohakuterrarium.llm.profiles.backends import save_yaml_store
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, ModelIdentity
from kohakuterrarium.modules.plugin import PluginContext
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


@pytest.mark.real_llm_provider
@pytest.mark.parametrize("persisted", [True, False], ids=["saved", "temporary"])
async def test_go_session_header_survives_model_switches(
    tmp_path, monkeypatch, persisted
):
    monkeypatch.setenv("OPENCODE_GO_API_KEY", "local-request-capture")
    save_yaml_store(
        {"presets": {"opencode-go": {"a": {"model": "a"}, "b": {"model": "b"}}}}
    )
    requests = []

    def capture(request):
        assert (
            str(request.url)
            == "https://opencode.ai/inference/go/openai/v1/chat/completions"
        )
        model = json.loads(request.content)["model"]
        requests.append((model, request.headers["x-opencode-session"]))
        return httpx.Response(
            200,
            json={
                "id": "reply",
                "object": "chat.completion",
                "created": 0,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    def capturing_client(**options):
        client = httpx.AsyncClient(transport=httpx.MockTransport(capture))
        return AsyncOpenAI(**options, http_client=client)

    monkeypatch.setattr(
        "kohakuterrarium.llm.openai.provider.AsyncOpenAI", capturing_client
    )
    saved_ids = []
    async with Terrarium(session_dir=tmp_path) as engine:
        service = LocalTerrariumService(engine)
        for _ in range(2):
            creature = await engine.add_creature(
                AgentConfig(name="chat"),
                llm="opencode-go/a",
                pwd=str(tmp_path),
                session=persisted,
                io="headless",
            )
            if persisted:
                saved_ids.append(creature.agent.session_store.session_id)
            for model in (None, "b", "a"):
                if model:
                    await service.switch_model(
                        creature.creature_id, f"opencode-go/{model}"
                    )
                await creature.agent.controller.llm.chat_complete(
                    [{"role": "user", "content": "hello"}]
                )

    models, ids = zip(*requests)
    assert models == ("a", "b", "a", "a", "b", "a")
    assert ids[0] == ids[1] == ids[2]
    assert ids[3] == ids[4] == ids[5]
    assert ids[0] and ids[3] and ids[0] != ids[3]
    if persisted:
        assert [ids[0], ids[3]] == saved_ids


@pytest.mark.real_llm_provider
@pytest.mark.parametrize("fail_first_close", [False, True])
async def test_replaced_clients_stay_open_for_borrowers_and_close_on_stop(
    tmp_path, monkeypatch, fail_first_close
):
    monkeypatch.setenv("KT_CLOSE_TEST_KEY", "dummy-local-key")
    save_yaml_store(
        {
            "version": 2,
            "backends": {
                "close-test": {
                    "backend_type": "openai",
                    "base_url": "http://127.0.0.1:9/v1",
                    "api_key_env": "KT_CLOSE_TEST_KEY",
                }
            },
            "presets": {"close-test": {"next": {"model": "test-model"}}},
        }
    )
    original = OpenAIProvider(
        model="test-model", api_key="dummy-local-key", base_url="http://127.0.0.1:9/v1"
    )
    agent = await Agent.build(
        AgentConfig(
            name="switch",
            compact={"enabled": False, "compact_model": "close-test/next"},
        ),
        llm=original,
        pwd=tmp_path,
        io="headless",
    )
    providers = [original]
    close_client = original._client.close
    close_calls = 0

    async def observed_close():
        nonlocal close_calls
        close_calls += 1
        if fail_first_close and close_calls == 1:
            raise RuntimeError("client close failed")
        await close_client()

    monkeypatch.setattr(original._client, "close", observed_close)
    try:
        await agent.start()
        borrower = original.fork()
        for _ in range(2):
            providers.append(agent.compact_manager._llm)
            agent.switch_model("close-test/next")
            providers.append(agent.llm)
        providers.append(agent.compact_manager._llm)
        assert all(not p._client.is_closed() for p in providers)
        await borrower.close()
        assert not original._client.is_closed()
        if fail_first_close:
            with pytest.raises(RuntimeError, match="client close failed"):
                await agent.stop()
            assert all(p._client.is_closed() for p in providers[1:])
        await agent.stop()
        assert all(p._client.is_closed() for p in providers)
        await agent.stop()
        assert close_calls == (2 if fail_first_close else 1)
    finally:
        await agent.stop()
        for provider in providers:
            await provider.close()


class _Router:
    def __init__(self):
        self.calls: list[tuple] = []

    def notify_activity(self, kind, msg, metadata=None):
        self.calls.append((kind, msg, metadata))


def _build_agent(
    *,
    profile=None,
    new_llm=None,
    has_compact=True,
    compact_max=0,
    llm_max=10000,
    identifier="openai/gpt-4",
    llm_profile="",
    llm_model="",
):
    """Compose a duck-typed agent that satisfies AgentModelMixin's surface."""

    class _Agent(AgentModelMixin, AgentCompactMixin):
        pass

    a = _Agent()
    a.llm = types.SimpleNamespace(model="prev", _profile_max_context=llm_max)
    a.controller = types.SimpleNamespace(llm=a.llm)
    # Sub-agent manager — sub-agents resolve their LLM
    # from its ``llm`` attribute at spawn time.
    a.subagent_manager = types.SimpleNamespace(llm=a.llm)
    if has_compact:
        a.compact_manager = types.SimpleNamespace(
            _llm=a.llm,
            config=types.SimpleNamespace(
                threshold=0.8,
                max_tokens=8000,
            ),
        )
    else:
        a.compact_manager = None
    a.output_router = _Router()
    a.config = types.SimpleNamespace(
        name="alice",
        llm_profile=llm_profile,
        model=llm_model,
        provider="",
        variation_selections={},
    )
    a._llm_selector = None
    a._llm_identifier = ""
    a.session_store = None
    a._new_llm = new_llm
    return a


# ── switch_model ─────────────────────────────────────────────────


_OPENAI = types.SimpleNamespace(provider="openai")


class TestSwitchModel:
    @pytest.mark.real_llm_provider
    def test_plugin_identity_tracks_variation_only_switch(self, monkeypatch):
        monkeypatch.setattr(am, "sync_provider_tools", lambda agent: None)
        agent = _build_agent(has_compact=False)
        agent._init_model_state(agent.llm)
        ctx = PluginContext(model="prev", _host_agent=agent)
        agent.switch_model("codex/gpt-6.1-sol@reasoning=medium,context=500000")
        before = ctx.model_identity
        agent.switch_model("codex/gpt-6.1-sol@context=500k,reasoning=high")
        after = ctx.model_identity
        assert before.model == after.model == agent.llm.model
        assert before.selected_variations == {"reasoning": "medium", "context": "500k"}
        assert after.selected_variations == {"reasoning": "high", "context": "500k"}
        assert ctx.model == "prev"

    def test_unknown_profile_raises(self, monkeypatch):
        monkeypatch.setattr(am, "resolve_controller_llm", lambda *a, **k: None)
        a = _build_agent()
        with pytest.raises(ValueError, match="not found"):
            a.switch_model("ghost")

    def test_swaps_llm_and_emits_session_info(self, monkeypatch):
        new_llm = types.SimpleNamespace(model="gpt-5", _profile_max_context=20000)
        provider_tool_syncs = []
        monkeypatch.setattr(am, "sync_provider_tools", provider_tool_syncs.append)
        monkeypatch.setattr(am, "resolve_controller_llm", lambda *a, **k: _OPENAI)
        monkeypatch.setattr(am, "create_llm_from_profile_name", lambda n: new_llm)
        monkeypatch.setattr(am, "profile_to_identifier", lambda p: "openai/gpt-5")

        # Stub compact LLM construction so we don't go into bootstrap.
        captured = []

        def fake_build(self, cfg):
            captured.append(cfg)
            return new_llm  # share

        monkeypatch.setattr(AgentCompactMixin, "_build_compact_llm", fake_build)

        a = _build_agent()
        out = a.switch_model("openai/gpt-5")
        assert out == "openai/gpt-5"
        # LLM swapped.
        assert a.llm is new_llm
        assert a.controller.llm is new_llm
        assert provider_tool_syncs == [a]
        assert a._llm_identifier == "openai/gpt-5"
        assert a._llm_selector == "openai/gpt-5"
        # The swap MUST propagate to the sub-agent manager — sub-agents
        # resolve their LLM from ``subagent_manager.llm`` at spawn time,
        # so a sub-agent dispatched after a ``/model`` switch (or the
        # frontend model-selection modal, which routes here too) would
        # otherwise still run on the model the agent booted with.
        assert a.subagent_manager.llm is new_llm
        # Compact manager rebuilt + max_tokens updated.
        assert a.compact_manager._llm is new_llm
        assert a.compact_manager.config.max_tokens == 20000
        # session_info activity emitted with compact_threshold = max * threshold.
        kind, msg, meta = a.output_router.calls[0]
        assert kind == "session_info"
        assert meta["llm_name"] == "openai/gpt-5"
        assert meta["max_context"] == 20000
        assert meta["compact_threshold"] == 16000  # 20000 * 0.8

    def test_switch_registers_emergency_drop_on_new_provider(self, monkeypatch):
        # A drop after the switch must sync the controller conversation
        # like the boot provider does — the new provider needs the same
        # callback registration.
        registered = []
        new_llm = types.SimpleNamespace(
            model="gpt-5",
            _profile_max_context=0,
            on_emergency_drop=lambda cb: registered.append(cb),
        )
        monkeypatch.setattr(am, "resolve_controller_llm", lambda *a, **k: _OPENAI)
        monkeypatch.setattr(am, "create_llm_from_profile_name", lambda n: new_llm)
        monkeypatch.setattr(am, "profile_to_identifier", lambda p: "openai/gpt-5")
        monkeypatch.setattr(
            AgentCompactMixin, "_build_compact_llm", lambda self, cfg: new_llm
        )

        a = _build_agent()
        a._on_provider_emergency_drop = lambda msgs: None
        a.switch_model("openai/gpt-5")
        assert registered == [a._on_provider_emergency_drop]

    def test_compact_manager_optional(self, monkeypatch):
        new_llm = types.SimpleNamespace(model="x", _profile_max_context=0)
        monkeypatch.setattr(am, "resolve_controller_llm", lambda *a, **k: _OPENAI)
        monkeypatch.setattr(am, "create_llm_from_profile_name", lambda n: new_llm)
        monkeypatch.setattr(am, "profile_to_identifier", lambda p: "x/y")
        a = _build_agent(has_compact=False)
        out = a.switch_model("x/y")
        assert out == "x/y"
        # No notify_activity crash even without a compact manager.
        assert a.output_router.calls

    def test_window_follows_the_chat_model_not_the_compact_model(self, monkeypatch):
        new_llm = types.SimpleNamespace(model="m", _profile_max_context=4000)
        distinct_compact = types.SimpleNamespace(
            model="compact-m", _profile_max_context=8000
        )
        monkeypatch.setattr(am, "resolve_controller_llm", lambda *a, **k: _OPENAI)
        monkeypatch.setattr(am, "create_llm_from_profile_name", lambda n: new_llm)
        monkeypatch.setattr(am, "profile_to_identifier", lambda p: "id")
        monkeypatch.setattr(
            AgentCompactMixin,
            "_build_compact_llm",
            lambda self, cfg: distinct_compact,
        )
        a = _build_agent()
        a.switch_model("id")
        assert a.compact_manager._llm is distinct_compact
        assert a.compact_manager.config.max_tokens == 4000


# ── llm_identifier ───────────────────────────────────────────────


class TestLLMIdentifier:
    def test_cached_returned_directly(self):
        a = _build_agent()
        a._llm_identifier = "cached/id"
        assert a.llm_identifier() == "cached/id"

    def test_resolved_via_profile_when_empty(self, monkeypatch):
        monkeypatch.setattr(
            model_name, "resolve_controller_llm", lambda *a, **k: _OPENAI
        )
        monkeypatch.setattr(
            model_name, "profile_to_identifier", lambda p: "resolved/id"
        )
        a = _build_agent(llm_profile="x")
        assert a.llm_identifier() == "resolved/id"
        # Cached now.
        assert a._llm_identifier == "resolved/id"

    def test_falls_back_to_llm_model_when_unresolvable(self, monkeypatch):
        monkeypatch.setattr(model_name, "resolve_controller_llm", lambda *a, **k: None)
        a = _build_agent()
        a.llm.model = "raw-name"
        assert a.llm_identifier() == "raw-name"

    def test_uses_llm_when_present(self, monkeypatch):
        captured = {}

        def fake_resolve(data, **k):
            captured["data"] = data
            return None

        monkeypatch.setattr(model_name, "resolve_controller_llm", fake_resolve)
        a = _build_agent()
        a._llm_selector = "override/profile"
        a.llm.model = "fallback"
        a.llm_identifier()
        assert captured["data"]["llm"] == "override/profile"


class TestNoModel:
    """An agent without a model takes the first one that can be found."""

    @pytest.fixture
    def agent(self):
        agent = _build_agent(identifier="")
        agent.llm.model = ""
        # Twice: the second look must not settle for what the first one missed.
        assert (agent.llm_identifier(), agent.llm_identifier()) == ("", "")
        return agent

    @staticmethod
    def _consent():
        login = login_consent.login_path(login_consent.CODEX_CLI)
        login.parent.mkdir(parents=True, exist_ok=True)
        login.write_text('{"tokens": {"access_token": "t"}}', encoding="utf-8")
        login_consent.allow(login_consent.CODEX_CLI)

    @pytest.mark.parametrize(
        ("change", "provider"),
        [
            (lambda: save_api_key("openai", "k"), "openai"),
            (
                lambda: save_yaml_store(
                    {"default_model": "anthropic/claude-sonnet-5.6"}
                ),
                "anthropic",
            ),
            (lambda: TestNoModel._consent(), "codex"),
            (lambda: CodexTokens(access_token="t", refresh_token="r").save(), "codex"),
        ],
        ids=["key", "profile", "consent", "login"],
    )
    def test_what_a_model_is_found_by_is_seen_at_once(self, agent, change, provider):
        change()
        assert agent.llm_identifier().partition("/")[0] == provider

    def test_a_key_in_the_environment_is_seen_at_once(self, agent, monkeypatch):
        monkeypatch.setenv(PROVIDER_KEY_MAP["openai"], "k")
        assert agent.llm_identifier().startswith("openai/")

    async def test_a_key_of_the_host_comes_and_goes(self, agent):
        async def answer(**_kwargs):
            return {"key": "k"}

        cache = IdentityCache(types.SimpleNamespace(request=answer))
        register_api_key_resolver(cache.sync_api_key)
        try:
            assert agent.llm_identifier() == ""
            assert await cache.get_api_key("openai") == "k"
            assert agent.llm_identifier().startswith("openai/")
            agent._llm_identifier = ""
            cache.invalidate(kind="key")
            assert agent.llm_identifier() == ""
        finally:
            clear_api_key_resolver()


class TestContextSelectionRoundTrip:
    """``@context=<n>`` survives a switch, its persisted selector and a restore."""

    @staticmethod
    def _real_profile_llm(monkeypatch):
        def build(selector):
            profile = am.resolve_controller_llm({}, llm=selector)
            return types.SimpleNamespace(
                model=profile.model,
                _profile_max_context=profile.max_context,
                _profile_context_window=profile.context_window,
            )

        monkeypatch.setattr(am, "create_llm_from_profile_name", build)
        monkeypatch.setattr(am, "sync_provider_tools", lambda agent: None)
        monkeypatch.setattr(
            AgentCompactMixin, "_build_compact_llm", lambda self, cfg: self.llm
        )

    @pytest.mark.parametrize(
        "selector,identifier,tokens",
        [
            (
                "codex/gpt-6.1-sol@reasoning=high,context=500000",
                "codex/gpt-6.1-sol@context=500k,reasoning=high",
                500_000,
            ),
            # Saved selections from the removed context groups.
            (
                "codex/gpt-6-astra@context=272k",
                "codex/gpt-6-astra@context=272k",
                272_000,
            ),
            ("codex/gpt-5.6-sol@1m", "codex/gpt-5.6-sol@context=1m", 1_000_000),
        ],
    )
    def test_switch_persist_and_restore_keep_the_number(
        self, monkeypatch, selector, identifier, tokens
    ):
        self._real_profile_llm(monkeypatch)
        store = types.SimpleNamespace(state={}, meta={})
        a = _build_agent()
        a.session_store = store
        assert a.switch_model(selector) == identifier
        assert a.llm._profile_max_context == tokens
        assert a.compact_manager.config.max_tokens == tokens
        _kind, _msg, meta = a.output_router.calls[-1]
        assert meta["llm_name"] == identifier
        assert meta["max_context"] == tokens
        assert meta["context_window"] == 1_000_000
        assert store.state["alice:model_selection"] == identifier

        resumed = _build_agent()
        restore_selections(resumed, store)
        assert resumed.llm_identifier() == identifier
        assert resumed.llm._profile_max_context == tokens

    def test_config_variation_selections_resolve_the_identifier(self):
        a = _build_agent(llm_profile="codex/gpt-6.1-sol")
        a.config.variation_selections = {"context": "400000"}
        assert a.llm_identifier() == "codex/gpt-6.1-sol@context=400k"


def _write_model_config(default):
    save_yaml_store(
        {
            "backends": {
                "local": {"backend_type": "openai", "base_url": "http://127.0.0.1:9/v1"}
            },
            "presets": {"local": {"small": {"model": "small-1"}}},
            **({"default_model": default} if default else {}),
        }
    )


class TestDeferredModel:
    """An agent built before any model was set up takes one at its next turn."""

    @pytest.fixture
    def keyless(self, tmp_path, monkeypatch):
        def build():
            return Agent(
                AgentConfig(name="new", agent_path=tmp_path),
                input_module=NoneInput(),
                output_module=NoneOutput(),
                strict=False,
            )

        answers = {"error": "no model yet"}

        def create(config, selector=None):
            if answers["error"]:
                raise ValueError(answers["error"])
            return ScriptedLLM(["hello", "again"])

        monkeypatch.setattr(agent_init, "create_llm_provider", create)
        return build, answers

    async def test_the_next_turn_uses_a_model_set_up_meanwhile(self, keyless):
        build, answers = keyless
        agent = build()
        async with agent:
            failed = await agent.run("hi", raise_on_error=False)
            assert failed.status == "error" and "no model yet" in failed.error

            answers["error"] = "the key is still missing"
            failed = await agent.run("hi", raise_on_error=False)
            assert "the key is still missing" in failed.error

            answers["error"] = ""
            placeholder = agent.llm
            result = await agent.run("hi again")
            assert result.text == "hello"
            assert agent.controller.llm is agent.llm is not placeholder
            assert agent.subagent_manager.llm is agent.llm
            # Following the default is not a choice made for this session.
            assert not load_model_selection(agent)
            bound = agent.llm
            await agent.run("and again")
            assert agent.llm is bound

    async def test_the_model_chosen_for_the_session_comes_first(
        self, keyless, monkeypatch
    ):
        build, answers = keyless
        agent = build()
        chosen = ScriptedLLM(["chosen"])
        _write_model_config(None)
        monkeypatch.setattr(am, "load_model_selection", lambda _agent: "local/small")
        monkeypatch.setattr(am, "create_llm_from_profile_name", lambda _name: chosen)
        answers["error"] = ""
        async with agent:
            assert (await agent.run("hi")).text == "chosen"
        assert agent.llm is chosen


@pytest.mark.real_llm_provider
class TestProviderOfTheSessionIsGone:
    """The session keeps the model it chose, here also over a restart."""

    async def test_it_waits_for_the_provider_and_takes_no_other_model(self, tmp_path):
        url = "http://127.0.0.1:9/v1"
        acme = LLMBackend("acme", "openai", url)

        def build():
            return Agent(
                AgentConfig(name="a", agent_path=tmp_path),
                input_module=NoneInput(),
                output_module=NoneOutput(),
                strict=False,
            )

        _write_model_config("local/small")
        save_backend(acme)
        save_profile(LLMPreset("fast", "fast-1", "acme"))
        for name in ("local", "acme"):
            save_api_key(name, "k")
        store = types.SimpleNamespace(state={}, meta={})
        agent = build()
        agent.session_store = store
        agent.switch_model("acme/fast")
        delete_backend("acme")
        agent._bind_deferred_model()
        assert agent.llm.config.model == "fast-1"

        resumed = build()
        assert resumed.llm.config.model == "small-1"
        restore_selections(resumed, store)
        assert resumed.llm_identifier() == "acme/fast"
        resumed.session_store = store
        resumed._bind_deferred_model()
        with pytest.raises(RuntimeError, match="provider 'acme' .* is gone"):
            await resumed.llm.chat_complete([])

        save_backend(acme)
        save_api_key("acme", "k")
        resumed._bind_deferred_model()
        assert resumed.llm.config.model == "fast-1"
        assert resumed.controller.llm is resumed.llm


class TestBackgroundModel:
    """The model a plugin gets for work beside the agent."""

    @pytest.fixture
    def agent(self, monkeypatch):
        _write_model_config(None)
        built = []

        def build(selector):
            if selector in failing:
                raise ValueError("no key")
            built.append(selector)
            return ScriptedLLM([selector])

        failing = set()
        monkeypatch.setattr(am, "create_llm_from_profile_name", build)
        agent = _build_agent()
        agent.built, agent.failing = built, failing
        return agent

    def _use(self, agent, provider, preset, model="big", **selected):
        agent.llm._model_identity = ModelIdentity(
            provider=provider, preset=preset, model=model, selected_variations=selected
        )

    def test_the_small_model_of_the_provider(self, agent):
        self._use(agent, "anthropic", "claude-opus-5.6")
        found = agent.background_model()
        assert found.name == "anthropic/claude-haiku-5.5"
        assert (found.is_own, found.parallel) == (False, True)
        assert agent.built == [found.name] and found.llm is not agent.llm

    def test_an_unusable_small_model_falls_back_to_the_own_one(self, agent):
        self._use(agent, "anthropic", "claude-opus-5.6")
        agent.failing.add("anthropic/claude-haiku-5.5")
        found = agent.background_model()
        assert found.is_own is True
        assert found.name.startswith("anthropic/claude-opus-5.6")

    def test_the_own_small_model_thinks_as_little_as_it_can(self, agent):
        self._use(agent, "codex", "gpt-6-luna", reasoning="xhigh", speed="fast")
        found = agent.background_model()
        assert found.is_own is True
        preset = am.get_preset_definition("gpt-6-luna", "codex")
        least = am.least_reasoning(preset, {})["reasoning"]
        assert f"reasoning={least}" in found.name and "speed=fast" in found.name
        assert least != "xhigh"

    def test_a_local_model_is_not_asked_in_parallel(self, agent):
        self._use(agent, "local", "small")
        found = agent.background_model()
        assert (found.name, found.is_own, found.parallel) == (
            "local/small",
            True,
            False,
        )

    def test_the_model_the_user_chose_is_taken_or_refused_loudly(self, agent):
        self._use(agent, "anthropic", "claude-opus-5.6")
        found = agent.background_model("local/small")
        assert (found.name, found.is_own, found.parallel) == (
            "local/small",
            False,
            False,
        )
        agent.failing.add("openai/none")
        with pytest.raises(ValueError, match="no key"):
            agent.background_model("openai/none")

    def test_a_model_without_a_preset_is_forked_or_not_lent(self, agent):
        assert agent.background_model() is None

        sibling = object()
        agent.llm.fork = lambda: sibling
        found = agent.background_model()
        assert (found.llm, found.name, found.is_own) == (sibling, "prev", True)

    def test_an_agent_without_a_model_has_none(self, agent):
        agent.llm = am.DeferredLLMProvider("no model yet")
        assert agent.background_model() is None
