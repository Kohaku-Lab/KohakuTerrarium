"""Integration test for the ``llm/`` package — the deterministic surface.

This file is the canonical usage example of everything in ``llm/`` that
does NOT need a live network service: the profile / preset / backend
config system, ``api_keys`` storage, the native tool-schema builder, and
the multimodal ``Message`` / ``ContentPart`` types.

Live endpoint checks are excluded. The multimodal workflow also exercises
the real OpenAI SDK with in-memory HTTP and loopback WebSocket transports;
the remaining workflows exercise the abstraction surface that ``bootstrap/llm.py`` drives:

    resolve_controller_llm()  -> LLMProfile
    get_api_key()             -> str
    build_tool_schemas()      -> list[ToolSchema]
    Message / ContentPart     -> wire-format dicts

Each test method runs ONE complete workflow end-to-end. No granular
per-method probes, no shape asserts — every assertion pins an exact
resolved value, an exact schema, or an exact round-trip.

Why these collaborators are real:
  * ``LLMBackend`` / ``LLMPreset`` / ``LLMProfile`` — plain dataclasses.
  * The YAML preset store — redirected to ``tmp_path`` via
    ``KT_CONFIG_DIR``.
  * ``api_keys`` storage — same redirect, real file I/O.
  * The builtin preset catalogue — its package-scan + cache globals are
    reset so resolution is deterministic with no installed packages.
"""

import asyncio
import base64
import io
import json
import random
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import APIStatusError
from PIL import Image
from websockets import serve

from kohakuterrarium import Agent, Terrarium
from kohakuterrarium import tool as kt_tool
from kohakuterrarium.errors import (
    MediaReferenceError,
    ProviderMissingError,
    UnusableResponseError,
)
from kohakuterrarium.core.recovery.budget import apply_context_repair
from kohakuterrarium.core.config.types import AgentConfig, ToolConfigItem
from kohakuterrarium.core.controller.controller import Controller, ControllerConfig
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.bootstrap.llm import (
    _create_from_profile,
    create_llm_from_profile_name,
)
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.output import normalize_tool_result
from kohakuterrarium.llm.profiles import api_keys as ak
from kohakuterrarium.llm.media import artifacts as artifact_resolve
from kohakuterrarium.llm.profiles import backends as backends_mod
from kohakuterrarium.llm.presets import catalog as presets_mod
from kohakuterrarium.llm.profiles.backends import (
    _normalize_backend_type,
    legacy_provider_from_data,
    validate_backend_type,
)
from kohakuterrarium.llm.base import (
    BaseLLMProvider,
    ChatResponse,
    LLMConfig,
    NativeToolCall,
    ToolSchema,
)
from kohakuterrarium.llm.discovery.discovery import (
    DiscoveredModel,
    discover_models,
    suggested_presets,
)
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.grok.auth import GROK_CLI_BASE_URL, GrokToken, GrokTokens
from kohakuterrarium.llm.grok.image_gen import GrokImageClient
from kohakuterrarium.llm.grok.media import GrokMediaClient
from kohakuterrarium.llm.pictures import draw as drawing
from kohakuterrarium.llm.message import (
    AssistantMessage,
    FilePart,
    ImagePart,
    Message,
    SystemMessage,
    TextPart,
    ToolMessage,
    UserMessage,
    create_message,
    dicts_to_messages,
    make_multimodal_content,
    messages_to_dicts,
)
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.llm.presets.catalog import iter_all_presets, resolve_alias
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.llm.profiles.resolve import (
    delete_profile,
    get_api_key,
    get_preset,
    get_profile,
    list_all,
    load_profiles,
    profile_to_identifier,
    resolve_controller_llm,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from kohakuterrarium.core.tools.schemas import (
    build_provider_native_tools,
    build_tool_schemas,
)
from kohakuterrarium.llm.profiles.variations import (
    apply_patch_map,
    apply_variation_groups,
    deep_merge_dicts,
    normalize_variation_selections,
    parse_variation_selector,
)
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.llm.stream.segments import KT_ASSISTANT_SEGMENTS
from kohakuterrarium.session.store import SessionStore
from tests.helpers.models.anthropic_stream import ANSWER as ANTHROPIC_ANSWER
from tests.helpers.models.anthropic_stream import anthropic_provider
from tests.helpers.models.chat_answers import TOOL_CALL, chat_provider
from tests.helpers.models.parallel_tool_stream import (
    RECORDED_CALLS,
    parallel_tool_provider,
)
from tests.helpers.models.reasoning_stream import (
    ANSWER,
    REASONING_PIECES,
    dual_form_provider,
    reasoning_segments,
)

pytestmark = [pytest.mark.timeout(60), pytest.mark.real_llm_provider]


# ---------------------------------------------------------------------------
# Fixtures — redirect every llm/ config file to a per-test tmp dir.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def isolated_llm_store(tmp_path, monkeypatch):
    """Isolate ``llm_profiles.yaml`` + ``api_keys.yaml`` via ``KT_CONFIG_DIR``.

    Both ``llm/profiles/backends.py`` and ``llm/profiles/api_keys.py`` resolve their file
    paths through ``utils.config_dir.config_dir`` — ``KT_CONFIG_DIR``
    is the single isolation seam (and keeps the suite from writing the
    operator's real ``~/.kohakuterrarium/``).  Tests that write the
    store directly use ``_profiles_path()`` / ``_keys_path()`` so they
    target the same resolved path the code reads.

    The builtin-preset catalogue caches its merged result and a
    "package scan done" flag in module globals; both are reset around
    the test and ``list_packages`` is stubbed empty so the builtin set
    is the only preset source. ``CodexTokens.load`` is stubbed to
    ``None`` so codex availability stays deterministic.
    """
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    monkeypatch.setattr(presets_mod, "list_packages", lambda: [])
    monkeypatch.setattr(CodexTokens, "load", classmethod(lambda cls, path=None: None))

    for env in ak.PROVIDER_KEY_MAP.values():
        monkeypatch.delenv(env, raising=False)
    ak.clear_api_key_resolver()

    yield

    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None


# ---------------------------------------------------------------------------
# A real tool, used to drive the native tool-schema builder.
# ---------------------------------------------------------------------------


class _TranslateTool(BaseTool):
    """A real ``BaseTool`` with no builtin-schema entry.

    Because ``translate`` is not in ``llm/tools/schemas.py:_BUILTIN_SCHEMAS``,
    ``build_tool_schemas`` falls through to the tool's own
    ``get_parameters_schema()`` — the path custom / package tools take.
    """

    @property
    def tool_name(self) -> str:
        return "translate"

    @property
    def description(self) -> str:
        return "Translate text between two languages."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to translate"},
                "target_lang": {
                    "type": "string",
                    "description": "Target language code",
                },
            },
            "required": ["text", "target_lang"],
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        return ToolResult(output="translated", exit_code=0)


class _NoSchemaTool(BaseTool):
    """A tool that does NOT override ``get_parameters_schema`` — the
    schema builder must fall through to its generic single-``content``
    fallback schema."""

    @property
    def tool_name(self) -> str:
        return "noschema"

    @property
    def description(self) -> str:
        return "A tool with no declared parameter schema."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        # Return an empty dict so the builder treats it as "no schema"
        # and uses the generic fallback.
        return {}

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        return ToolResult(output="ok", exit_code=0)


class _ProviderNativeTool(BaseTool):
    """A provider-native tool — ``build_tool_schemas`` must SKIP it (it
    is not a callable function), and ``build_provider_native_tools``
    must collect it for the provider to translate."""

    is_provider_native = True

    @property
    def tool_name(self) -> str:
        return "image_gen"

    @property
    def description(self) -> str:
        return "Generate an image (provider-native)."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        return ToolResult(output="image", exit_code=0)


class _BrokenSchemaTool(BaseTool):
    """A tool whose ``get_parameters_schema`` RAISES — ``build_tool_schemas``
    must swallow the error (log a warning) and fall through to the
    generic single-``content`` fallback rather than crashing the whole
    schema build."""

    @property
    def tool_name(self) -> str:
        return "brokenschema"

    @property
    def description(self) -> str:
        return "A tool whose schema accessor raises."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict[str, Any]:
        raise RuntimeError("schema accessor blew up")

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        return ToolResult(output="ok", exit_code=0)


class _MinimalProvider(BaseLLMProvider):
    """A real ``BaseLLMProvider`` subclass — the smallest thing that
    satisfies the streaming + completion contract. Used to drive the
    deterministic ``llm/base.py`` surface (``_normalize_messages``,
    ``chat`` / ``chat_complete`` delegation, ``with_model``, the
    emergency-drop callback plumbing, the ``last_*`` properties)
    without a live network client.

    ``_stream_chat`` echoes a deterministic chunk per message; the
    completion path returns a fixed ``ChatResponse``. Real provider
    subclasses do exactly this, just talking to a network endpoint
    instead of returning constants.
    """

    provider_name = "minimal"
    provider_native_tools = frozenset({"image_gen"})

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        # Surface what the base class normalized for us — proves
        # _normalize_messages ran and `chat` delegated here.
        yield f"streamed:{len(messages)}"
        if tools:
            yield f"|tools:{len(tools)}"

    async def _complete_chat(self, messages, **kwargs):
        return ChatResponse(
            content=f"completed:{len(messages)}",
            finish_reason="stop",
            usage={"total_tokens": 7},
            model=self.config.model,
        )


class TestLlmIntegration:
    """Each method is one complete, self-contained ``llm/`` workflow."""

    def test_define_save_reload_resolve_profile_workflow(self):
        """The full config lifecycle ``bootstrap/llm.py`` sits on top of.

        Define a custom backend + a preset that binds to it -> persist
        both to the real YAML store -> reload from disk and assert the
        backend/preset survived byte-exact -> resolve the preset by name
        the way ``create_llm_provider`` does (``resolve_controller_llm``)
        and assert every field of the resulting ``LLMProfile`` -> apply
        an inline controller override and assert the merge -> set the
        preset as the default model and assert no-args resolution finds
        it.
        """
        # Set a key, discover a new model, then save and resolve it offline.
        ak.save_api_key("deepseek", "test-discovery-key")

        def catalog(request):
            assert str(request.url) == "https://api.deepseek.com/models"
            assert request.headers["Authorization"] == "Bearer test-discovery-key"
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "deepseek-new",
                            "context_window": 64000,
                            "effort": {"supported_levels": ["high"]},
                        }
                    ]
                },
            )

        (found,) = asyncio.run(
            discover_models("deepseek", transport=httpx.MockTransport(catalog))
        )
        assert get_profile("deepseek-new", "deepseek") is None
        (draft,) = suggested_presets("deepseek", [found])
        assert draft["context_window"] == 64000
        save_profile_record(**draft)
        selected = resolve_controller_llm({}, "deepseek/deepseek-new@reasoning=high")
        assert (selected.model, selected.max_context) == ("deepseek-new", 64000)
        assert selected.extra_body == {"reasoning_effort": "high"}
        # Context is a number the user picks, recorded in the identifier and
        # re-resolved from it; context_window stays informational.
        wide = resolve_controller_llm(
            {"variation_selections": {"context": "96000"}},
            "deepseek/deepseek-new@reasoning=high",
        )
        assert (wide.max_context, wide.context_window) == (96000, 64000)
        ident = profile_to_identifier(wide)
        assert ident == "deepseek/deepseek-new@context=96k,reasoning=high"
        assert resolve_controller_llm({}, ident).max_context == 96000
        # Re-saving through the editor without the field keeps the window.
        save_profile_record(**{**draft, "max_context": 32000, "context_window": None})
        again = resolve_controller_llm({}, "deepseek/deepseek-new")
        assert (again.max_context, again.context_window) == (32000, 64000)
        # A newer model of a known family inherits its sibling's groups.
        (sibling_draft,) = suggested_presets(
            "codex",
            [DiscoveredModel("gpt-6.8-terra", reasoning_levels=("high", "xhigh"))],
        )
        # The nearest shipped Astra (6.2) defaults to xhigh, a reported
        # level, so the default survives the trim.
        assert sibling_draft["reasoning_effort"] == "xhigh"
        assert list(sibling_draft["variation_groups"]["reasoning"]) == ["high", "xhigh"]
        assert sibling_draft["max_context"] == 1_000_000
        assert delete_profile("deepseek-new", provider="deepseek")
        ak.save_api_key("deepseek", "")

    def test_custom_endpoint_registry_backfill_workflow(self):
        """An ID-only custom endpoint gets models.dev facts, end to end.

        Discover through a relay that lists bare IDs -> the models.dev
        registry fills context, output and reasoning -> the suggested preset
        carries them -> saving and resolving ``@reasoning=high`` works, and a
        smaller ``context=`` selection still wins over the vendor ceiling.
        """
        save_backend(
            LLMBackend(
                name="relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
                api_key_env="RELAY_KEY",
            )
        )
        ak.save_api_key("relay", "relay-secret")

        def endpoint(request):
            assert str(request.url) == "https://relay.example/v1/models"
            assert request.headers["Authorization"] == "Bearer relay-secret"
            return httpx.Response(200, json={"data": [{"id": "gpt-oss-9"}]})

        def registry(request):
            assert str(request.url) == "https://models.dev/api.json"
            assert "authorization" not in request.headers
            return httpx.Response(
                200,
                json={
                    "openai": {
                        "models": {
                            "gpt-oss-9": {
                                "limit": {
                                    "context": 922000,
                                    "output": 128000,
                                },
                                "modalities": {
                                    "input": ["text", "image"],
                                    "output": ["text"],
                                },
                                "reasoning": True,
                                "reasoning_options": [
                                    {"type": "effort", "values": ["low", "high"]}
                                ],
                            }
                        }
                    }
                },
            )

        (found,) = asyncio.run(
            discover_models(
                "relay",
                transport=httpx.MockTransport(endpoint),
                registry_transport=httpx.MockTransport(registry),
            )
        )
        assert found.max_context == 922000
        (draft,) = suggested_presets("relay", [found])
        assert draft["context_window"] == 922000
        assert draft["max_output"] == 128000  # from the registry
        assert list(draft["variation_groups"]["reasoning"]) == ["low", "high"]
        save_profile_record(**draft)

        selected = resolve_controller_llm({}, "relay/gpt-oss-9@reasoning=high")
        assert (selected.model, selected.extra_body) == (
            "gpt-oss-9",
            {"reasoning": {"effort": "high"}},
        )

        # The vendor ceiling is only a default: the user may pick 200k.
        smaller = resolve_controller_llm(
            {"variation_selections": {"context": "200000"}},
            "relay/gpt-oss-9@reasoning=high",
        )
        assert (smaller.max_context, smaller.context_window) == (200000, 922000)
        ident = profile_to_identifier(smaller)
        assert ident == "relay/gpt-oss-9@context=200k,reasoning=high"
        assert delete_profile("gpt-oss-9", provider="relay")
        ak.save_api_key("relay", "")

    def test_codex_catalog_discovery_creates_a_persistent_level_preset(self):
        """A catalog-discovered 6.4 Astra saves and resolves @persistent.

        The catalog's own default (low) and its persistent level — which no
        shipped sibling has — survive into the saved preset.
        """
        (found,) = suggested_presets(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.4-astra",
                    # The discovery layer turns the catalog's 872k
                    # max_context_window into the 1M total window.
                    max_context=1_000_000,
                    reasoning_levels=(
                        "low",
                        "medium",
                        "high",
                        "xhigh",
                        "max",
                        "ultra",
                        "persistent",
                    ),
                    default_reasoning_level="low",
                )
            ],
        )
        assert found["reasoning_effort"] == "low"
        assert found["context_window"] == 1_000_000
        assert found["variation_groups"]["reasoning"]["persistent"] == {
            "reasoning_effort": "persistent"
        }
        save_profile_record(**found)

        selected = resolve_controller_llm(
            {}, "codex/gpt-6.4-astra@reasoning=persistent"
        )
        assert selected.reasoning_effort == "persistent"
        assert (selected.max_context, selected.max_output) == (1_000_000, 128000)
        assert selected.extra_body == {"websocket_mode": True}
        assert delete_profile("gpt-6.4-astra", provider="codex")

        # 1. Define a custom OpenAI-compatible backend + a preset on it.
        backend = LLMBackend(
            name="acme",
            backend_type="openai",
            base_url="https://acme.example/v1",
            api_key_env="ACME_API_KEY",
            provider_native_tools=["image_gen"],
            api_dialect="anthropic",
        )
        preset = LLMPreset(
            name="acme-fast",
            model="acme-model-1",
            provider="acme",
            max_context=128000,
            max_output=8192,
            temperature=0.3,
            reasoning_effort="high",
            extra_body={"foo": {"bar": 1}},
            api_dialect="generic",
        )

        # 2. Persist to the real YAML store on disk.
        save_backend(backend)
        save_profile(preset)

        codex = {"backend_type": "codex", "provider_name": "codex"}
        save_backend(LLMBackend.from_dict("team-codex", codex))
        save_profile(LLMPreset("draw", "gpt-6-sol", "team-codex"))
        assert get_profile("team-codex/draw").backend_native_tools == ["image_gen"]
        assert backends_mod.load_yaml_store()["backends"]["team-codex"] == codex
        save_backend(
            LLMBackend.from_dict("team-codex", {**codex, "provider_native_tools": []})
        )
        save_profile(preset)
        assert get_profile("team-codex/draw").backend_native_tools == []
        assert (
            backends_mod.load_yaml_store()["backends"]["team-codex"][
                "provider_native_tools"
            ]
            == []
        )
        delete_profile("draw", provider="team-codex")
        delete_backend("team-codex")

        # 3. Reload from disk — backend round-trips byte-exact.
        reloaded_backends = backends_mod.load_backends()
        assert "acme" in reloaded_backends
        rb = reloaded_backends["acme"]
        assert rb.backend_type == "openai"
        assert rb.base_url == "https://acme.example/v1"
        assert rb.api_key_env == "ACME_API_KEY"
        # User backends default provider_name to their own name.
        assert rb.provider_name == "acme"
        assert rb.provider_native_tools == ["image_gen"]
        assert rb.api_dialect == "anthropic"

        # ...and the preset resolves into a profile keyed by (provider, name).
        profiles = load_profiles()
        assert ("acme", "acme-fast") in profiles
        rp = profiles[("acme", "acme-fast")]
        assert rp.model == "acme-model-1"
        assert rp.provider == "acme"
        assert rp.backend_type == "openai"
        assert rp.base_url == "https://acme.example/v1"
        assert rp.api_key_env == "ACME_API_KEY"
        assert rp.max_context == 128000
        assert rp.max_output == 8192
        assert rp.temperature == 0.3
        assert rp.reasoning_effort == "high"
        assert rp.extra_body == {"foo": {"bar": 1}}
        # The backend's native-tool opt-in is carried onto the profile so
        # bootstrap/llm.py can stamp it on the provider instance.
        assert rp.backend_native_tools == ["image_gen"]
        assert rp.backend_provider_name == "acme"
        assert rp.backend_api_dialect == "anthropic"
        assert rp.api_dialect == "generic"
        assert rp.selected_api_dialect == "generic"

        # 4. Resolve by name exactly how bootstrap/llm.py does: it builds a
        #    controller-config dict and calls resolve_controller_llm.
        controller_data = {"llm": "acme/acme-fast"}
        resolved = resolve_controller_llm(controller_data, llm=None)
        assert resolved is not None
        assert resolved.name == "acme-fast"
        assert resolved.model == "acme-model-1"
        assert resolved.provider == "acme"
        assert resolved.backend_type == "openai"
        assert resolved.base_url == "https://acme.example/v1"
        assert resolved.temperature == 0.3
        # Canonical selector string round-trips back into resolution input.
        assert profile_to_identifier(resolved) == "acme/acme-fast"

        # 5. Inline controller overrides win over the preset's stored
        #    values — the backward-compat merge in resolve_controller_llm.
        overridden = resolve_controller_llm(
            {
                "llm": "acme/acme-fast",
                "temperature": 0.9,
                "max_tokens": 4096,
                "reasoning_effort": "low",
                "extra_body": {"foo": {"baz": 2}},
            }
        )
        assert overridden is not None
        assert overridden.temperature == 0.9
        assert overridden.max_output == 4096  # max_tokens maps to max_output
        # An OpenAI endpoint is never sent it, so the preset's own word stays.
        assert overridden.reasoning_effort == "high"
        # extra_body is deep-merged, not replaced.
        assert overridden.extra_body == {"foo": {"bar": 1, "baz": 2}}
        # The stored preset is untouched by the override path.
        assert load_profiles()[("acme", "acme-fast")].temperature == 0.3

        # 6. Make it the default and resolve with an empty controller config
        #    — the no-llm-configured path bootstrap/llm.py also exercises.
        set_default_model("acme/acme-fast")
        default_resolved = resolve_controller_llm({})
        assert default_resolved is not None
        assert default_resolved.name == "acme-fast"
        assert default_resolved.provider == "acme"

        # A name that does not exist resolves to None (bootstrap then falls
        # back to inline config / raises).
        assert resolve_controller_llm({"llm": "acme/does-not-exist"}) is None

        # 7. ``get_profile`` / ``get_preset`` are the lookup-by-name
        #    entrypoints the ``/model`` command + web pickers call.
        fetched = get_profile("acme-fast", provider="acme")
        assert fetched is not None and fetched.model == "acme-model-1"
        assert get_preset("acme/acme-fast") is not None
        assert get_profile("acme-fast", provider="nope") is None

        # 8. Resolve by raw ``model:`` id — the legacy controller-config
        #    shape ``_find_profile_by_model`` handles. The acme preset's
        #    model is unique so a bare ``model`` resolves it unambiguously.
        by_model = resolve_controller_llm({"model": "acme-model-1"})
        assert by_model is not None
        assert by_model.name == "acme-fast"

        # 9. Two presets sharing a bare name under DIFFERENT providers:
        #    a bare-name lookup is ambiguous and raises; a qualified
        #    ``provider/name`` lookup is exact.
        save_backend(
            LLMBackend(name="acme2", backend_type="openai", base_url="https://a2/v1")
        )
        save_profile(LLMPreset(name="acme-fast", model="acme2-model", provider="acme2"))
        with pytest.raises(ValueError, match="exists under multiple providers"):
            resolve_controller_llm({"llm": "acme-fast"})
        # Qualified lookups stay unambiguous.
        assert resolve_controller_llm({"llm": "acme/acme-fast"}).model == (
            "acme-model-1"
        )
        assert resolve_controller_llm({"llm": "acme2/acme-fast"}).model == (
            "acme2-model"
        )

        # 10. ``list_all`` enumerates every user + builtin preset; both
        #     acme presets must appear, keyed by (provider, name).
        listed = list_all()
        acme_entries = {
            (e["provider"], e["name"])
            for e in listed
            if e["provider"] in ("acme", "acme2")
        }
        assert acme_entries == {("acme", "acme-fast"), ("acme2", "acme-fast")}
        ak.save_api_key("acme", "catalog-key")
        assert next(e for e in list_all() if e["provider"] == "acme")["available"]
        ak.save_api_key("acme", "")
        assert not next(e for e in list_all() if e["provider"] == "acme")["available"]

        # 11. A built-in provider stays. One of the user's goes, and its preset
        #     waits for a provider of that name.
        with pytest.raises(ValueError, match="built-in provider"):
            delete_backend("openai")
        assert delete_backend("acme2").kept_presets == ("acme2/acme-fast",)
        assert "acme2" not in backends_mod.load_backends()
        [waiting] = [e for e in list_all() if e["provider"] == "acme2"]
        assert waiting["provider_missing"] and not waiting["available"]
        with pytest.raises(ProviderMissingError, match="'acme2'"):
            create_llm_from_profile_name("acme2/acme-fast")
        # The bare name means the preset that works.
        assert resolve_controller_llm({"llm": "acme-fast"}).provider == "acme"
        save_backend(LLMBackend("acme2", "openai", "https://a2/v1"))
        assert get_profile("acme2/acme-fast").base_url == "https://a2/v1"
        # With its presets nothing of it is left, and nothing names it.
        set_default_model("acme2/acme-fast")
        deleted = delete_backend("acme2", presets=True)
        assert deleted.presets == ("acme2/acme-fast",)
        assert [use.kind for use in deleted.without_model] == ["default"]
        assert "default_model" not in backends_mod.load_yaml_store()
        assert not any(e["provider"] == "acme2" for e in list_all())
        # A bare-name delete with the name now unique under one provider.
        assert delete_profile("acme-fast") is True
        assert ("acme", "acme-fast") not in load_profiles()
        # Deleting something already gone -> False (not an error).
        assert delete_profile("acme-fast", provider="acme") is False
        assert delete_backend("never-existed") is None

        # 12. The dataclass round-trips ``bootstrap`` relies on:
        #     LLMProfile.to_dict / from_dict must be byte-stable, and a
        #     legacy ``provider`` value that is really a backend_type
        #     (``anthropic``) is migrated into ``backend_type`` on load.
        profile = LLMProfile(
            name="rt",
            model="rt-model",
            provider="acme",
            backend_type="openai",
            temperature=0.5,
            reasoning_effort="high",
            extra_body={"k": 1},
            backend_native_tools=["image_gen"],
        )
        rt = LLMProfile.from_dict("rt", profile.to_dict())
        assert rt.to_dict() == profile.to_dict()
        legacy_profile = LLMProfile.from_dict(
            "legacy", {"model": "m", "provider": "anthropic"}
        )
        assert legacy_profile.backend_type == "anthropic"
        assert legacy_profile.provider == ""
        # A non-list ``backend_native_tools`` is coerced to an empty list.
        coerced = LLMProfile.from_dict(
            "c", {"model": "m", "backend_native_tools": "not-a-list"}
        )
        assert coerced.backend_native_tools == []
        # LLMPreset round-trip preserves variation_groups.
        vp = LLMPreset(
            name="vp",
            model="vp-model",
            provider="acme",
            variation_groups={"speed": {"fast": {"temperature": 0.1}}},
        )
        vp_rt = LLMPreset.from_dict("vp", vp.to_dict())
        assert vp_rt.variation_groups == {"speed": {"fast": {"temperature": 0.1}}}
        # LLMBackend.from_dict coerces a non-list provider_native_tools.
        bd = LLMBackend.from_dict(
            "bd", {"backend_type": "openai", "provider_native_tools": "x"}
        )
        assert bd.provider_native_tools == []

        # 13. ``llm/variations`` — the variation-selector machinery
        #     ``resolve_controller_llm`` applies when a preset declares
        #     ``variation_groups``. Save a preset with two groups, then
        #     resolve it with a ``provider/name@group=option`` selector
        #     and assert the patch landed on the resolved profile.
        save_backend(
            LLMBackend(name="varb", backend_type="openai", base_url="https://v/v1")
        )
        save_profile(
            LLMPreset(
                name="varp",
                model="var-model",
                provider="varb",
                temperature=0.5,
                max_output=1000,
                variation_groups={
                    "speed": {
                        "fast": {"temperature": 0.1, "max_output": 256},
                        "slow": {"temperature": 0.9},
                    },
                    "effort": {"hi": {"reasoning_effort": "high"}},
                },
            )
        )
        # No selector -> the preset's stored base values.
        plain_var = resolve_controller_llm({"llm": "varb/varp"})
        assert plain_var.temperature == 0.5
        assert plain_var.max_output == 1000
        assert plain_var.selected_variations == {}
        # ``@speed=fast`` -> the fast option's patch map is applied.
        fast_var = resolve_controller_llm({"llm": "varb/varp@speed=fast"})
        assert fast_var.temperature == 0.1
        assert fast_var.max_output == 256
        assert fast_var.selected_variations == {"speed": "fast"}
        # The canonical identifier round-trips the selection back.
        assert profile_to_identifier(fast_var) == "varb/varp@speed=fast"
        # Two groups at once -> both patches applied; order-independent.
        both_var = resolve_controller_llm({"llm": "varb/varp@speed=slow,effort=hi"})
        assert both_var.temperature == 0.9
        assert both_var.reasoning_effort == "high"
        assert both_var.selected_variations == {"speed": "slow", "effort": "hi"}
        # The single-token shorthand ``@fast`` resolves against the one
        # group that owns a ``fast`` option.
        shorthand_var = resolve_controller_llm({"llm": "varb/varp@fast"})
        assert shorthand_var.temperature == 0.1
        # An unknown group / option is a hard ValueError naming the preset.
        with pytest.raises(ValueError, match="Unknown variation group"):
            resolve_controller_llm({"llm": "varb/varp@nosuch=x"})
        with pytest.raises(ValueError, match="Unknown variation option"):
            resolve_controller_llm({"llm": "varb/varp@speed=warp"})
        # The stored preset is untouched by any selector resolution.
        assert load_profiles()[("varb", "varp")].temperature == 0.5
        delete_profile("varp", provider="varb")
        delete_backend("varb")

        # 14. The pure ``variations`` helpers, exercised directly — the
        #     parsing / patch / merge units ``_resolve_preset`` sits on.
        # parse_variation_selector splits name + selections.
        assert parse_variation_selector("p/n") == ("p/n", {})
        assert parse_variation_selector("p/n@g=o,h=p") == (
            "p/n",
            {"g": "o", "h": "p"},
        )
        # A bare ``@token`` is stored under the internal shorthand key.
        base, sel = parse_variation_selector("p@token")
        assert base == "p" and len(sel) == 1
        # Malformed selectors raise with explicit messages.
        with pytest.raises(ValueError, match="missing a preset"):
            parse_variation_selector("@g=o")
        with pytest.raises(ValueError, match="is empty"):
            parse_variation_selector("p@")
        with pytest.raises(ValueError, match="Invalid empty variation"):
            parse_variation_selector("p@g=o,")
        with pytest.raises(ValueError, match="only specify one option"):
            parse_variation_selector("p@one,two")
        # apply_patch_map: dotted paths land; a disallowed root is rejected.
        patched = apply_patch_map(
            {"temperature": 0.5}, {"temperature": 0.2, "extra_body.foo": 1}
        )
        assert patched == {"temperature": 0.2, "extra_body": {"foo": 1}}
        with pytest.raises(ValueError, match="Unsupported variation patch target"):
            apply_patch_map({}, {"forbidden_root": 1})
        # apply_variation_groups: two selections writing the SAME dotted
        # path is a conflict, not last-writer-wins.
        groups = {
            "a": {"x": {"temperature": 0.1}},
            "b": {"y": {"temperature": 0.9}},
        }
        with pytest.raises(ValueError, match="conflict on 'temperature'"):
            apply_variation_groups({}, groups, {"a": "x", "b": "y"})
        # normalize_variation_selections: an ambiguous shorthand (matches
        # two groups) demands disambiguation.
        ambig_preset = LLMPreset(
            name="amb",
            model="m",
            provider="p",
            variation_groups={
                "g1": {"shared": {"temperature": 0.1}},
                "g2": {"shared": {"temperature": 0.2}},
            },
        )
        with pytest.raises(ValueError, match="Ambiguous variation option"):
            normalize_variation_selections({"__option__": "shared"}, ambig_preset)
        # deep_merge_dicts recurses into nested dicts, replaces scalars.
        assert deep_merge_dicts(
            {"a": {"b": 1, "c": 2}, "d": 9}, {"a": {"c": 3, "e": 4}}
        ) == {"a": {"b": 1, "c": 3, "e": 4}, "d": 9}

    def test_legacy_profiles_only_file_and_builtin_resolution_workflow(
        self, monkeypatch
    ):
        """Read a pre-2026-05 ``profiles:``-only file, then a builtin.

        The legacy YAML shape stored user presets under a flat
        ``profiles:`` key with NO ``presets:`` key at all. ``load_presets``
        must still find them via its legacy-merge fallback. Then resolve
        a built-in preset (``codex/gpt-6-sol``) the way ``kt model`` /
        live-switching does, asserting the backend_type carried from the
        built-in ``codex`` backend.
        """
        # 1. Hand-write a legacy file: a ``profiles:`` block, no ``presets:``.
        backends_mod.save_yaml_store(
            {
                "version": 2,
                "profiles": {
                    "old-or": {
                        "model": "anthropic/claude-legacy",
                        "provider": "openrouter",
                        "max_context": 200000,
                        "max_output": 16384,
                    }
                },
            }
        )

        # 2. The legacy preset is recovered keyed by (provider, name).
        profiles = load_profiles()
        assert ("openrouter", "old-or") in profiles
        legacy = profiles[("openrouter", "old-or")]
        assert legacy.model == "anthropic/claude-legacy"
        assert legacy.provider == "openrouter"
        # openrouter is a built-in backend — its transport is carried in.
        assert legacy.backend_type == "openai"
        assert legacy.base_url == "https://openrouter.ai/api/v1"
        assert legacy.api_key_env == "OPENROUTER_API_KEY"
        assert legacy.max_context == 200000

        # 3. Resolve it by name through the same entrypoint bootstrap uses.
        resolved_legacy = resolve_controller_llm({"llm": "openrouter/old-or"})
        assert resolved_legacy is not None
        assert resolved_legacy.model == "anthropic/claude-legacy"

        # 4. A built-in preset resolves with the built-in backend's
        #    transport metadata — codex's bespoke backend_type.
        codex_profile = resolve_controller_llm({}, llm="codex/gpt-6-sol")
        assert codex_profile is not None
        assert codex_profile.name == "gpt-6-sol"
        assert codex_profile.provider == "codex"
        assert codex_profile.backend_type == "codex"
        # bootstrap/llm.py branches on backend_type == "codex" -> CodexOAuthProvider.

        for model in ("gpt-6.2-sol", "gpt-6-sol", "gpt-6-luna"):
            profile = resolve_controller_llm({}, llm=f"codex/{model}")
            assert profile.model == model
            assert profile.max_context == 1_000_000
            selected = resolve_controller_llm(
                {}, llm=f"codex/{model}@reasoning=max,context=1m,speed=fast"
            )
            provider = _create_from_profile(selected)
            assert isinstance(provider, CodexOAuthProvider)
            assert provider.model == model
            assert provider.reasoning_effort == "max"
            assert provider.service_tier == "priority"
            assert provider._websocket_mode is True
            assert selected.max_context == 1000000
            entry = next(
                e for e in list_all() if e["provider"] == "codex" and e["name"] == model
            )
            assert entry["model"] == model
        # ``ultra`` is a retired Codex client mode: a saved selection means max.
        retired = resolve_controller_llm({}, llm="codex/gpt-6-luna@reasoning=ultra")
        assert retired.reasoning_effort == "max"
        # A level that the model lacks is its nearest; any other word is refused.
        least = resolve_controller_llm({}, llm="codex/gpt-6.1-sol@reasoning=none")
        assert least.reasoning_effort == "low"
        with pytest.raises(ValueError, match="sometimes"):
            resolve_controller_llm({}, llm="codex/gpt-6.1-sol@reasoning=sometimes")
        # A model that is gone runs as its successor, down to the request.
        renamed = resolve_controller_llm({"llm": "codex/gpt-5.4@reasoning=high"})
        moved = _create_from_profile(renamed)
        assert (moved.model, moved.reasoning_effort) == ("gpt-6.2-sol", "high")

        daybreak_profile = resolve_controller_llm({}, llm="gpt-daybreak-blue-latest")
        assert daybreak_profile is not None
        assert daybreak_profile.name == "gpt-daybreak-blue-latest"
        assert daybreak_profile.model == "gpt-daybreak-blue-latest"
        assert daybreak_profile.provider == "codex"
        assert daybreak_profile.backend_type == "codex"
        assert daybreak_profile.max_context == 1_000_000
        assert daybreak_profile.max_output == 128_000
        assert daybreak_profile.reasoning_effort == "medium"
        daybreak_provider = _create_from_profile(daybreak_profile)
        assert isinstance(daybreak_provider, CodexOAuthProvider)
        assert daybreak_provider.model == "gpt-daybreak-blue-latest"
        assert daybreak_provider.reasoning_effort == "medium"
        assert daybreak_provider._websocket_mode is False

        # 5. A built-in anthropic preset resolves to the anthropic backend.
        claude_profile = resolve_controller_llm({}, llm="anthropic/claude-opus-4.7")
        assert claude_profile is not None
        assert claude_profile.backend_type == "anthropic"
        assert claude_profile.base_url == "https://api.anthropic.com"
        assert claude_profile.model == "claude-opus-4-7"

        # 6. backend_type normalization + validation — the exact rules
        #    ``save_backend`` enforces on every write.
        assert _normalize_backend_type("codex-oauth") == "codex"  # legacy alias
        assert _normalize_backend_type("") == "openai"  # empty -> safe default
        assert _normalize_backend_type("anthropic") == "anthropic"
        assert validate_backend_type("codex-oauth") == "codex"
        with pytest.raises(ValueError, match="Unsupported backend_type"):
            validate_backend_type("telepathy")

        # 7. ``legacy_provider_from_data`` — the best-effort inference
        #    that lets pre-2026-04 inline preset shapes still resolve.
        assert (
            legacy_provider_from_data({"base_url": "https://openrouter.ai/api/v1"})
            == "openrouter"
        )
        assert (
            legacy_provider_from_data({"base_url": "https://api.anthropic.com"})
            == "anthropic"
        )
        assert (
            legacy_provider_from_data(
                {"base_url": "https://generativelanguage.googleapis.com/x"}
            )
            == "gemini"
        )
        assert (
            legacy_provider_from_data({"base_url": "https://api.openai.com/v1"})
            == "openai"
        )
        assert (
            legacy_provider_from_data({"base_url": "https://api.kimi.com/coding/"})
            == "kimi-code"
        )
        assert (
            legacy_provider_from_data(
                {
                    "provider": "anthropic",
                    "base_url": "https://api.kimi.com/coding/",
                }
            )
            == "kimi-code"
        )
        assert (
            legacy_provider_from_data(
                {"base_url": "https://open.bigmodel.cn/api/anthropic"}
            )
            == "glm-coding"
        )
        assert (
            legacy_provider_from_data(
                {
                    "provider": "anthropic",
                    "base_url": "https://open.bigmodel.cn/api/anthropic",
                }
            )
            == "glm-coding"
        )
        assert legacy_provider_from_data({"provider": "codex-oauth"}) == "codex"
        # An explicit non-backend-type provider value passes straight
        # through.
        assert legacy_provider_from_data({"provider": "my-custom"}) == "my-custom"
        # api_key_env inference when no base_url hints at the provider.
        assert legacy_provider_from_data({"api_key_env": "MIMO_API_KEY"}) == "mimo"
        assert (
            legacy_provider_from_data({"api_key_env": "KIMI_CODE_API_KEY"})
            == "kimi-code"
        )
        assert (
            legacy_provider_from_data({"api_key_env": "GLM_CODING_API_KEY"})
            == "glm-coding"
        )
        # Nothing identifiable -> empty string.
        assert legacy_provider_from_data({}) == ""

        # 8. A corrupt YAML store -> load returns ``{}`` (warns, no
        #    crash), so a damaged file degrades to "no user presets"
        #    rather than taking the process down.
        backends_mod._profiles_path().write_text(
            "this: is: not: valid: yaml: [", encoding="utf-8"
        )
        damaged = backends_mod._profiles_path().read_bytes()
        assert backends_mod.load_yaml_store() == {}
        assert load_profiles() == {}
        with pytest.raises(ValueError, match="Cannot read llm_profiles.yaml"):
            list_all()
        with pytest.raises(ValueError, match="Cannot read llm_profiles.yaml"):
            save_profile(LLMPreset(name="new", model="gpt-new", provider="openai"))
        assert backends_mod._profiles_path().read_bytes() == damaged

        # 9. A NESTED-shape presets file (the current write format) is
        #    read back by ``load_presets`` directly — both layouts are
        #    accepted on read.
        backends_mod.save_yaml_store(
            {
                "version": 3,
                "presets": {
                    "openai": {
                        "nested-one": {"model": "gpt-nested", "max_context": 4096}
                    }
                },
            }
        )
        nested_profiles = load_profiles()
        assert ("openai", "nested-one") in nested_profiles
        assert nested_profiles[("openai", "nested-one")].model == "gpt-nested"

        # 10. ``iter_all_presets`` + ``resolve_alias`` — the catalogue
        #     iteration + alias lookup ``kt model`` drives.
        all_presets = iter_all_presets()
        assert any(
            provider == "codex" and name == "gpt-6-sol"
            for provider, name, _ in all_presets
        )
        # A known alias maps to its (provider, canonical) pair...
        aliased = resolve_alias("gpt-5.4-api")
        assert aliased == ("openai", "gpt-5.4")
        # ...and a non-alias name resolves to None (treat as canonical).
        assert resolve_alias("definitely-not-an-alias") is None

        # 11. Package-declared ``llm_presets`` — ``preset_packages.merge_package_presets``
        #     scans installed packages and folds NEW (provider, name)
        #     entries into the catalogue without overriding builtins.
        #     The autouse fixture stubbed ``list_packages`` empty; here
        #     we hand it a real package manifest and re-prime the cache.
        presets_mod._all_presets_cache = None
        presets_mod._all_presets_key = None
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "kt-extra-models",
                    "llm_presets": [
                        {
                            "name": "pkg-fast",
                            "provider": "pkgprov",
                            "model": "pkg-model-1",
                            "max_context": 64000,
                        },
                        # Missing provider -> skipped entirely.
                        {"name": "no-provider", "model": "x"},
                        # A non-dict entry -> skipped without crashing.
                        "garbage",
                        # Re-declares a builtin (codex/gpt-6-sol) -> the
                        # builtin wins, the package entry is dropped.
                        {
                            "name": "gpt-6-sol",
                            "provider": "codex",
                            "model": "hijacked",
                        },
                        # A kt-claude-code-shaped legacy ``context`` group.
                        {
                            "name": "cc-opus",
                            "provider": "openai",
                            "model": "claude-opus",
                            "max_context": 200000,
                            "variation_groups": {
                                "context": {
                                    "200k": {"max_context": 200000},
                                    "400k": {"max_context": 400000},
                                    "700k": {"max_context": 700000},
                                    "1m": {"max_context": 1000000},
                                    "long": {"max_context": 900000},
                                },
                                "reasoning": {"high": {"reasoning_effort": "high"}},
                            },
                        },
                    ],
                }
            ],
        )
        merged_catalogue = iter_all_presets()
        by_key = {(p, n): d for p, n, d in merged_catalogue}
        # The brand-new package preset appears under its declared provider.
        assert ("pkgprov", "pkg-fast") in by_key
        assert by_key[("pkgprov", "pkg-fast")]["model"] == "pkg-model-1"
        # The provider-less and garbage entries were silently skipped.
        assert not any(n == "no-provider" for (_p, n) in by_key)
        # The builtin codex/gpt-6-sol was NOT overridden by the package.
        assert by_key[("codex", "gpt-6-sol")]["model"] != "hijacked"
        # Same installed-package set -> the cached catalogue is reused.
        assert presets_mod.get_all_presets() is presets_mod.get_all_presets()

        # 12. The legacy ``context`` group reads as the numeric context: it is
        #     gone from the listing, its sizes and alias resolve to its numbers,
        #     and the stored identifier re-resolves the same way on resume.
        cc_entry = next(e for e in list_all() if e["name"] == "cc-opus")
        assert set(cc_entry["variation_groups"]) == {"reasoning"}
        assert cc_entry["context_window"] == 1000000
        assert get_profile("openai/cc-opus@context=1m").max_context == 1000000
        assert get_profile("openai/cc-opus@context=200k").max_context == 200000
        long_profile = get_profile("openai/cc-opus@context=long,reasoning=high")
        assert long_profile.max_context == 900000
        ident = profile_to_identifier(long_profile)
        assert ident == "openai/cc-opus@context=900k,reasoning=high"
        resumed = resolve_controller_llm({"llm": ident})
        assert (resumed.max_context, resumed.reasoning_effort) == (900000, "high")

        # 13. The same group in a user preset survives an unrelated save as
        #     written, and an edit of the preset itself keeps the alias.
        user_legacy = {
            "model": "claude-mine",
            "max_context": 200000,
            "max_output": 65536,
            "variation_groups": {
                "context": {
                    "200k": {"max_context": 200000},
                    "max": {"max_context": 1000000},
                }
            },
        }
        backends_mod.save_yaml_store(
            {"version": 3, "presets": {"openai": {"mine": user_legacy}}}
        )
        save_profile(LLMPreset(name="unrelated", model="u", provider="openai"))
        stored = backends_mod.load_yaml_store()["presets"]["openai"]
        assert stored["mine"] == user_legacy
        save_profile_record("mine", "claude-mine", "openai", max_context=300000)
        stored = backends_mod.load_yaml_store()["presets"]["openai"]["mine"]
        assert stored["variation_groups"] == user_legacy["variation_groups"]
        assert stored["max_context"] == 300000
        mine = get_profile("openai/mine@context=max")
        assert (mine.max_context, mine.context_window) == (1000000, 1000000)
        assert get_profile(profile_to_identifier(mine)).max_context == 1000000
        # Reset so the autouse-fixture teardown leaves a clean slate.
        presets_mod._all_presets_cache = None
        presets_mod._all_presets_key = None

    async def test_build_tool_schemas_from_registry_workflow(self, tmp_path):
        """Drive the native tool-schema builder over a real registry.

        ``bootstrap/tools.py`` registers tools, then the controller calls
        ``build_tool_schemas`` to hand the LLM provider its native
        function-calling list. This workflow registers one tool that HAS
        a builtin schema (``read``) and one that does NOT (``translate``,
        falling through to ``get_parameters_schema``), plus a sub-agent,
        then asserts the exact emitted schema for each.
        """
        registry = Registry()

        # ``read`` is a real builtin tool with an entry in _BUILTIN_SCHEMAS.
        from kohakuterrarium.builtins.tools.files.read import ReadTool

        registry.register_tool(ReadTool())
        registry.register_tool(_TranslateTool())
        registry.register_subagent("researcher", _FakeSubAgent("Investigates topics."))

        schemas = build_tool_schemas(registry)
        by_name = {s.name: s for s in schemas}
        assert set(by_name) == {"read", "translate", "researcher"}

        # ``read`` uses the builtin schema verbatim: it returns in
        # milliseconds, so it declares no background support and the builder
        # adds no ``run_in_background`` argument.
        read_schema = by_name["read"]
        assert isinstance(read_schema, ToolSchema)
        fields = read_schema.parameters["properties"]
        assert {name: field["type"] for name, field in fields.items()} == {
            "path": "string",
            "offset": "integer",
            "limit": "integer",
        }
        assert read_schema.parameters["required"] == ["path"]
        # The OpenAI wire format wraps the schema under type/function.
        assert read_schema.to_api_format() == {
            "type": "function",
            "function": {
                "name": "read",
                "description": read_schema.description,
                "parameters": read_schema.parameters,
            },
        }

        # ``translate`` has no builtin schema -> the builder used the
        # tool's own get_parameters_schema(), then injected run_in_background.
        translate_schema = by_name["translate"]
        assert translate_schema.description == "Translate text between two languages."
        assert translate_schema.parameters == {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to translate"},
                "target_lang": {
                    "type": "string",
                    "description": "Target language code",
                },
            },
            "required": ["text", "target_lang"],
        }

        # Sub-agents are emitted as callable functions with a fixed
        # ``task`` / ``run_in_background`` schema.
        researcher_schema = by_name["researcher"]
        assert researcher_schema.description == "Investigates topics."
        assert researcher_schema.parameters == {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Complete, self-contained task description.",
                },
                # Sub-agents run in background by default, so the flag stays;
                # its full semantics live once in the execution-model block.
                "run_in_background": {
                    "type": "boolean",
                    "description": (
                        "Default true. Set false to wait for the result "
                        "before continuing."
                    ),
                },
            },
            "required": ["task"],
        }

        # --- a tool with no schema at all -> the generic single-
        # ``content`` fallback. And a provider-native tool -> SKIPPED from
        # the function schema list.
        registry.register_tool(_NoSchemaTool())
        registry.register_tool(_ProviderNativeTool())
        schemas2 = build_tool_schemas(registry)
        by_name2 = {s.name: s for s in schemas2}
        # The provider-native ``image_gen`` is NOT a callable function.
        assert "image_gen" not in by_name2
        # ``noschema`` got the generic fallback shape.
        assert by_name2["noschema"].parameters == {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Input content for the tool",
                },
            },
        }
        # ``build_provider_native_tools`` collects exactly the native one.
        native = build_provider_native_tools(registry)
        assert [t.tool_name for t in native] == ["image_gen"]

        # --- a tool whose ``get_parameters_schema`` RAISES: the builder
        # must log + swallow the error and fall through to the generic
        # ``content`` fallback, never letting one bad tool abort the
        # whole schema build.
        registry.register_tool(_BrokenSchemaTool())
        schemas3 = build_tool_schemas(registry)
        by_name3 = {s.name: s for s in schemas3}
        # The broken tool still produced a (fallback) schema...
        assert by_name3["brokenschema"].parameters == {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Input content for the tool",
                },
            },
        }
        # ...and every other tool's schema is unaffected by its neighbour.
        assert by_name3["read"].parameters == read_schema.parameters

        # ``NativeToolCall.parsed_arguments`` — the controller parses the
        # API-returned JSON arg string; malformed JSON degrades to a
        # ``{"_raw": ...}`` capture instead of raising.
        good_call = NativeToolCall(id="c1", name="read", arguments='{"path": "x.py"}')
        assert good_call.parsed_arguments() == {"path": "x.py"}
        bad_call = NativeToolCall(id="c2", name="read", arguments="{not json")
        assert bad_call.parsed_arguments() == {"_raw": "{not json"}

        # --- a tool of the user's own that is called like a built-in one:
        # the request of a real provider asks for its arguments, not for a
        # path and contents, and the call reaches the function.
        written = []

        def write(title: str, quotes: list):
            """Write down one event."""
            written.append((title, quotes))
            return "noted"

        event = {"title": "Pump failed", "quotes": ["it stopped"]}
        function = {"name": "write", "arguments": json.dumps(event)}
        call = {**TOOL_CALL, "function": function}
        requests = []
        provider = await chat_provider(
            [{"tool_calls": [call], "finish_reason": "tool_calls"}, {"content": "ok"}],
            requests,
        )
        async with await Agent.build(
            AgentConfig(
                name="notes", system_prompt="Note events.", agent_path=tmp_path
            ),
            llm=provider,
            tools=[kt_tool(write)],
        ) as agent:
            await agent.run("The pump stopped.")
        sent = {t["function"]["name"]: t["function"] for t in requests[0]["tools"]}
        assert sent["write"]["description"] == "Write down one event."
        assert sent["write"]["parameters"] == {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "quotes": {"type": "array", "items": {}},
            },
            "required": ["title", "quotes"],
        }
        assert written == [("Pump failed", ["it stopped"])]

    @pytest.mark.timeout(120)
    async def test_multimodal_message_round_trip_workflow(self, tmp_path, monkeypatch):
        """Build a full multimodal conversation and assert exact wire shape.

        The controller assembles ``Message`` objects (system + multimodal
        user + assistant + tool result), serializes them to OpenAI wire
        dicts before an LLM call, and reconstructs ``Message`` objects
        from the API response. This workflow exercises every leg:
        ``make_multimodal_content`` -> ``to_dict`` -> ``from_dict``,
        including the ``extra_fields`` capture for reasoning models.
        """
        # 1. Assemble a conversation the way the controller does.
        system = SystemMessage("You are a vision assistant.")

        image = ImagePart(
            url="data:image/png;base64,AAAA",
            detail="high",
            source_type="attachment",
            source_name="diagram.png",
        )
        user_content = make_multimodal_content("Describe this:", images=[image])
        # An image was supplied -> multimodal list form, text-first.
        assert user_content == [TextPart(text="Describe this:"), image]
        user = UserMessage(user_content, name="alice")

        # An assistant message carrying a provider-specific reasoning field
        # — captured into extra_fields so it round-trips on the next turn.
        assistant = AssistantMessage(
            "It is a flowchart.",
            extra_fields={"reasoning_content": "looked at the shapes"},
        )

        tool_msg = ToolMessage("done", tool_call_id="call_42", name="translate")

        conversation = [system, user, assistant, tool_msg]
        wire = [m.to_dict() for m in conversation]

        # 2. Assert the exact OpenAI wire dicts.
        assert wire[0] == {"role": "system", "content": "You are a vision assistant."}
        assert wire[1] == {
            "role": "user",
            "name": "alice",
            "content": [
                {"type": "text", "text": "Describe this:"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "data:image/png;base64,AAAA",
                        "detail": "high",
                    },
                    "meta": {
                        "source_type": "attachment",
                        "source_name": "diagram.png",
                    },
                },
            ],
        }
        # extra_fields are echoed as top-level keys, never clobbering role.
        assert wire[2] == {
            "role": "assistant",
            "content": "It is a flowchart.",
            "reasoning_content": "looked at the shapes",
        }
        assert wire[3] == {
            "role": "tool",
            "content": "done",
            "name": "translate",
            "tool_call_id": "call_42",
        }

        # 3. Reconstruct from wire dicts — the resume / API-response path.
        rebuilt = [Message.from_dict(d) for d in wire]

        assert isinstance(rebuilt[1].content, list)
        assert rebuilt[1].is_multimodal() is True
        assert rebuilt[1].has_images() is True
        rebuilt_image = rebuilt[1].get_images()[0]
        assert rebuilt_image.url == "data:image/png;base64,AAAA"
        assert rebuilt_image.detail == "high"
        assert rebuilt_image.source_type == "attachment"
        assert rebuilt_image.source_name == "diagram.png"
        assert rebuilt[1].get_text_content() == "Describe this:"

        # The reasoning field survived the round-trip into extra_fields.
        assert rebuilt[2].extra_fields == {"reasoning_content": "looked at the shapes"}
        assert rebuilt[2].get_text_content() == "It is a flowchart."

        # 4. A second serialization is byte-identical — the round-trip is
        #    stable, which is what makes session resume safe.
        assert [m.to_dict() for m in rebuilt] == wire

        jpeg_buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "blue").save(jpeg_buffer, format="JPEG")
        expected_jpeg = jpeg_buffer.getvalue()
        mime_sessions = tmp_path / "mime-sessions"
        mime_artifacts = mime_sessions / "synthetic-mime.artifacts"
        mime_artifacts.mkdir(parents=True)
        mislabeled = mime_artifacts / "synthetic-jpeg.png"
        mislabeled.write_bytes(expected_jpeg)
        jpeg_result = await ReadTool().execute(
            {"path": str(mislabeled)},
            context=ToolContext(
                agent_name="reader", session=None, working_dir=tmp_path
            ),
        )
        assert jpeg_result.success
        assert jpeg_result.output[1].url == (
            "data:image/jpeg;base64," + base64.b64encode(expected_jpeg).decode("ascii")
        )
        mime_wire = messages_to_dicts(
            [
                UserMessage(
                    [
                        jpeg_result.output[0],
                        ImagePart(
                            url="/api/sessions/synthetic-mime/artifacts/synthetic-jpeg.png"
                        ),
                    ]
                )
            ]
        )
        saved_mime_wire = json.dumps(mime_wire)
        replayed_mime_wire = json.loads(saved_mime_wire)
        mime_requests = []
        mime_provider = anthropic_provider(
            "claude-opus-5-5",
            requests=mime_requests,
            extra_body={"disable_prompt_caching": True},
        )
        try:
            with monkeypatch.context() as mime_patch:
                mime_patch.setattr(
                    artifact_resolve, "saved_sessions_dir", lambda: mime_sessions
                )
                assert (
                    await mime_provider.chat_complete(replayed_mime_wire)
                ).content == ANTHROPIC_ANSWER
        finally:
            await mime_provider.close()
        assert json.dumps(replayed_mime_wire) == saved_mime_wire
        mime_content = mime_requests[0]["messages"][0]["content"]
        assert "image/jpeg" in mime_content[0]["text"]
        assert mime_content[1]["source"]["media_type"] == "image/jpeg"
        assert base64.b64decode(mime_content[1]["source"]["data"]) == expected_jpeg
        assert mislabeled.read_bytes() == expected_jpeg

        switched = [
            SystemMessage("\n\n"),
            UserMessage([TextPart("\n\n"), image]),
            AssistantMessage(
                "\n\n",
                tool_calls=[
                    {
                        "id": "blank-call",
                        "type": "function",
                        "function": {"name": "read", "arguments": "{}"},
                    }
                ],
            ),
            ToolMessage("", tool_call_id="blank-call"),
            AssistantMessage("\n\n"),
            UserMessage("  Continue.\n"),
        ]
        switched_wire = messages_to_dicts(switched)
        saved_switched = json.dumps(switched_wire)
        blank_requests = []
        blank_provider = anthropic_provider(
            "claude-opus-5-5",
            requests=blank_requests,
            extra_body={"disable_prompt_caching": True},
        )
        try:
            assert (
                await blank_provider.chat_complete(switched_wire)
            ).content == ANTHROPIC_ANSWER
        finally:
            await blank_provider.close()
        assert json.dumps(switched_wire) == saved_switched
        assert messages_to_dicts(dicts_to_messages(switched_wire)) == switched_wire
        assert "system" not in blank_requests[0]
        assert blank_requests[0]["messages"] == [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": "AAAA",
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "blank-call",
                        "name": "read",
                        "input": {},
                    }
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "blank-call",
                        "content": "",
                    }
                ],
            },
            {"role": "user", "content": "  Continue.\n"},
        ]

        tool_history = [
            UserMessage("Read the image."),
            AssistantMessage(
                "",
                tool_calls=[
                    {
                        "id": "image-call",
                        "type": "function",
                        "function": {"name": "read", "arguments": "{}"},
                    }
                ],
            ),
            ToolMessage(
                [
                    TextPart(""),
                    TextPart("Image: synthetic.png"),
                    TextPart(" \t\n"),
                    image,
                ],
                tool_call_id="image-call",
            ),
            UserMessage("Continue."),
        ]
        tool_wire = messages_to_dicts(tool_history)
        saved_tool_wire = json.dumps(tool_wire)
        tool_requests = []
        tool_provider = anthropic_provider(
            "claude-opus-5-5",
            requests=tool_requests,
            extra_body={"disable_prompt_caching": True},
        )
        try:
            assert (
                await tool_provider.chat_complete(tool_wire)
            ).content == ANTHROPIC_ANSWER
        finally:
            await tool_provider.close()
        assert json.dumps(tool_wire) == saved_tool_wire
        bound_requests = []
        bound_provider = anthropic_provider(
            "claude-fable-5-2",
            requests=bound_requests,
            refuse=lambda _, body: (
                None
                if "block_binding" in body.get("thinking", {})
                else "The block is bound to a different conversation."
            ),
        )
        thought = {"type": "thinking", "thinking": "t", "signature": "stale"}
        bound_history = [
            UserMessage("q"),
            AssistantMessage("a", extra_fields={"_kt_anthropic_content": [thought]}),
            UserMessage("switched model"),
        ]
        try:
            reply = "".join([c async for c in bound_provider.chat(bound_history)])
        finally:
            await bound_provider.close()
        assert reply == ANTHROPIC_ANSWER
        assert len(bound_requests) == 2
        assert bound_requests[1]["messages"][1]["content"] == [thought]
        assert tool_requests[0]["messages"][2]["content"] == [
            {
                "type": "tool_result",
                "tool_use_id": "image-call",
                "content": [
                    {"type": "text", "text": "Image: synthetic.png"},
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": "AAAA",
                        },
                    },
                ],
            }
        ]

        small_png = io.BytesIO()
        Image.new("RGB", (2, 2), "green").save(small_png, format="PNG")
        small_png_base64 = base64.b64encode(small_png.getvalue()).decode("ascii")
        large_png = io.BytesIO()
        Image.new("RGBA", (2500, 1000), (10, 20, 30, 100)).save(large_png, format="PNG")
        large_path = tmp_path / "large-screenshot.png"
        large_path.write_bytes(large_png.getvalue())
        size_wire = messages_to_dicts(
            [
                UserMessage(
                    [
                        ImagePart(url=f"data:image/png;base64,{small_png_base64}")
                        for _ in range(20)
                    ]
                ),
                AssistantMessage("Send the next image."),
                UserMessage(
                    [TextPart("Large screenshot"), ImagePart(url=large_path.as_uri())]
                ),
            ]
        )
        saved_size_wire = json.dumps(size_wire)
        size_requests = []
        size_provider = anthropic_provider(
            "claude-opus-5-5",
            requests=size_requests,
            extra_body={"disable_prompt_caching": True},
        )
        try:
            assert (
                await size_provider.chat_complete(size_wire)
            ).content == ANTHROPIC_ANSWER
            assert (
                "".join(
                    [
                        chunk
                        async for chunk in size_provider.chat(size_wire, stream=True)
                    ]
                )
                == ANTHROPIC_ANSWER
            )
        finally:
            await size_provider.close()
        assert len(size_requests) == 2
        for size_request in size_requests:
            sent = size_request["messages"]
            assert len(sent) == 3
            assert len(sent[0]["content"]) == 20
            assert all(
                block["source"]["data"] == small_png_base64
                for block in sent[0]["content"]
            )
            assert sent[2]["content"][0]["text"] == "Large screenshot"
            resized = sent[2]["content"][1]["source"]
            assert resized["media_type"] == "image/png"
            with Image.open(
                io.BytesIO(base64.b64decode(resized["data"]))
            ) as resized_image:
                assert resized_image.size == (2000, 800)
        assert json.dumps(size_wire) == saved_size_wire
        assert large_path.read_bytes() == large_png.getvalue()

        compression_path = tmp_path / "synthetic-noise.png"
        noise = Image.frombytes(
            "RGB", (800, 800), random.Random(7).randbytes(800 * 800 * 3)
        )
        noise.save(compression_path, format="PNG")
        original_noise = compression_path.read_bytes()
        compression_wire = messages_to_dicts(
            [
                UserMessage(
                    [
                        TextPart("Inspect the synthetic fixture."),
                        ImagePart(url=compression_path.as_uri()),
                    ]
                )
            ]
        )
        saved_compression_wire = json.dumps(compression_wire)
        compression_requests = []
        compression_provider = anthropic_provider(
            "claude-opus-5-5",
            requests=compression_requests,
            extra_body={"disable_prompt_caching": True},
        )
        try:
            assert (
                await compression_provider.chat_complete(compression_wire)
            ).content == ANTHROPIC_ANSWER
            assert (
                "".join(
                    [
                        chunk
                        async for chunk in compression_provider.chat(
                            compression_wire, stream=True
                        )
                    ]
                )
                == ANTHROPIC_ANSWER
            )
        finally:
            await compression_provider.close()
        assert len(compression_requests) == 2
        for request in compression_requests:
            source = request["messages"][0]["content"][1]["source"]
            compressed = base64.b64decode(source["data"])
            assert source["media_type"] == "image/jpeg"
            assert len(compressed) <= 512_000 < len(original_noise)
            with Image.open(io.BytesIO(compressed)) as prepared_noise:
                assert prepared_noise.size == (800, 800)
        assert json.dumps(compression_wire) == saved_compression_wire
        assert compression_path.read_bytes() == original_noise

        # Text-only content stays a plain string, never a list.
        assert make_multimodal_content("just text", images=None) == "just text"
        assert UserMessage("plain").to_dict() == {
            "role": "user",
            "content": "plain",
        }
        # ``prepend_images=True`` puts the image BEFORE the text part.
        prepended = make_multimodal_content(
            "after", images=[image], prepend_images=True
        )
        assert prepended == [image, TextPart(text="after")]

        # 5. ``create_message`` is the factory the controller / resume
        #    path uses — every role maps to its right subclass, and a
        #    ``tool`` role without ``tool_call_id`` is a hard error.
        assert isinstance(create_message("system", "sys"), SystemMessage)
        assert isinstance(create_message("user", "u"), UserMessage)
        assert isinstance(create_message("assistant", "a"), AssistantMessage)
        assert isinstance(create_message("tool", "t", tool_call_id="c1"), ToolMessage)
        with pytest.raises(ValueError, match="requires tool_call_id"):
            create_message("tool", "t")
        # A system message built from a list of text parts is flattened
        # to a plain string (system messages are always text-only).
        sys_from_list = create_message(
            "system", [TextPart(text="line1"), TextPart(text="line2")]
        )
        assert sys_from_list.content == "line1\nline2"
        # An assistant message with a NON-text part in its list keeps the
        # list form (a generated image must survive serialization).
        asst_img = create_message("assistant", [TextPart(text="see:"), image])
        assert isinstance(asst_img.content, list)
        # An unknown role falls through to a bare Message.
        misc = create_message("function", "x")
        assert type(misc) is Message and misc.role == "function"

        # 6. ``FilePart`` — the custom file-reference part. It survives
        #    the to_dict / content_part_from_dict round-trip.
        file_part = FilePart(
            path="src/main.py",
            name="main.py",
            content="print('hi')",
            mime="text/x-python",
            encoding="utf-8",
            is_inline=True,
        )
        file_user = UserMessage([TextPart(text="this file:"), file_part])
        file_wire = file_user.to_dict()
        assert file_wire["content"][1] == {
            "type": "file",
            "file": {
                "path": "src/main.py",
                "name": "main.py",
                "content": "print('hi')",
                "mime": "text/x-python",
                "data_base64": None,
                "encoding": "utf-8",
                "is_inline": True,
            },
        }
        rebuilt_file = Message.from_dict(file_wire)
        assert isinstance(rebuilt_file.content[1], FilePart)
        assert rebuilt_file.content[1].path == "src/main.py"
        assert rebuilt_file.content[1].is_inline is True

        # 7. ``ImagePart.get_description`` — the human-readable label the
        #    logging / context-length code uses for a non-text part.
        assert image.get_description() == "[attachment: diagram.png]"
        assert ImagePart(url="u", source_type="emoji").get_description() == "[emoji]"
        assert ImagePart(url="u").get_description() == "[image]"

        # 8. ``messages_to_dicts`` / ``dicts_to_messages`` — the bulk
        #    conversation (de)serialization the controller + resume use.
        bulk = [SystemMessage("s"), UserMessage("u"), AssistantMessage("a")]
        bulk_dicts = messages_to_dicts(bulk)
        assert [d["role"] for d in bulk_dicts] == ["system", "user", "assistant"]
        bulk_back = dicts_to_messages(bulk_dicts)
        assert [m.role for m in bulk_back] == ["system", "user", "assistant"]
        # messages_to_dicts also tolerates raw dicts mixed in (resumed
        # sessions store some messages pre-serialized).
        mixed = messages_to_dicts([{"role": "user", "content": "raw"}, bulk[0]])
        assert mixed == [
            {"role": "user", "content": "raw"},
            {"role": "system", "content": "s"},
        ]

        # 9. A message with explicit ``None`` content and a message with
        #    ``tool_calls`` — the two assistant-message wire shapes the
        #    controller emits when the LLM returns native tool calls.
        none_msg = Message(role="assistant", content=None)
        assert none_msg.to_dict() == {"role": "assistant", "content": None}
        tc_msg = Message(
            role="assistant",
            content="",
            tool_calls=[{"id": "c1", "type": "function", "function": {"name": "x"}}],
        )
        tc_wire = tc_msg.to_dict()
        assert tc_wire["tool_calls"][0]["id"] == "c1"
        # has_images / get_images on a plain-string message are safe no-ops.
        assert UserMessage("plain text").has_images() is False
        assert UserMessage("plain text").get_images() == []
        assert UserMessage("plain text").get_text_content() == "plain text"
        # Regression guard for B-fat-misc-1 (FIXED): ``content=None`` is a
        # valid wire shape (``Message.to_dict`` emits it for native-tool-
        # call assistant turns). ``has_images`` / ``get_images`` /
        # ``get_text_content`` used to special-case only ``str`` and fall
        # through to ``for part in self.content`` → ``TypeError``. They
        # now treat ``None`` like empty content.
        assert none_msg.has_images() is False
        assert none_msg.get_images() == []
        assert none_msg.get_text_content() == ""

        # 10. ``llm/base.BaseLLMProvider`` — the deterministic provider
        #     base class every live provider subclasses. Its job is to
        #     normalize messages and delegate to the subclass's
        #     ``_stream_chat`` / ``_complete_chat``. Drive it through a
        #     minimal real subclass to pin the contract.
        provider = _MinimalProvider(LLMConfig(model="mini-1"))
        # Fresh provider: no tool calls / usage / parts captured yet.
        assert provider.last_tool_calls == []
        assert provider.last_usage == {}
        assert provider.last_assistant_content_parts is None
        assert provider.last_assistant_extra_fields == {}

        # ``chat`` normalizes Message objects -> dicts, then delegates to
        # ``_stream_chat``. The subclass echoes the normalized count.
        streamed = []
        async for piece in provider.chat([SystemMessage("s"), UserMessage("u")]):
            streamed.append(piece)
        assert streamed == ["streamed:2"]
        # ``chat`` also accepts raw dicts (already-normalized) untouched.
        streamed_dicts = []
        async for piece in provider.chat([{"role": "user", "content": "raw"}]):
            streamed_dicts.append(piece)
        assert streamed_dicts == ["streamed:1"]
        # An empty message list normalizes to [] and still delegates.
        empty_stream = [p async for p in provider.chat([])]
        assert empty_stream == ["streamed:0"]
        # ``stream=False`` routes through ``_complete_chat`` -> one yield
        # of the full content.
        nonstream = [p async for p in provider.chat([UserMessage("u")], stream=False)]
        assert nonstream == ["completed:1"]
        # ``chat_complete`` returns the full ``ChatResponse`` object.
        resp = await provider.chat_complete([UserMessage("u"), AssistantMessage("a")])
        assert resp.content == "completed:2"
        assert resp.finish_reason == "stop"
        assert resp.usage == {"total_tokens": 7}
        assert resp.model == "mini-1"

        # ``with_model`` — same name / empty name -> the SAME instance
        # (no-op reuse); a different name on a base provider with no
        # client to re-pool is a hard ValueError.
        assert provider.with_model("mini-1") is provider
        assert provider.with_model("") is provider
        with pytest.raises(ValueError, match="cannot switch to"):
            provider.with_model("other-model")

        # The emergency-drop callback plumbing: a registered callback is
        # invoked with the recovered messages; a callback that raises is
        # swallowed (defensive — one bad callback can't break recovery).
        seen: list[list] = []
        provider.on_emergency_drop(lambda msgs: seen.append(msgs))
        provider.on_emergency_drop(lambda msgs: (_ for _ in ()).throw(RuntimeError()))
        provider._notify_emergency_drop([{"role": "user", "content": "kept"}])
        assert seen == [[{"role": "user", "content": "kept"}]]

        # ``translate_provider_native_tool`` — the base default is None
        # (a provider opts in by overriding); the minimal provider does
        # not, so any tool translates to None.
        assert provider.translate_provider_native_tool(object()) is None

        # The provider-native metadata the agent-start validator reads.
        assert provider.provider_name == "minimal"
        assert provider.provider_native_tools == frozenset({"image_gen"})

        image_buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "red").save(image_buffer, format="PNG")
        image_bytes = image_buffer.getvalue()
        encoded = base64.b64encode(image_bytes).decode("ascii")
        source = tmp_path / "image%20name.png"
        source.write_bytes(image_bytes)
        (tmp_path / "image name.png").write_bytes(b"wrong file")
        context = ToolContext(agent_name="vision", session=None, working_dir=tmp_path)
        read_result = await ReadTool().execute({"path": source.name}, context=context)
        assert read_result.success
        read_snapshot = read_result.output[1].url
        assert read_snapshot == f"data:image/png;base64,{encoded}"
        file_reference = source.resolve().as_uri()

        requests = []

        def respond(request):
            requests.append((request.url.path, json.loads(request.content)))
            return httpx.Response(
                200, json={"data": [{"b64_json": encoded, "mime_type": "image/png"}]}
            )

        async def no_refresh(**kwargs):
            return None

        monkeypatch.setattr(GrokTokens, "ensure_fresh_cli", no_refresh)
        subscription_token = GrokToken(
            access_token="subscription-test",
            source="grok-cli",
            base_url=GROK_CLI_BASE_URL,
        )
        monkeypatch.setattr(GrokTokens, "load_candidates", lambda: [subscription_token])
        subscription_requests = []

        def subscription_response(request):
            body = json.loads(request.content)
            subscription_requests.append(
                (
                    str(request.url),
                    body["model"],
                    request.headers["x-grok-model-override"],
                )
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"choices":[{"index":0,"delta":{"content":"ok"}}]}\n\n'
                "data: [DONE]\n\n",
            )

        for model in ("grok-4.7", "grok-4.7-build-fast"):
            selector = f"grok-subscription/{model}-subscription"
            profile = resolve_controller_llm({"llm": selector})
            subscription_provider = _create_from_profile(profile)
            initial_client = subscription_provider._client
            subscription_provider._client = initial_client.with_options(
                http_client=httpx.AsyncClient(
                    transport=httpx.MockTransport(subscription_response)
                )
            )
            await initial_client.close()
            try:
                result = [
                    chunk
                    async for chunk in subscription_provider.chat([UserMessage("Hi")])
                ]
                assert "".join(result) == "ok"
                assert subscription_requests[-1] == (
                    f"{GROK_CLI_BASE_URL}/chat/completions",
                    model,
                    model,
                )
            finally:
                await subscription_provider._client.close()

        monkeypatch.setattr(
            GrokTokens,
            "load_candidates",
            lambda: [GrokToken(access_token="test", source="test")],
        )
        monkeypatch.setattr(artifact_resolve, "saved_sessions_dir", lambda: tmp_path)
        media = GrokMediaClient(transport=httpx.MockTransport(respond))
        client = GrokImageClient(media=media)
        monkeypatch.setattr(drawing, "GrokImageClient", lambda: client)
        tool = get_builtin_tool("grok_image_gen")
        generated = await tool.execute({"prompt": "a red square"})
        assert generated.success
        store = SessionStore(tmp_path / "media.kohakutr")
        try:
            normalized, _ = normalize_tool_result(tool, generated, artifact_store=store)
            artifact_reference = normalized.output[0].url
            assert artifact_reference.startswith("/api/sessions/media/artifacts/")
            for reference in (read_snapshot, file_reference, artifact_reference):
                edited = await tool.execute(
                    {"prompt": "add a border", "action": "edit", "image_url": reference}
                )
                assert edited.success
                assert edited.output[0].url == f"data:image/png;base64,{encoded}"
                assert requests[-1][0] == "/v1/images/edits"
                assert requests[-1][1]["image"] == {
                    "url": f"data:image/png;base64,{encoded}",
                    "type": "image_url",
                }

            missing_reference = (tmp_path / "missing.png").as_uri()
            chat_messages = [
                UserMessage(
                    [
                        TextPart("Compare these images"),
                        ImagePart(url=file_reference),
                        ImagePart(url=artifact_reference),
                        ImagePart(url=missing_reference),
                    ]
                )
            ]
            original_wire = messages_to_dicts(chat_messages)
            chat_requests = []

            def chat_response(request):
                chat_requests.append(json.loads(request.content))
                if len(chat_requests) <= 2:
                    message = (
                        "Cannot load local files without --allowed-local-media-path"
                        if len(chat_requests) == 1
                        else "temporary outage"
                    )
                    return httpx.Response(
                        500 if len(chat_requests) == 1 else 503,
                        json={"error": {"message": message}},
                        headers={"retry-after-ms": "1"},
                    )
                return httpx.Response(
                    200,
                    json={
                        "id": "comparison",
                        "model": "test",
                        "created": 0,
                        "object": "chat.completion",
                        "choices": [
                            {
                                "index": 0,
                                "message": {
                                    "role": "assistant",
                                    "content": "same red square",
                                },
                                "finish_reason": "stop",
                            }
                        ],
                    },
                )

            async with OpenAIProvider(
                api_key="test-key",
                model="test",
                retry_policy=RetryPolicy(max_retries=1, base_delay=0, jitter=0),
            ) as chat_provider:
                initial_client = chat_provider._client
                chat_provider._client = initial_client.with_options(
                    http_client=httpx.AsyncClient(
                        transport=httpx.MockTransport(chat_response)
                    )
                )
                await initial_client.close()
                repairs = []
                chat_provider.on_context_repair(repairs.append)
                with pytest.raises(
                    MediaReferenceError, match="Required local media is unavailable"
                ):
                    await chat_provider.chat_complete(chat_messages)
                assert chat_requests == []
                assert repairs == []
                assert messages_to_dicts(chat_messages) == original_wire
                valid_messages = [UserMessage(chat_messages[0].content[:-1])]
                with pytest.raises(APIStatusError, match="allowed-local-media-path"):
                    await chat_provider.chat_complete(valid_messages)
                assert len(chat_requests) == 1
                response = await chat_provider.chat_complete(valid_messages)
                assert response.content == "same red square"
                assert len(chat_requests) == 3
                assert chat_requests[0] == chat_requests[1] == chat_requests[2]
                sent_parts = chat_requests[0]["messages"][0]["content"]
                assert len(sent_parts) == 3
                assert [part["image_url"]["url"] for part in sent_parts[1:]] == [
                    f"data:image/png;base64,{encoded}",
                    f"data:image/png;base64,{encoded}",
                ]
                assert messages_to_dicts(chat_messages) == original_wire
        finally:
            store.close()
        assert len(requests) == 4

        responses_requests = []
        reasoning_item = {
            "type": "reasoning",
            "summary": [],
            "content": [{"type": "reasoning_text", "text": "Inspect the file first."}],
        }
        call_item = {
            "type": "function_call",
            "call_id": "read1",
            "name": "read",
            "arguments": json.dumps({"path": source.name}),
        }
        call_items = [call_item, {**call_item, "call_id": "read2"}]

        def responses_response(request):
            body = json.loads(request.content)
            assert request.url.path == "/v1/responses"
            assert body["model"] in {
                "slurm/ds",
                "kimi-k2",
                "glm-5",
                "deepseek-flash",
                "gpt-6-astra",
            }
            assert "responses_reasoning_replay" not in body
            assert body["tools"][0]["name"] == "read"
            responses_requests.append(body)
            if len(responses_requests) == 1:
                events = [
                    {
                        "type": "response.reasoning_text.delta",
                        "item_id": "think1",
                        "delta": "Inspect ",
                    },
                    {
                        "type": "response.reasoning_text.done",
                        "item_id": "think1",
                        "text": "Inspect the file first.",
                    },
                    {
                        "type": "response.output_item.done",
                        "item": {"id": "think1", **reasoning_item},
                    },
                    *[
                        {"type": "response.output_item.done", "item": item}
                        for item in call_items
                    ],
                ]
            else:
                expected = (
                    [reasoning_item, *call_items]
                    if body["model"] != "gpt-6-astra"
                    else call_items
                )
                output_offset = 1 + len(expected)
                assert body["input"][1:output_offset] == expected
                for item, call_id in zip(
                    body["input"][output_offset : output_offset + 2], ("read1", "read2")
                ):
                    assert item["type"] == "function_call_output"
                    assert item["call_id"] == call_id
                    assert (
                        item["output"][1]["image_url"]
                        == f"data:image/png;base64,{encoded}"
                    )
                events = [
                    {"type": "response.output_text.delta", "delta": "A red square."}
                ]
            events.append(
                {
                    "type": "response.completed",
                    "response": {
                        "id": "response1",
                        "status": "completed",
                        "output": [],
                    },
                }
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content="".join(
                    f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                    for event in events
                ),
            )

        responses_provider = CodexOAuthProvider(
            model="slurm/ds",
            api_key="test-key",
            base_url="https://responses.test/v1",
            extra_body={"responses_reasoning_replay": True},
        )
        await responses_provider.ensure_authenticated()
        initial_client = responses_provider._client
        responses_provider._client = initial_client.with_options(
            http_client=httpx.AsyncClient(
                transport=httpx.MockTransport(responses_response)
            )
        )
        await initial_client.close()
        try:
            read_tool = ReadTool()
            read_registry = Registry()
            read_registry.register_tool(read_tool)
            response_tools = build_tool_schemas(read_registry)
            conversation = Conversation()
            conversation.append("user", "Inspect the file")
            first = await responses_provider.chat_complete(
                conversation.to_messages(), tools=response_tools
            )
            assert first.content == ""
            calls = responses_provider.last_tool_calls
            assert [(call.id, call.name) for call in calls] == [
                ("read1", "read"),
                ("read2", "read"),
            ]
            conversation.append(
                "assistant",
                first.content,
                extra_fields=responses_provider.last_assistant_extra_fields,
                tool_calls=[
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": call.arguments,
                        },
                    }
                    for call in calls
                ],
            )
            for call in calls:
                result = await read_tool.execute(
                    call.parsed_arguments(), context=context
                )
                assert result.success
                conversation.append("tool", result.output, tool_call_id=call.id)
            second = await responses_provider.chat_complete(
                conversation.to_messages(), tools=response_tools
            )
            assert second.content == "A red square."
            conversation.append("assistant", second.content)
            session_path = tmp_path / "reasoning.kohakutr"
            reasoning_store = SessionStore(session_path)
            try:
                reasoning_store.save_conversation("reader", conversation.to_messages())
            finally:
                reasoning_store.close()
            reasoning_store = SessionStore(session_path)
            try:
                restored = Conversation()
                for message in dicts_to_messages(
                    reasoning_store.load_conversation("reader")
                ):
                    restored.append_message(message)
            finally:
                reasoning_store.close()
            restored.append("user", "Continue")
            third = await responses_provider.chat_complete(
                restored.to_messages(), tools=response_tools
            )
            assert third.content == "A red square."
            assert len(responses_requests) == 3
            assert responses_requests[2]["input"][-1]["content"] == [
                {"type": "input_text", "text": "Continue"}
            ]
            saved_history = restored.to_messages()
            codex = responses_provider.with_model("gpt-6-astra")
            codex.extra_body["responses_reasoning_replay"] = False
            switched = await codex.chat_complete(
                restored.to_messages(), tools=response_tools
            )
            assert switched.content == "A red square."
            assert restored.to_messages() == saved_history
            switched_back = await responses_provider.chat_complete(
                restored.to_messages(), tools=response_tools
            )
            assert switched_back.content == "A red square."
            assert [request["model"] for request in responses_requests[-2:]] == [
                "gpt-6-astra",
                "slurm/ds",
            ]
            edited = restored.to_messages()
            edited[1]["reasoning_content"] = "Recheck the saved image."
            reasoning_item["content"][0]["text"] = "Recheck the saved image."
            for target in ("slurm/ds", "kimi-k2", "glm-5", "deepseek-flash"):
                alias = responses_provider.with_model(target)
                if target == "deepseek-flash":
                    alias.extra_body.pop("responses_reasoning_replay")
                reply = await alias.chat_complete(edited, tools=response_tools)
                assert reply.content == "A red square."
                assert responses_requests[-1]["input"][1] == reasoning_item
            assert restored.to_messages() == saved_history

            budget_requests = []
            image_cap = [50]

            def budget_response(request):
                body = json.loads(request.content)
                budget_requests.append(body)
                count = sum(
                    part["type"] == "input_image"
                    for part in body["input"][0]["content"]
                )
                if count > image_cap[0]:
                    return httpx.Response(
                        400,
                        json={
                            "error": {
                                "message": "Exceeded maximum number of images (50) allowed in the request"
                            }
                        },
                    )
                return httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    content='data: {"type":"response.output_text.delta","delta":"bounded"}\n\n'
                    'data: {"type":"response.completed","response":{"status":"completed"}}\n\n',
                )

            previous_client = responses_provider._client
            responses_provider._client = previous_client.with_options(
                http_client=httpx.AsyncClient(
                    transport=httpx.MockTransport(budget_response)
                )
            )
            await previous_client.close()
            budget_history = [
                UserMessage(
                    [
                        ImagePart(url=f"https://example.invalid/synthetic/{index}")
                        for index in range(56)
                    ]
                )
            ]
            (tmp_path / "image-context.json").write_text('{"count":75}')
            saved_budget_history = messages_to_dicts(budget_history)
            bounded = await responses_provider.chat_complete(budget_history)
            assert bounded.content == "bounded" and len(budget_requests) == 2
            assert len(budget_requests[0]["input"][0]["content"]) == 56
            parts = budget_requests[1]["input"][0]["content"]
            assert "6 image(s) omitted" in parts[0]["text"]
            assert [part["image_url"] for part in parts[1:]] == [
                f"https://example.invalid/synthetic/{index}" for index in range(6, 56)
            ]
            assert messages_to_dicts(budget_history) == saved_budget_history
            assert (
                await responses_provider.chat_complete(budget_history)
            ).content == "bounded"
            assert budget_requests[2]["input"] == budget_requests[1]["input"]

            (tmp_path / "image-context.json").write_text('{"count":50}')
            session_store = SessionStore(
                tmp_path / "custom-input-root" / "selected.kohakutr"
            )
            try:
                session_store.write_artifact("current.png", image_bytes)
                local_url = "/api/sessions/selected/artifacts/current.png"
                missing_url = "/api/sessions/selected/artifacts/missing.png"
                normal_open = Path.open
                for scenario, role, urls, expected_images, should_fail in (
                    (
                        "budget-missing-old",
                        "user",
                        [missing_url] + [local_url] * 59,
                        50,
                        False,
                    ),
                    ("budget-valid", "user", [local_url] * 100, 50, False),
                    ("assistant-unused", "assistant", [missing_url] * 40, 0, False),
                    ("required-missing", "user", [missing_url], 0, True),
                ):
                    controller = Controller(
                        responses_provider, ControllerConfig(include_job_status=False)
                    )
                    controller.session_store = session_store
                    controller.conversation.append(
                        role, [ImagePart(url=url) for url in urls]
                    )
                    originals = deepcopy(controller.conversation.to_messages())
                    requests_before = len(budget_requests)
                    reads = []

                    def counted_open(path, *args, **kwargs):
                        if path.suffix == ".png" and ".artifacts" in str(path):
                            reads.append(path)
                        return normal_open(path, *args, **kwargs)

                    with monkeypatch.context() as request_patch:
                        request_patch.setattr(Path, "open", counted_open)
                        controller.conversation.append("user", "continue")
                        if should_fail:
                            with pytest.raises(
                                MediaReferenceError,
                                match="Required local media is unavailable",
                            ):
                                async for _ in controller.run_once():
                                    pass
                        else:
                            async for _ in controller.run_once():
                                pass
                    if should_fail:
                        assert len(budget_requests) == requests_before
                        continue
                    assert len(budget_requests) == requests_before + 1, scenario
                    sent_images = [
                        part
                        for item in budget_requests[-1]["input"]
                        for part in item.get("content", [])
                        if part.get("type") == "input_image"
                    ]
                    assert len(sent_images) == expected_images, scenario
                    assert len(reads) == expected_images, scenario
                    assert all(
                        path == session_store.artifacts_dir / "current.png"
                        for path in reads
                    )
                    assert all(
                        base64.b64decode(part["image_url"].split(",", 1)[1])
                        == image_bytes
                        for part in sent_images
                    )
                    assert (
                        controller.conversation.to_messages()[: len(originals)]
                        == originals
                    )
            finally:
                session_store.close()

            # Refused images leave the request and the host conversation alike.
            host = Conversation()
            host.append("user", budget_history[0].content, metadata={"turn_index": 1})
            responses_provider.on_context_repair(
                lambda repair: apply_context_repair(host, repair)
            )
            image_cap[0] = 0
            sent_before = len(budget_requests)
            repaired = await responses_provider.chat_complete(host.to_messages())
            assert repaired.content == "bounded"
            assert len(budget_requests) == sent_before + 2
            retried = budget_requests[-1]["input"][0]["content"]
            assert [part["type"] for part in retried] == ["input_text"]
            assert "56 image(s) removed" in retried[0]["text"]
            assert "Exceeded maximum number of images" in retried[0]["text"]
            stored = host.to_messages()[0]["content"]
            assert stored == [{"type": "text", "text": retried[0]["text"]}]
            assert host.get_messages()[0].metadata == {"turn_index": 1}
            host.append("user", "next")
            await responses_provider.chat_complete(host.to_messages())
            assert len(budget_requests) == sent_before + 3
            assert "input_image" not in json.dumps(budget_requests[-1]["input"])
            assert messages_to_dicts(budget_history) == saved_budget_history

            # A proxy that refuses bodies over a byte limit: the provider learns
            # a ceiling and refits the images; the host conversation keeps them.
            body_limit = [1_200_000]
            size_requests = []

            def size_response(request):
                size_requests.append(len(request.content))
                if len(request.content) > body_limit[0]:
                    return httpx.Response(
                        413,
                        text="<html><title>413 Request Entity Too Large</title></html>",
                        headers={"content-type": "text/html"},
                    )
                return httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    content='data: {"type":"response.output_text.delta","delta":"fits"}\n\n'
                    'data: {"type":"response.completed","response":{"status":"completed"}}\n\n',
                )

            previous_client = responses_provider._client
            responses_provider._client = previous_client.with_options(
                http_client=httpx.AsyncClient(
                    transport=httpx.MockTransport(size_response)
                )
            )
            await previous_client.close()
            scans = []
            for seed in range(3):
                pixels = random.Random(seed).randbytes(700 * 700 * 3)
                stream = io.BytesIO()
                Image.frombytes("RGB", (700, 700), pixels).save(stream, "PNG")
                scan = base64.b64encode(stream.getvalue()).decode()
                scans.append(ImagePart(url=f"data:image/png;base64,{scan}"))
            size_host = Conversation()
            size_host.append("user", scans, metadata={"turn_index": 2})
            saved_scans = size_host.to_messages()
            repairs_seen = []
            responses_provider.on_context_repair(repairs_seen.append)
            responses_provider.on_context_repair(
                lambda repair: apply_context_repair(size_host, repair)
            )
            fitted = await responses_provider.chat_complete(size_host.to_messages())
            assert fitted.content == "fits"
            assert len(size_requests) >= 2
            assert size_requests[0] > body_limit[0] >= size_requests[-1]
            assert repairs_seen == []
            assert size_host.to_messages() == saved_scans
            learned = responses_provider.request_ceiling().max_bytes
            assert learned is not None and learned < size_requests[0]
            # The next turn starts under the learned ceiling: one request, no 413.
            sent_before = len(size_requests)
            await responses_provider.chat_complete(size_host.to_messages())
            assert len(size_requests) == sent_before + 1
            assert size_requests[-1] <= body_limit[0]
            # A limit no refit can meet: the images leave request and host alike.
            body_limit[0] = 5_000
            again = await responses_provider.chat_complete(size_host.to_messages())
            assert again.content == "fits"
            assert [(r.kind, r.scope) for r in repairs_seen] == [
                ("strip_media", "newest")
            ]
            stored = size_host.to_messages()[0]["content"]
            assert [part["type"] for part in stored] == ["text"]
            assert "3 image(s) removed" in stored[0]["text"]
            assert "413 Request Entity Too Large" in stored[0]["text"]
            assert size_host.get_messages()[0].metadata == {"turn_index": 2}
        finally:
            await responses_provider.close()

        large_text = "x" * (1024 * 1024 + 1)
        ws_submissions = []

        async def ws_response(socket):
            while len(ws_submissions) < 6:
                turn = len(ws_submissions)
                ws_submissions.append(json.loads(await socket.recv()))
                if turn == 1:
                    await socket.send(
                        json.dumps(
                            {
                                "type": "error",
                                "status": 400,
                                "error": {
                                    "code": "previous_response_not_found",
                                    "message": "cache lost",
                                },
                            }
                        )
                    )
                    continue
                if turn == 2:
                    await socket.send(
                        json.dumps(
                            {
                                "type": "response.created",
                                "response": {"id": "abandoned"},
                            }
                        )
                    )
                    await socket.send(
                        json.dumps(
                            {
                                "type": "response.reasoning_text.delta",
                                "delta": "discarded",
                            }
                        )
                    )
                    await socket.send(
                        json.dumps(
                            {
                                "type": "response.output_item.done",
                                "item": {
                                    "type": "function_call",
                                    "call_id": "discarded",
                                    "name": "must_not_run",
                                    "arguments": "{}",
                                },
                            }
                        )
                    )
                    await socket.close(code=1012, reason="restart")
                    return
                text = large_text if turn == 0 else "continued"
                response_id = f"ws-response-{turn}"
                for offset in range(0, len(text), 512 * 1024):
                    await socket.send(
                        json.dumps(
                            {
                                "type": "response.output_text.delta",
                                "delta": text[offset : offset + 512 * 1024],
                            }
                        )
                    )
                await socket.send(
                    json.dumps(
                        {
                            "type": "response.completed",
                            "response": {
                                "id": response_id,
                                "status": "completed",
                                "output": [
                                    {
                                        "type": "message",
                                        "role": "assistant",
                                        "content": [
                                            {"type": "output_text", "text": text}
                                        ],
                                    }
                                ],
                            },
                        }
                    )
                )
            await socket.wait_closed()

        async with serve(ws_response, "127.0.0.1", 0, max_size=None) as server:
            port = server.sockets[0].getsockname()[1]
            for provider_type in (OpenAIProvider, CodexOAuthProvider):
                ws_submissions.clear()
                source.write_bytes(image_bytes)
                ws_provider = provider_type(
                    api_key="test",
                    model="vision",
                    base_url=f"http://127.0.0.1:{port}/v1",
                    retry_policy={"max_retries": 3, "base_delay": 0, "jitter": 0},
                    extra_body={
                        "websocket_mode": True,
                        "websocket_connection_options": {
                            "max_queue": 1,
                            "ping_timeout": None,
                            "compression": None,
                        },
                    },
                )
                ws_history = messages_to_dicts(
                    [UserMessage([TextPart("Inspect"), ImagePart(url=file_reference)])]
                )
                try:
                    if isinstance(ws_provider, CodexOAuthProvider):
                        await ws_provider.ensure_authenticated()
                    if not hasattr(ws_provider._client.responses, "connect"):
                        continue
                    chunks = [
                        chunk
                        async for chunk in ws_provider.chat(
                            ws_history,
                            extra_body={
                                "websocket_connection_options": {"max_size": 1}
                            },
                        )
                    ]
                    assert "".join(chunks) == large_text
                    assert "websocket_connection_options" not in ws_submissions[0]
                    assert ws_submissions[0]["input"][0]["content"] == [
                        {"type": "input_text", "text": "Inspect"},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/png;base64,{encoded}",
                        },
                    ]
                    ws_history.extend(
                        [
                            {"role": "assistant", "content": large_text},
                            {"role": "user", "content": "Continue"},
                        ]
                    )
                    chunks = [chunk async for chunk in ws_provider.chat(ws_history)]
                    assert chunks == ["continued"]
                    assert len(ws_submissions) == 4
                    assert ws_provider.last_tool_calls == []
                    assert "discarded" not in str(
                        ws_provider.last_assistant_extra_fields
                    )
                    assert ws_submissions[2] == ws_submissions[3]
                    assert ws_submissions[1]["previous_response_id"] == "ws-response-0"
                    assert ws_submissions[1]["input"] == [
                        {
                            "role": "user",
                            "content": [{"type": "input_text", "text": "Continue"}],
                        }
                    ]
                    assert "previous_response_id" not in ws_submissions[2]
                    assert ws_submissions[2]["input"] == [
                        *ws_submissions[0]["input"],
                        {
                            "role": "assistant",
                            "content": [{"type": "output_text", "text": large_text}],
                        },
                        *ws_submissions[1]["input"],
                    ]
                    ws_history.extend(
                        [
                            {"role": "assistant", "content": "continued"},
                            {"role": "user", "content": "Continue again"},
                        ]
                    )
                    assert [chunk async for chunk in ws_provider.chat(ws_history)] == [
                        "continued"
                    ]
                    assert len(ws_submissions) == 5
                    assert ws_submissions[4]["previous_response_id"] == "ws-response-3"
                    assert ws_submissions[4]["input"] == [
                        {
                            "role": "user",
                            "content": [
                                {"type": "input_text", "text": "Continue again"}
                            ],
                        }
                    ]
                    # Required missing media fails before a WS submission.
                    source.unlink()
                    ws_history.extend(
                        [
                            {"role": "assistant", "content": "continued"},
                            {"role": "user", "content": "Continue without the file"},
                        ]
                    )
                    saved_history = json.dumps(ws_history)
                    with pytest.raises(
                        MediaReferenceError, match="Required local media is unavailable"
                    ):
                        _ = [chunk async for chunk in ws_provider.chat(ws_history)]
                    assert len(ws_submissions) == 5
                    assert json.dumps(ws_history) == saved_history
                    without_file = [
                        {**ws_history[0], "content": [ws_history[0]["content"][0]]},
                        *ws_history[1:],
                    ]
                    assert [
                        chunk async for chunk in ws_provider.chat(without_file)
                    ] == ["continued"]
                    assert len(ws_submissions) == 6
                    assert "previous_response_id" not in ws_submissions[5]
                    assert ws_submissions[5]["input"][0]["content"] == [
                        {"type": "input_text", "text": "Inspect"}
                    ]
                    assert file_reference not in json.dumps(ws_submissions[5])
                    assert json.dumps(ws_history) == saved_history
                finally:
                    await ws_provider.close()
                    source.write_bytes(image_bytes)

        # Real controller/tool boundary: discard uncommitted native calls, but
        # never replay text that the parser could already have dispatched.
        for provider_type in (OpenAIProvider, CodexOAuthProvider):
            for mode in ("native", "bracket"):
                submissions = []

                async def tool_response(socket):
                    while True:
                        request = json.loads(await socket.recv())
                        submissions.append(request)
                        attempt = len(submissions)
                        if mode == "bracket":
                            await socket.send(
                                json.dumps(
                                    {
                                        "type": "response.output_text.delta",
                                        "delta": "visible before failure [/scratchpad]@@action=set\n@@key=once\n@@value=kept\n[scratchpad/]",
                                    }
                                )
                            )
                            await socket.close(code=1012, reason="restart")
                            return
                        await socket.send(
                            json.dumps(
                                {
                                    "type": "response.created",
                                    "response": {"id": f"r{attempt}"},
                                }
                            )
                        )
                        if attempt <= 2:
                            await socket.send(
                                json.dumps(
                                    {
                                        "type": "response.output_item.done",
                                        "item": {
                                            "type": "function_call",
                                            "call_id": f"call{attempt}",
                                            "name": "scratchpad",
                                            "arguments": json.dumps(
                                                {
                                                    "action": "set",
                                                    "key": (
                                                        "discarded"
                                                        if attempt == 1
                                                        else "once"
                                                    ),
                                                    "value": "kept",
                                                }
                                            ),
                                        },
                                    }
                                )
                            )
                        else:
                            await socket.send(
                                json.dumps(
                                    {
                                        "type": "response.output_text.delta",
                                        "delta": "recovered",
                                    }
                                )
                            )
                        if attempt == 1:
                            await socket.send(
                                json.dumps(
                                    {
                                        "type": "error",
                                        "status": 400,
                                        "error": {
                                            "code": "websocket_connection_limit_reached",
                                            "message": "expired",
                                        },
                                    }
                                )
                            )
                            await socket.wait_closed()
                            return
                        await socket.send(
                            json.dumps(
                                {
                                    "type": "response.completed",
                                    "response": {
                                        "id": f"r{attempt}",
                                        "status": "completed",
                                        "output": [],
                                    },
                                }
                            )
                        )
                        if attempt == 3:
                            await socket.wait_closed()
                            return

                async with serve(tool_response, "127.0.0.1", 0) as server:
                    port = server.sockets[0].getsockname()[1]
                    provider = provider_type(
                        api_key="test",
                        model="offline",
                        base_url=f"http://127.0.0.1:{port}/v1",
                        websocket_mode=True,
                        retry_policy={"max_retries": 3, "base_delay": 0, "jitter": 0},
                    )
                    config = tmp_path / "ws-tool.yaml"
                    config.write_text(
                        f"name: ws_probe\nsystem_prompt: offline\ntool_format: {mode}\ncontroller: {{outage: false}}\ninput: {{type: none}}\noutput: {{type: stdout}}\ntools: [{{name: scratchpad, type: builtin}}]\n"
                    )
                    queue = asyncio.Queue()
                    async with Terrarium(
                        session_dir=tmp_path / f"ws-{provider_type.__name__}-{mode}"
                    ) as engine:
                        creature = await engine.add_creature(
                            str(config), llm=provider, io="headless", start=True
                        )
                        creature.agent.output_router.add_secondary(
                            StreamOutput("ws_probe", queue, agent=creature.agent)
                        )
                        result = await creature.run(
                            "remember once", timeout=10, raise_on_error=False
                        )
                        assert creature.agent.scratchpad.get("discarded") is None
                        assert creature.agent.scratchpad.get("once") == "kept"
                        assert not any(
                            tool["type"] == "image_generation"
                            for tool in submissions[0].get("tools", [])
                        )
                        assert all(
                            "request_replay" not in tool
                            for tool in submissions[0].get("tools", [])
                        )
                        if mode == "native":
                            assert result.text == "recovered"
                            assert result.ok
                            assert len(submissions) == 3
                            assert submissions[0] == submissions[1]
                        else:
                            assert result.status == "error"
                            assert "visible before failure" in result.text
                            assert len(submissions) == 1
                        frames = []
                        while not queue.empty():
                            frames.append(queue.get_nowait())
                        statuses = [f for f in frames if f["type"] == "model_recovery"]
                        # A slow start tells of the servers it waits for before that.
                        told = [f["phase"] for f in statuses]
                        if told[:2] == ["mcp", None]:
                            told = told[2:]
                        assert told == (
                            ["reconnecting", None] if mode == "native" else []
                        )
                        events = creature.agent.session_store.get_events("ws_probe")
                        assert not any(e["type"] == "model_recovery" for e in events)
                    await provider.close()

    @pytest.mark.timeout(60)
    async def test_dual_form_reasoning_stream_workflow(self, tmp_path):
        """A provider streaming reasoning in two forms per delta, end to end.

        Real ``OpenAIProvider`` over an in-memory HTTP stream: the displayed
        segments come out as one per form (not one per delta), and the next
        request still echoes the full reasoning back to the endpoint without
        leaking the internal segment list onto the wire.
        """
        requests: list[dict[str, Any]] = []
        provider = dual_form_provider(requests=requests)
        history = [SystemMessage("You think."), UserMessage("what is the answer?")]

        reply = "".join([chunk async for chunk in provider.chat(history)])
        assert reply == ANSWER

        fields = provider.last_assistant_extra_fields
        full_text = "".join(REASONING_PIECES)
        assert [
            (s["source"], s["text"])
            for s in reasoning_segments(fields[KT_ASSISTANT_SEGMENTS])
        ] == [("reasoning_content", full_text), ("reasoning_details", full_text)]
        assert fields[KT_ASSISTANT_SEGMENTS][-1] == {"type": "text", "text": ANSWER}

        history += [AssistantMessage(reply, extra_fields=fields), UserMessage("more")]
        "".join([chunk async for chunk in provider.chat(history)])

        echoed = requests[1]["messages"][2]
        assert echoed["reasoning_content"] == full_text
        assert echoed["reasoning_details"] == [
            {"type": "reasoning.text", "index": 0, "text": full_text}
        ]
        assert KT_ASSISTANT_SEGMENTS not in echoed
        await provider.close()

        (tmp_path / "TASK.txt").write_text("PARALLEL_OK", encoding="utf-8")
        (tmp_path / "notes.md").write_text("notes", encoding="utf-8")
        parallel_requests = []
        config = AgentConfig(
            name="parallel",
            tools=[ToolConfigItem(name="glob"), ToolConfigItem(name="read")],
            fork_enabled=False,
        )
        async with Terrarium() as engine:
            worker = await engine.add_creature(
                config,
                llm=await parallel_tool_provider(parallel_requests),
                pwd=tmp_path,
                io="headless",
                session=False,
            )
            assert (await worker.run("inspect files", timeout=10)).text == "PARALLEL_OK"
            serialized = worker.agent.controller.conversation.to_json()
            snapshot = worker.agent.controller.conversation.snapshot_messages()
            assistant = next(m for m in snapshot if m.get("tool_calls"))
            assert [c["id"] for c in assistant["tool_calls"]] == [
                c["id"] for c in RECORDED_CALLS
            ]
            assert assistant["_kt_tool_call_extra"] == {
                RECORDED_CALLS[0]["id"]: RECORDED_CALLS[0]["extra_content"]
            }
            assert (await worker.run("continue", timeout=10)).text == "PARALLEL_OK"
            worker.agent.controller.conversation.clear()
            for message in Conversation.from_json(serialized).get_messages():
                worker.agent.controller.conversation.append_message(message)
            assert (await worker.run("restored", timeout=10)).text == "PARALLEL_OK"
        assert len(parallel_requests) == 4

        # A declined answer: its text stays, its tool call never runs, and the
        # next turn of the same creature works.
        declined_requests: list[dict[str, Any]] = []
        declining = await chat_provider(
            [
                {
                    "content": "Let me ",
                    "tool_calls": [TOOL_CALL],
                    "refusal": "It could cause harm.",
                    "finish_reason": "content_filter",
                    "native_finish_reason": "refusal",
                },
                {"content": "Fine.", "finish_reason": "stop"},
            ],
            declined_requests,
        )
        async with Terrarium(session_dir=tmp_path / "declined") as engine:
            worker = await engine.add_creature(
                AgentConfig(name="declined", tools=[ToolConfigItem(name="scratchpad")]),
                llm=declining,
                pwd=tmp_path,
                io="headless",
            )
            declined = await worker.run("first", timeout=10, raise_on_error=False)
            assert declined.status == "error" and declined.text == "Let me "
            assert worker.agent.scratchpad.get("ran") is None
            assert len(declined_requests) == 1
            events = worker.agent.session_store.get_events("declined")
            notice = next(e for e in events if e["type"] == "processing_error")
            assert "It could cause harm." in notice["error"]
            assert notice["response_outcome"]["reason"] == "content_filter"
            assert (await worker.run("second", timeout=10)).text == "Fine."
            assert [
                (m["role"], m["content"], "tool_calls" in m)
                for m in declined_requests[1]["messages"]
                if m["role"] != "system"
            ] == [
                ("user", "first", False),
                ("assistant", "Let me ", False),
                ("user", "second", False),
            ]

    @pytest.mark.timeout(60)
    async def test_anthropic_sampling_parameters_workflow(self):
        """Settings reach the Anthropic wire only for models that accept them.

        Real ``AnthropicProvider`` and SDK 1.x client over an in-memory ``httpx2``
        transport. The SDK no longer takes ``temperature``/``top_p``/``top_k`` as
        keyword arguments, so they must travel in ``extra_body``; models that
        reject them must not receive them at all. Turned-off thinking becomes low
        effort on a model that always thinks, and a request declined after a
        complete tool call raises without that call.
        """
        history = [SystemMessage("s"), UserMessage("q")]
        sampling = {"top_p": 0.9, "top_k": 5, "custom_flag": True}

        async def send(model, *, stream, **kwargs):
            wire: list[dict[str, Any]] = []
            provider = anthropic_provider(
                model, wire, temperature=0.7, extra_body=dict(sampling)
            )
            if stream:
                reply = "".join([c async for c in provider.chat(history, **kwargs)])
            else:
                reply = (await provider.chat_complete(history, **kwargs)).content
            assert reply == ANTHROPIC_ANSWER
            return wire[0]

        for stream in (True, False):
            accepting = await send("claude-sonnet-4-6", stream=stream)
            assert (
                accepting["temperature"],
                accepting["top_p"],
                accepting["top_k"],
            ) == (
                0.7,
                0.9,
                5,
            )
            assert accepting["custom_flag"] is True

            overridden = await send("claude-haiku-4-5", stream=stream, temperature=0.2)
            assert overridden["temperature"] == 0.2

            for rejecting in (
                "claude-opus-4-7",
                "claude-opus-4-8",
                "claude-opus-5-5",
                "claude-opus-5-6",
                "claude-sonnet-5",
                "claude-sonnet-5-5",
                "claude-sonnet-5-6",
                "claude-haiku-5-5",
                "claude-fable-5-1",
            ):
                body = await send(rejecting, stream=stream)
                assert not {"temperature", "top_p", "top_k"} & set(body), rejecting
                assert body["custom_flag"] is True

            other_vendor = await send("kimi-for-coding", stream=stream)
            assert (other_vendor["temperature"], other_vendor["top_p"]) == (0.7, 0.9)

            wire: list[dict[str, Any]] = []
            call = {"type": "tool_use", "id": "t1", "name": "bash", "input": {}}
            thinking_off = anthropic_provider(
                "claude-sonnet-5-5",
                wire,
                outcome={
                    "stop_reason": "refusal",
                    "stop_details": {"type": "refusal", "category": "bio"},
                    "content": [call],
                },
                extra_body={"thinking": {"type": "between_tools"}},
            )
            for provider in (
                thinking_off,
                thinking_off.with_model("claude-sonnet-5-6"),
            ):
                with pytest.raises(UnusableResponseError, match="declined") as declined:
                    if stream:
                        [c async for c in provider.chat(history)]
                    else:
                        await provider.chat_complete(history)
                assert declined.value.category == "bio"
                assert provider.last_tool_calls == []
            assert wire[0]["thinking"] == {"type": "between_tools"}
            assert "output_config" not in wire[0]
            assert wire[1]["thinking"] == {"type": "adaptive"}
            assert wire[1]["output_config"] == {"effort": "low"}

    def test_api_key_storage_and_resolution_workflow(self):
        """Store + retrieve an API key, then assert the resolver override.

        ``bootstrap/llm.py`` calls ``get_api_key(provider)`` to find the
        credential for a resolved profile. This workflow drives the full
        ``api_keys`` surface: save to the real YAML file, retrieve by
        provider name AND by env-var name (the normalization path),
        confirm the env-var fallback, then install a process-wide
        resolver and confirm it becomes authoritative (worker mode).
        """
        # 1. Nothing stored yet.
        assert get_api_key("openai") == ""

        # 2. Save a key for a provider, retrieve it back exactly.
        ak.save_api_key("openai", "sk-test-openai-key")
        assert get_api_key("openai") == "sk-test-openai-key"
        # Retrieval also works by the env-var NAME (normalized to provider).
        assert get_api_key("OPENAI_API_KEY") == "sk-test-openai-key"

        # 3. Masked listing never exposes the full secret.
        assert ak.list_api_keys() == {"openai": "sk-t...-key"}

        # 4. A provider with no stored key falls back to the env var.
        import os

        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-from-env"
        try:
            assert get_api_key("anthropic") == "sk-ant-from-env"
        finally:
            del os.environ["ANTHROPIC_API_KEY"]
        assert get_api_key("anthropic") == ""

        # 5. Worker mode: a registered resolver is AUTHORITATIVE. It is
        #    consulted before the file/env, and a resolver MISS returns ""
        #    immediately — the worker's own file is intentionally ignored.
        ak.register_api_key_resolver(
            lambda provider: "sk-host-key" if provider == "openai" else ""
        )
        try:
            assert get_api_key("openai") == "sk-host-key"
            # openai HAS a stored file key, but the resolver still wins.
            assert get_api_key("anthropic") == ""
        finally:
            ak.clear_api_key_resolver()

        # 6. After clearing the resolver, the file-backed key is visible again.
        assert get_api_key("openai") == "sk-test-openai-key"

        # 7. A SHORT key (<= 8 chars) is masked as ``****`` in the
        #    listing, never partially exposed.
        ak.save_api_key("gemini", "short")
        masked = ak.list_api_keys()
        assert masked["gemini"] == "****"
        assert masked["openai"] == "sk-t...-key"

        # 8. A corrupt api_keys file -> load degrades to ``{}`` (no
        #    crash); ``get_api_key`` then falls straight through to env.
        ak.keys_path().write_text("{not: valid: yaml: [", encoding="utf-8")
        assert ak.stored_keys() == {}
        assert get_api_key("openai") == ""  # nothing stored, no env var
        # A file whose YAML is valid but NOT a dict also degrades to {}.
        ak.keys_path().write_text("- just\n- a\n- list\n", encoding="utf-8")
        assert ak.stored_keys() == {}


# ---------------------------------------------------------------------------
# Minimal sub-agent stand-in — build_tool_schemas only reads ``.description``.
# ---------------------------------------------------------------------------


class _FakeSubAgent:
    """Deterministic stand-in for a registered sub-agent.

    ``build_tool_schemas`` only touches ``description`` on sub-agents; a
    full ``SubAgent`` would drag in an LLM provider, so this is the
    correct seam to fake — it stands in for a config-only collaborator,
    not for the unit under test.
    """

    def __init__(self, description: str) -> None:
        self.description = description
