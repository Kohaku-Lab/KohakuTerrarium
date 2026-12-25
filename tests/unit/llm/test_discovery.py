"""Provider catalogs through real profile stores and in-memory HTTP."""

import asyncio
import json
import re
import sys
import time

import httpx
import pytest

from kohakuterrarium.llm import discovery_words as words
from kohakuterrarium.llm.discovery import (
    DiscoveredModel,
    ModelDiscoveryError,
    discover_models,
    is_chat_model,
    suggested_presets,
    supports_discovery,
)
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import get_existing_key
from kohakuterrarium.studio.identity.llm.backends import list_backends, remove_backend
from tests.unit._fakes.package_backend import (
    PROVIDER_SOURCE,
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


def _told(sentence, **values):
    """The pattern of an error that says ``sentence``."""
    return re.escape(sentence.format(**values))


def _empty_registry(request):
    """A models.dev transport that answers with an empty index.

    Tests that exercise the provider catalog, not the registry, still pass
    one so a forgotten mock fails loudly instead of reaching models.dev
    through the un-transported registry load.
    """
    return httpx.Response(200, json={})


async def test_provider_failures_do_not_become_empty_results():
    with pytest.raises(ModelDiscoveryError, match=_told(words.UNKNOWN, name="unknown")):
        await discover_models("unknown")
    save_backend(LLMBackend(name="no-url", backend_type="openai", base_url=""))
    with pytest.raises(
        ModelDiscoveryError, match=_told(words.NOT_OFFERED, name="no-url")
    ):
        await discover_models("no-url")
    with pytest.raises(ModelDiscoveryError, match=_told(words.NO_KEY, name="deepseek")):
        await discover_models("deepseek")
    save_api_key("deepseek", "example")
    for status, data, reason, answered in (
        (
            403,
            {"message": "example may not"},
            words.NO_ACCESS,
            "HTTP 403 · *** may not",
        ),
        (404, {"error": "no such page"}, words.NO_LIST, "HTTP 404 · no such page"),
        (400, {"odd": 1}, words.REFUSED, 'HTTP 400 · {"odd":1}'),
        (503, {}, words.LATER, "HTTP 503 · {}"),
        (200, {"success": False, "message": "no"}, words.REFUSED, "no"),
        (200, [], words.UNREADABLE, "[]"),
        (200, {}, words.UNREADABLE, "{}"),
        (200, {"data": [{"a": 1}]}, words.UNREADABLE, '{"a": 1}'),
    ):
        with pytest.raises(ModelDiscoveryError) as error:
            await discover_models(
                "deepseek",
                transport=httpx.MockTransport(
                    lambda req: httpx.Response(status, json=data)
                ),
            )
        said = words.ANSWERED.format(said=answered)
        assert str(error.value) == f"{reason}\n{said}"

    def offline(request):
        raise httpx.ConnectError("private address")

    with pytest.raises(ModelDiscoveryError, match="api.deepseek.com cannot be reached"):
        await discover_models("deepseek", transport=httpx.MockTransport(offline))
    assert (
        await discover_models(
            "deepseek",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"data": []})
            ),
        )
        == []
    )


async def test_qwen_region_and_paginated_text_models():
    backend = load_backends()["qwen"]
    backend.base_url = (
        "https://llm-team.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
    )
    save_backend(backend)
    save_api_key("qwen", "region-key")
    pages = []

    def respond(req):
        assert req.url.host == "llm-team.ap-southeast-1.maas.aliyuncs.com"
        assert req.url.path == "/api/v1/models"
        assert req.headers["authorization"] == "Bearer region-key"
        assert req.url.params["capabilities"] == "TG"
        page = int(req.url.params["page_no"])
        pages.append(page)
        rows = (
            [
                {
                    "model": "qwen-one",
                    "provider": "qwen",
                    "capabilities": ["TG"],
                    "model_info": {"context_window": 96000, "max_output_tokens": 4000},
                    "inference_metadata": {"response_modality": ["Text"]},
                },
                {"model": "embed", "capabilities": ["TR"]},
            ]
            if page == 1
            else [{"model": "other", "provider": "other"}, {"model": "qwen-two"}]
        )
        return httpx.Response(
            200, json={"output": {"page_no": page, "total": 4, "models": rows}}
        )

    assert await discover_models("qwen", transport=httpx.MockTransport(respond)) == [
        DiscoveredModel(
            "qwen-one", "qwen-one", 96000, 4000, output_modalities=("text",)
        ),
        DiscoveredModel("qwen-two", "qwen-two"),
    ]
    assert pages == [1, 2]
    with pytest.raises(ModelDiscoveryError, match=_told(words.INCOMPLETE)):
        await discover_models(
            "qwen",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={"output": {"total": 5, "models": [{"model": "duplicate"}]}},
                )
            ),
        )


async def test_go_public_and_workspace_catalogs_use_separate_credentials():
    requests = []

    def respond(req):
        assert str(req.url) == "https://opencode.ai/inference/go/v1/models"
        requests.append(req.headers.get("authorization"))
        row = {
            "id": "deepseek-go",
            "name": "DeepSeek",
            "type": "chat",
            "limit": {"context": 64000},
            "modalities": {"input": ["text"]},
            "capabilities": {"reasoning": {"effort": ["high"]}},
        }
        return httpx.Response(200, json={"data": [row, row, {"type": "image"}]})

    transport = httpx.MockTransport(respond)
    save_api_key("deepseek", "different-provider")
    assert await discover_models("opencode-go", transport=transport) == [
        DiscoveredModel(
            "deepseek-go",
            "DeepSeek",
            64000,
            input_modalities=("text",),
            reasoning_levels=("high",),
        )
    ]
    save_api_key("opencode-go", "workspace")
    await discover_models("opencode-go", transport=transport)
    assert requests == [None, "Bearer workspace"]


async def test_named_alias_reads_its_own_key_and_catalog():
    backend = load_backends()["deepseek"]
    backend.name = "work-deepseek"
    backend.api_key_env = "WORK_DEEPSEEK_KEY"
    save_backend(backend)
    save_api_key("work-deepseek", "work-only")

    def reply(request):
        assert request.headers["authorization"] == "Bearer work-only"
        return httpx.Response(200, json={"data": [{"id": "work-model"}]})

    assert await discover_models(
        "work-deepseek", transport=httpx.MockTransport(reply)
    ) == [DiscoveredModel("work-model", "work-model")]


async def test_mimo_lists_current_chat_models_using_its_api_key():
    with pytest.raises(ModelDiscoveryError, match="settings of the provider"):
        await discover_models("mimo")
    save_api_key("mimo", "mimo-only")

    def reply(req):
        assert str(req.url) == "https://api.xiaomimimo.com/v1/models"
        assert req.headers["api-key"] == "mimo-only"
        assert "authorization" not in req.headers
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": name}
                    for name in (
                        "mimo-v2.6-flash",
                        "mimo-v2.6-pro",
                        "mimo-v2.5-tts-voiceclone",
                        "mimo-v2.5-asr",
                        "future-chat-model",
                    )
                ]
            },
        )

    models = await discover_models("mimo", transport=httpx.MockTransport(reply))
    assert [model.id for model in models] == [
        "mimo-v2.6-flash",
        "mimo-v2.6-pro",
        "future-chat-model",
    ]


async def test_qwen_rejects_malformed_capabilities():
    save_api_key("qwen", "test")
    payload = {
        "output": {"total": 1, "models": [{"model": "broken", "capabilities": None}]}
    }
    with pytest.raises(ModelDiscoveryError, match=_told(words.UNREADABLE)):
        await discover_models(
            "qwen",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json=payload)
            ),
        )


def test_existing_user_backend_named_deepseek_keeps_custom_provider_controls():
    from_record = load_backends()["deepseek"]
    from_record.base_url = "https://example.com/private/v1"
    from_record.api_key_env = "CUSTOM_KEY"
    save_backend(from_record)
    row = next(r for r in list_backends() if r["name"] == "deepseek")
    assert row["source"] == "user" and not row["built_in"]
    assert remove_backend("deepseek")
    assert load_backends()["deepseek"].base_url == "https://api.deepseek.com"


async def test_package_opt_in_and_scoped_snapshot_template(kt_home):
    module = install_backend_package(
        kt_home,
        "demo",
        [
            dict(
                echo_backend(credentials="external", model_discovery=True),
                **{"class": "CatalogProvider"},
            )
        ],
        source=PROVIDER_SOURCE + """
from kohakuterrarium.llm.discovery import DiscoveredModel
class CatalogProvider(EchoProvider):
    @classmethod
    async def discover_models(cls, backend):
        assert backend.name == "echo"
        return [
            DiscoveredModel("team-model-2026-11-01", max_context=16000),
            DiscoveredModel(
                "team-model-3",
                max_context=32000,
                preset={
                    "reasoning_effort": "deep",
                    "variation_groups": {
                        "effort": {"deep": {"extra_body.effort": "deep"}}
                    },
                },
            ),
            DiscoveredModel(
                "team-model-4", preset={"variation_groups": {"x": {"y": {"model": 1}}}}
            ),
        ]
""",
        presets=[
            {
                "provider": "echo",
                "name": "team-model",
                "model": "team-model",
                "max_context": 64000,
                "max_output": 4000,
            },
            {
                "provider": "echo",
                "name": "team-model-2",
                "model": "team-model-2",
                "max_context": 48000,
                "reasoning_effort": "quick",
            },
            {"provider": "qwen", "name": "other", "model": "other", "max_output": 9000},
        ],
    )
    assert supports_discovery(load_backends()["echo"])
    assert module not in sys.modules
    models = await discover_models("echo")
    assert module in sys.modules
    snapshot, suggested, invalid, other = suggested_presets(
        "echo", [*models, DiscoveredModel("other-20261101")]
    )
    assert snapshot["model"] == models[0].id
    assert snapshot["max_context"] == 16000 and snapshot["max_output"] == 4000
    assert "max_output" not in other
    # A package's suggested fields win over the inherited sibling's.
    assert suggested["reasoning_effort"] == "deep"
    assert suggested["variation_groups"] == {
        "effort": {"deep": {"extra_body.effort": "deep"}}
    }
    # The sibling's 48000 budget wins, and the recorded window now covers
    # it (never below the operating budget the draft uses).
    assert (suggested["max_context"], suggested["context_window"]) == (
        48000,
        48000,
    )
    # An invalid suggestion is dropped; the draft inferred from team-model-2 remains.
    assert invalid == {
        "provider": "echo",
        "name": "team-model-4",
        "model": "team-model-4",
        "max_context": 48000,
        "context_window": 48000,
        "reasoning_effort": "quick",
    }


@pytest.mark.parametrize(
    "line", ['raise RuntimeError("private secret")', "return [DiscoveredModel(123)]"]
)
async def test_package_discovery_failure_is_display_safe(kt_home, line):
    install_backend_package(
        kt_home,
        "demo",
        [dict(echo_backend(model_discovery=True), **{"class": "CatalogProvider"})],
        source=PROVIDER_SOURCE
        + "\nfrom kohakuterrarium.llm.discovery import DiscoveredModel\nclass CatalogProvider(EchoProvider):\n    @classmethod\n    async def discover_models(cls, backend):\n        "
        + line,
    )
    with pytest.raises(ModelDiscoveryError, match="package") as exc:
        await discover_models("echo")
    assert "secret" not in str(exc.value)


def test_empty_legacy_endpoint_keeps_provider_settings_available():
    backend = LLMBackend.from_dict(
        "local", {"backend_type": "openai", "base_url": None}
    )
    assert not supports_discovery(backend)


async def test_qwen_pagination_counts_provider_rows_before_deduplication():
    save_api_key("qwen", "region-key")
    pages = [
        [{"model": "same"}, {"model": "first"}],
        [{"model": "same"}, {"model": "second"}],
    ]

    def reply(request):
        n = int(request.url.params["page_no"])
        rows = pages[n - 1] if n <= len(pages) else []
        return httpx.Response(
            200, json={"output": {"total": 4, "page_no": n, "models": rows}}
        )

    models = await discover_models("qwen", transport=httpx.MockTransport(reply))
    assert [m.id for m in models] == ["same", "first", "second"]


def test_qwen_reads_only_the_credential_configured_for_its_backend(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "official")
    assert get_existing_key("qwen") == "official"
    backend = load_backends()["qwen"]
    backend.base_url = "https://example.invalid/v1"
    backend.api_key_env = "TEAM_KEY"
    save_backend(backend)
    assert not get_existing_key("qwen")
    assert not next(
        row["available"] for row in list_backends() if row["name"] == "qwen"
    )
    monkeypatch.setenv("TEAM_KEY", "custom")
    assert get_existing_key("qwen") == "custom"


async def test_catalog_expands_stored_key_reference(monkeypatch):
    monkeypatch.setenv("DS_LOCAL_KEY", "resolved")
    save_api_key("deepseek", "${DS_LOCAL_KEY}")

    def reply(req):
        assert req.headers["authorization"] == "Bearer resolved"
        return httpx.Response(200, json={"data": []})

    assert await discover_models("deepseek", transport=httpx.MockTransport(reply)) == []


async def test_custom_catalog_refresh_reads_only_configured_endpoint(monkeypatch):
    save_backend(
        LLMBackend("deepseek", "openai", "https://team.example/api/v1", "TEAM_KEY")
    )
    monkeypatch.setenv("DEEPSEEK_API_KEY", "unrelated-official")
    with pytest.raises(ModelDiscoveryError, match="settings of the provider"):
        await discover_models("deepseek")
    monkeypatch.setenv("TEAM_KEY", "team-only")
    pages = [["old", "step-asr"], ["new", "step-tts-mini"]]

    def respond(request):
        assert str(request.url) == "https://team.example/api/v1/models"
        assert request.headers["authorization"] == "Bearer team-only"
        return httpx.Response(
            200, json={"data": [{"id": model} for model in pages.pop(0)]}
        )

    transport = httpx.MockTransport(respond)
    for expected in ("old", "new"):
        assert [
            m.id
            for m in await discover_models(
                "deepseek", transport=transport, registry_transport=_empty_registry
            )
        ] == [expected]


async def test_anonymous_local_catalog_and_unsupported_endpoint(monkeypatch):
    save_backend(LLMBackend("local", "openai", "http://localhost:11434/v1"))
    monkeypatch.setenv("local", "irrelevant-environment-value")

    def respond(request):
        assert "authorization" not in request.headers
        return httpx.Response(404, json={"error": "no such page"})

    with pytest.raises(ModelDiscoveryError, match=_told(words.NO_LIST)):
        await discover_models("local", transport=httpx.MockTransport(respond))


async def test_anthropic_and_gemini_read_every_page():
    for name in ("anthropic", "gemini"):
        save_api_key(name, "private")
        seen = []

        def respond(req):
            seen.append(req.url)
            if name == "anthropic":
                assert (
                    req.headers["x-api-key"] == "private"
                    and "anthropic-version" in req.headers
                )
                assert req.url.path == "/v1/models"
                if len(seen) == 1:
                    return httpx.Response(
                        200,
                        json={
                            "data": [
                                {
                                    "id": "a",
                                    "display_name": "Alpha",
                                    "max_input_tokens": 10000,
                                }
                            ],
                            "has_more": True,
                            "last_id": "a",
                        },
                    )
                assert req.url.params["after_id"] == "a"
                return httpx.Response(
                    200, json={"data": [{"id": "b"}], "has_more": False}
                )
            assert (
                req.headers["x-goog-api-key"] == "private"
                and req.url.path == "/v1beta/models"
            )
            if len(seen) == 1:
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "models/a",
                                "displayName": "Alpha",
                                "inputTokenLimit": 10000,
                                "supportedGenerationMethods": ["generateContent"],
                            },
                            {
                                "name": "models/embedding",
                                "supportedGenerationMethods": ["embedContent"],
                            },
                        ],
                        "nextPageToken": "opaque",
                    },
                )
            assert req.url.params["pageToken"] == "opaque"
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "models/b",
                            "supportedGenerationMethods": ["generateContent"],
                        }
                    ]
                },
            )

        models = await discover_models(name, transport=httpx.MockTransport(respond))
        assert [(m.id, m.name, m.max_context) for m in models] == [
            ("a", "Alpha", 10000),
            ("b", "b", None),
        ]
        assert len(seen) == 2
    with pytest.raises(ModelDiscoveryError, match=_told(words.INCOMPLETE)):
        await discover_models(
            "anthropic",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200, json={"data": [], "has_more": True, "last_id": "same"}
                )
            ),
        )


async def test_openrouter_catalog_respects_account_and_output_modality():
    requests = []

    def respond(req):
        requests.append((req.url.path, req.headers.get("authorization")))
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "org/new",
                        "name": "New",
                        "architecture": {"output_modalities": ["text"]},
                        "context_length": 12345,
                        "top_provider": {"max_completion_tokens": 1000},
                    },
                    {
                        "id": "org/thinker",
                        "architecture": {"output_modalities": ["text"]},
                        "supported_parameters": ["tools", "reasoning"],
                    },
                    {
                        "id": "org/image",
                        "architecture": {"output_modalities": ["image"]},
                    },
                ]
            },
        )

    for key in ("", "workspace"):
        save_api_key("openrouter", key)
        models = await discover_models(
            "openrouter", transport=httpx.MockTransport(respond)
        )
        assert models == [
            DiscoveredModel("org/new", "New", 12345, 1000, output_modalities=("text",)),
            DiscoveredModel(
                "org/thinker",
                "org/thinker",
                output_modalities=("text",),
                reasoning_levels=("low", "medium", "high"),
            ),
        ]
    assert requests == [
        ("/api/v1/models", None),
        ("/api/v1/models/user", "Bearer workspace"),
    ]


@pytest.mark.parametrize(
    ("facts", "levels", "default"),
    [
        (
            {
                "mandatory": False,
                "default_enabled": True,
                "supported_efforts": ["max", "high", "low", "none"],
                "default_effort": "high",
            },
            ["none", "low", "high", "max"],
            "high",
        ),
        (
            {
                "mandatory": True,
                "supported_efforts": ["future", "high", "low"],
                "default_effort": "low",
            },
            ["low", "high", "future"],
            "low",
        ),
        # Thinking is off unless asked for: no level is written for the user.
        (
            {
                "mandatory": False,
                "default_enabled": False,
                "supported_efforts": ["high", "none"],
                "default_effort": "high",
            },
            ["none", "high"],
            None,
        ),
        ({"mandatory": False}, ["none", "low", "medium", "high"], None),
        ({"mandatory": True}, ["low", "medium", "high"], None),
        (None, ["low", "medium", "high"], None),
    ],
)
async def test_an_openrouter_preset_offers_the_levels_of_its_model(
    facts, levels, default
):
    row = {
        "id": "org/thinker",
        "supported_parameters": ["reasoning"],
        "reasoning": facts,
    }
    models = await discover_models(
        "openrouter",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"data": [row]})
        ),
    )
    (draft,) = suggested_presets("openrouter", models)
    options = draft["variation_groups"]["reasoning"]
    assert options == {
        level: {"extra_body.reasoning.effort": level} for level in levels
    }
    assert list(options) == levels
    chosen = {"reasoning": {"effort": default}} if default else None
    assert draft.get("extra_body") == chosen


async def test_subscription_catalog_uses_its_own_login(kt_home, monkeypatch):
    (kt_home / "codex-auth.json").write_text(
        json.dumps(
            {
                "access_token": "codex-login",
                "account_id": "account",
                "expires_at": time.time() + 3600,
            }
        )
    )

    def codex(req):
        assert (
            req.url.host == "chatgpt.com"
            and req.url.path == "/backend-api/codex/models"
        )
        assert (
            req.headers["authorization"] == "Bearer codex-login"
            and req.headers["ChatGPT-Account-ID"] == "account"
        )
        return httpx.Response(
            200,
            json={
                "models": [
                    {"slug": "off", "visibility": "hide"},
                    {
                        "slug": "new",
                        "display_name": "New",
                        "context_window": 8192,
                        "supported_reasoning_levels": [{"effort": "medium"}],
                    },
                ]
            },
        )

    assert await discover_models(
        "codex",
        transport=httpx.MockTransport(codex),
        registry_transport=_empty_registry,
    ) == [DiscoveredModel("new", "New", reasoning_levels=("medium",))]
    login_consent.allow(login_consent.OPENCODE)
    grok_file = kt_home / "grok-login.json"
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(grok_file))
    with pytest.raises(ModelDiscoveryError, match=_told(words.NO_GROK)):
        await discover_models("grok-subscription")
    grok_file.write_text(json.dumps({"xai": {"access": "grok-login"}}))

    def grok(req):
        assert (
            str(req.url) == "https://api.x.ai/v1/models"
            and req.headers["authorization"] == "Bearer grok-login"
        )
        return httpx.Response(200, json={"data": [{"id": "future-grok"}]})

    assert [
        m.id
        for m in await discover_models(
            "grok-subscription", transport=httpx.MockTransport(grok)
        )
    ] == ["future-grok"]


@pytest.mark.parametrize("status", [401, 403, 500])
async def test_grok_catalog_tries_alternate_login_only_on_401(
    kt_home, monkeypatch, status
):
    grok_home = kt_home / "grok"
    grok_home.mkdir()
    monkeypatch.setenv("GROK_HOME", str(grok_home))
    login_consent.allow(login_consent.GROK_CLI)
    login_consent.allow(login_consent.OPENCODE)
    (grok_home / "auth.json").write_text(
        json.dumps({"access_token": "first", "expires_at": time.time() + 86400})
    )
    opencode = kt_home / "opencode.json"
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))
    opencode.write_text(json.dumps({"xai": {"access": "second"}}))
    monkeypatch.setenv("PATH", "")
    hosts = []

    def reply(req):
        hosts.append(req.url.host)
        if req.url.host == "api.x.ai":
            assert req.headers["authorization"] == "Bearer second"
            return httpx.Response(200, json={"data": [{"id": "grok-test"}]})
        assert req.headers["authorization"] == "Bearer first"
        return httpx.Response(status)

    call = discover_models("grok-subscription", transport=httpx.MockTransport(reply))
    if status == 401:
        assert [m.id for m in await call] == ["grok-test"]
        assert hosts == ["cli-chat-proxy.grok.com", "api.x.ai"]
    else:
        with pytest.raises(ModelDiscoveryError, match=f"HTTP {status}"):
            await call
        assert hosts == ["cli-chat-proxy.grok.com"]


async def test_custom_endpoint_hides_dedicated_media_models_without_modalities():
    save_backend(
        LLMBackend("magic-relay", "codex", "https://relay.example/v1", "RELAY_KEY")
    )
    save_api_key("magic-relay", "secret")

    def reply(_request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": name}
                    for name in (
                        "gpt-6.1-sol",
                        "openai/gpt-5-image",
                        "google/gemini-3-pro-image",
                        "gemini-2.5-flash-image",
                        "gpt-image-2",
                        "gpt-image-2.6-sunburst",
                        "codex/gpt-image-2.5",
                        "azure-gpt-image-1",
                        "gpt-image:latest",
                        "dall-e-3",
                        "grok-imagine-image-2.0",
                        "imagen-3.0-generate-002",
                        "veo-2.0",
                        "sora-2",
                        "whisper-1",
                    )
                ]
            },
        )

    models = await discover_models(
        "magic-relay",
        transport=httpx.MockTransport(reply),
        registry_transport=_empty_registry,
    )
    assert [model.id for model in models] == [
        "gpt-6.1-sol",
        "openai/gpt-5-image",
        "google/gemini-3-pro-image",
        "gemini-2.5-flash-image",
    ]


async def test_id_only_custom_endpoint_is_filled_from_registry():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        assert str(request.url) == "https://relay.example/v1/models"
        return httpx.Response(200, json={"data": [{"id": "gpt-6.3-astra"}]})

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "gpt-6.3-astra": {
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
    )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    (model,) = models
    assert model.max_context == 922000
    assert model.max_output == 128000  # from the registry
    assert model.input_modalities == ("text", "image")
    assert model.output_modalities == ("text",)
    assert model.reasoning_levels == ("low", "high")


async def test_registry_values_beat_endpoint_reported_fields():
    """models.dev values take priority over endpoint-reported ones."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "gpt-6.3-astra",
                        "context_window": 100000,
                        "max_output_tokens": 4096,
                        "input_modalities": ["audio"],
                        "output_modalities": ["text"],
                        "effort": {"supported_levels": ["medium"]},
                    }
                ]
            },
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "gpt-6.3-astra": {
                            "limit": {
                                "context": 1050000,
                                "input": 922000,
                                "output": 99000,
                            },
                            "modalities": {
                                "input": ["text", "image", "pdf"],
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
    )

    (model,) = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    assert model.max_context == 1050000  # the registry beats 100000
    assert model.max_output == 99000  # the registry beats 4096
    assert model.input_modalities == ("text", "image", "pdf")  # beats audio
    assert model.reasoning_levels == ("low", "high")  # beats medium
    assert model.registry_fields == {
        "max_context",
        "max_output",
        "input_modalities",
        "output_modalities",
        "reasoning_levels",
    }


async def test_prefixed_id_matches_registry_entry():
    save_backend(LLMBackend("relay", "codex", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "google/gemini-4-carbon"}]})

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "google": {
                    "models": {
                        "gemini-4-carbon": {
                            "limit": {"context": 1048576, "output": 32768},
                            "modalities": {
                                "input": ["text", "video"],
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
    )

    (model,) = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    assert model.max_context == 1048576
    assert model.input_modalities == ("text", "video")


async def test_unknown_model_stays_as_reported():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "private-model"}]})

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200, json={"openai": {"models": {"gpt-6.3-astra": {"limit": {}}}}}
        )
    )

    (model,) = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    assert model.id == "private-model"
    assert model.max_context is None
    assert model.reasoning_levels == ()


async def test_official_openai_endpoint_never_touches_models_dev():
    save_backend(
        LLMBackend("official", "openai", "https://api.openai.com/v1", "OPENAI_API_KEY")
    )
    save_api_key("official", "secret")

    registry_calls = {"n": 0}

    def registry(request):
        registry_calls["n"] += 1
        return httpx.Response(200, json={})

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "gpt-6.3-astra",
                        "context_window": 922000,
                        "max_output_tokens": 128000,
                        "input_modalities": ["text"],
                        "output_modalities": ["text"],
                        "supported_reasoning_levels": ["low", "high"],
                    }
                ]
            },
        )

    models = await discover_models(
        "official",
        transport=httpx.MockTransport(endpoint),
        registry_transport=httpx.MockTransport(registry),
    )
    assert registry_calls["n"] == 0
    assert models[0].max_context == 922000


async def test_registry_failure_leaves_models_untouched():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "gpt-6.3-astra"}]})

    def refuse(request):
        raise httpx.ConnectError("models.dev unreachable")

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=httpx.MockTransport(refuse),
    )
    (model,) = models
    assert model.id == "gpt-6.3-astra"
    assert model.max_context is None


async def test_provider_credentials_do_not_reach_models_dev():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "gpt-6.3-astra"}]})

    seen = {}

    def registry(request):
        seen["authorization"] = request.headers.get("authorization")
        seen["url"] = str(request.url)
        return httpx.Response(200, json={})

    await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=httpx.MockTransport(registry),
    )
    assert seen["url"] == "https://models.dev/api.json"
    assert seen["authorization"] is None


async def test_registry_levels_fallback_behind_builtin_group():
    """A model KT knows keeps its builtin reasoning, registry or not."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "gpt-6.2-astra"}]})

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "gpt-6.2-astra": {
                            "limit": {"context": 922000},
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["weird", "custom"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    (model,) = models
    # The registry filled context and levels on the discovered model...
    assert model.max_context == 922000
    assert model.reasoning_levels == ("weird", "custom")
    assert model.registry_fields == frozenset({"max_context", "reasoning_levels"})
    # ...but the preset draft keeps the builtin group (with its default),
    # exactly as when the registry did not exist.
    (draft,) = suggested_presets("relay", [model])
    groups = draft["variation_groups"]["reasoning"]
    assert "low" in groups and "high" in groups and "xhigh" in groups
    assert "weird" not in groups
    assert draft["extra_body"] == {"reasoning": {"effort": "xhigh"}}


async def test_registry_levels_used_for_unknown_models():
    """A model KT does not know falls back to the registry levels."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "totally-unknown"}]})

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "totally-unknown": {
                            "limit": {"input": 400000},
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low", "high"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    (model,) = models
    (draft,) = suggested_presets("relay", [model])
    assert list(draft["variation_groups"]["reasoning"]) == ["low", "high"]


async def test_local_endpoint_skips_the_registry():
    save_backend(
        LLMBackend("ollama", "openai", "http://localhost:11434/v1", "OLLAMA_KEY")
    )
    save_api_key("ollama", "secret")

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "qwen3:32b"}]})

    registry_calls = {"n": 0}

    def registry(request):
        registry_calls["n"] += 1
        return httpx.Response(200, json={})

    models = await discover_models(
        "ollama",
        transport=httpx.MockTransport(endpoint),
        registry_transport=httpx.MockTransport(registry),
    )
    (model,) = models
    assert registry_calls["n"] == 0
    assert model.max_context is None
    assert model.reasoning_levels == ()


async def test_registry_without_limits_still_overrides_levels():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={"data": [{"id": "totally-unknown", "context_window": 123456}]},
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "totally-unknown": {
                            "limit": {"input": 400000},
                            "modalities": {
                                "input": ["text"],
                                "output": ["text"],
                            },
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    (model,) = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    # The registry lists no usable limits, so the endpoint's context stays;
    # modalities and levels still come from the registry.
    assert model.max_context == 123456
    assert model.input_modalities == ("text",)
    assert model.output_modalities == ("text",)
    assert model.reasoning_levels == ("low",)
    assert model.registry_fields == {
        "input_modalities",
        "output_modalities",
        "reasoning_levels",
    }


async def test_codex_catalog_default_level_is_read(kt_home, monkeypatch):
    (kt_home / "codex-auth.json").write_text(
        json.dumps(
            {
                "access_token": "codex-login",
                "account_id": "account",
                "expires_at": time.time() + 3600,
            }
        )
    )

    def codex(req):
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "slug": "gpt-6.3-astra",
                        "context_window": 272000,
                        "max_context_window": 872000,
                        "default_reasoning_level": "LOW",
                        "supported_reasoning_levels": [
                            {"effort": "low", "description": "Low"},
                            {"effort": "medium"},
                            {"effort": "high"},
                            {"effort": "xhigh"},
                            {"effort": "max"},
                            {"effort": "ultra"},
                            {"effort": "persistent"},
                        ],
                    },
                    {
                        "slug": "broken-default",
                        "default_reasoning_level": "not a level!",
                        "supported_reasoning_levels": [{"effort": "low"}],
                    },
                    {
                        "slug": "mode-default",
                        "default_reasoning_level": "persistent",
                        "supported_reasoning_levels": [
                            {"effort": "high"},
                            {"effort": "persistent"},
                        ],
                    },
                ]
            },
        )

    models = await discover_models(
        "codex",
        transport=httpx.MockTransport(codex),
        registry_transport=_empty_registry,
    )
    by_id = {m.id: m for m in models}
    # Normalized to lower case; levels keep their reported order.
    assert by_id["gpt-6.3-astra"].default_reasoning_level == "low"
    # ultra and persistent are Codex client modes, not efforts the backend takes.
    assert by_id["gpt-6.3-astra"].reasoning_levels == (
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    )
    assert by_id["mode-default"].reasoning_levels == ("high",)
    assert by_id["mode-default"].default_reasoning_level == ""
    # An unusable default is dropped, not carried through.
    assert by_id["broken-default"].default_reasoning_level == ""


async def test_a_relay_may_list_its_efforts_under_another_name():
    """``effort.supported_levels`` goes before ``reasoning_efforts``; neither is needed."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")
    efforts = ["Low", "high", 3, "max"]
    rows = [
        {"id": "listed", "reasoning_efforts": efforts},
        {
            "id": "both",
            "reasoning_efforts": efforts,
            "effort": {"supported_levels": ["medium"]},
        },
        {
            "id": "empty",
            "effort": {"supported_levels": []},
            "reasoning_efforts": ["low"],
        },
        {"id": "wrong", "reasoning_efforts": "high"},
        {"id": "none"},
    ]
    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": rows})
        ),
        registry_transport=_empty_registry,
    )
    assert {model.id: model.reasoning_levels for model in models} == {
        "listed": ("low", "high", "max"),
        "both": ("medium",),
        "empty": ("low",),
        "wrong": (),
        "none": (),
    }


async def test_openai_relay_effort_default_level_is_read():
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "dsv4",
                        "effort": {
                            "supported_levels": ["low", "high"],
                            "default_level": "HIGH",
                        },
                    },
                    {"id": "broken", "effort": {"default_level": 42}},
                ]
            },
        )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=_empty_registry,
    )
    by_id = {m.id: m for m in models}
    assert by_id["dsv4"].default_reasoning_level == "high"
    assert by_id["broken"].default_reasoning_level == ""


async def test_endpoint_fills_fields_the_registry_lacks():
    """Fields models.dev does not list keep the endpoint's values."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "totally-unknown",
                        "context_window": 123456,
                        "max_output_tokens": 4096,
                        "input_modalities": ["audio"],
                        "output_modalities": ["text"],
                    }
                ]
            },
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        # context, modalities and levels known; no output cap.
                        "totally-unknown": {
                            "limit": {"context": 400000},
                            "modalities": {
                                "input": ["text"],
                                "output": ["text"],
                            },
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    (model,) = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    # The registry's context, modalities and levels win...
    assert model.max_context == 400000
    assert model.input_modalities == ("text",)
    assert model.output_modalities == ("text",)
    assert model.reasoning_levels == ("low",)
    # ...but the endpoint's output cap stays and is not registry-sourced.
    assert model.max_output == 4096
    assert model.registry_fields == {
        "max_context",
        "input_modalities",
        "output_modalities",
        "reasoning_levels",
    }


async def test_default_level_dropped_by_registry_levels_is_cleared():
    """An endpoint default the registry levels no longer list is cleared."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "totally-unknown",
                        "effort": {
                            "supported_levels": ["low", "medium"],
                            "default_level": "medium",
                        },
                    }
                ]
            },
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "totally-unknown": {
                            "limit": {"context": 400000},
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low", "high"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    (model,) = models
    # "medium" is gone from the registry's levels, so the default is cleared.
    assert model.reasoning_levels == ("low", "high")
    assert model.default_reasoning_level == ""
    (draft,) = suggested_presets("relay", [model])
    # The registry levels build the group; no default survives to apply.
    assert list(draft["variation_groups"]["reasoning"]) == ["low", "high"]
    assert "extra_body" not in draft


async def test_default_level_surviving_registry_levels_applies():
    """An endpoint default still listed by the registry drives the draft."""
    save_backend(LLMBackend("relay", "openai", "https://relay.example/v1", "RELAY_KEY"))
    save_api_key("relay", "secret")

    def endpoint(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "totally-unknown",
                        "effort": {
                            "supported_levels": ["low", "medium", "high"],
                            "default_level": "high",
                        },
                    }
                ]
            },
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "totally-unknown": {
                            "limit": {"context": 400000},
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low", "high"]}
                            ],
                        }
                    }
                }
            },
        )
    )

    models = await discover_models(
        "relay",
        transport=httpx.MockTransport(endpoint),
        registry_transport=registry,
    )
    (model,) = models
    # "high" is still among the registry's levels: the default survives.
    assert model.default_reasoning_level == "high"
    (draft,) = suggested_presets("relay", [model])
    assert list(draft["variation_groups"]["reasoning"]) == ["low", "high"]
    assert draft["extra_body"] == {"reasoning": {"effort": "high"}}


async def test_codex_catalog_speed_tiers_come_from_models_dev(kt_home, monkeypatch):
    """Codex rows take only speed tiers from models.dev, nothing else."""
    (kt_home / "codex-auth.json").write_text(
        json.dumps(
            {
                "access_token": "codex-login",
                "account_id": "account",
                "expires_at": time.time() + 3600,
            }
        )
    )

    def codex(req):
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "slug": "gpt-6.3-astra",
                        "context_window": 272000,
                        "max_context_window": 872000,
                        "default_reasoning_level": "LOW",
                        "supported_reasoning_levels": [{"effort": "low"}],
                    },
                    {"slug": "gpt-6.2-sol"},
                ]
            },
        )

    registry = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "openai": {
                    "models": {
                        "gpt-6.3-astra": {
                            "limit": {
                                "context": 1050000,
                                "input": 922000,
                                "output": 99000,
                            },
                            "modalities": {
                                "input": ["text", "image", "pdf"],
                                "output": ["text"],
                            },
                            "reasoning": True,
                            "reasoning_options": [
                                {"type": "effort", "values": ["low", "high"]}
                            ],
                            "experimental": {
                                "modes": {
                                    "fast": {
                                        "provider": {
                                            "body": {"service_tier": "priority"}
                                        }
                                    },
                                    "ultrafast": {
                                        "provider": {
                                            "body": {"service_tier": "ultrafast"}
                                        }
                                    },
                                }
                            },
                        },
                        "gpt-6.2-sol": {
                            "experimental": {
                                "modes": {
                                    "fast": {
                                        "provider": {
                                            "body": {"service_tier": "priority"}
                                        }
                                    }
                                }
                            }
                        },
                    }
                }
            },
        )
    )

    models = await discover_models(
        "codex",
        transport=httpx.MockTransport(codex),
        registry_transport=registry,
    )
    by_id = {m.id: m for m in models}
    astra = by_id["gpt-6.3-astra"]
    # Only the speed tiers come from models.dev...
    assert astra.speed_tiers == (
        ("fast", "priority"),
        ("ultrafast", "ultrafast"),
    )
    assert astra.registry_fields == {"speed_tiers"}
    # ...the catalog and the 1M rule stay the authority for the rest.
    assert astra.max_context == 872000 + 128000
    assert astra.reasoning_levels == ("low",)
    # Modalities stay empty: the registry lists text/image/pdf but the
    # codex catalog does not report any, and it stays the authority.
    # A registry entry with only fast gives the plain fast tier.
    sol = by_id["gpt-6.2-sol"]
    assert sol.speed_tiers == (("fast", "priority"),)
    assert sol.registry_fields == {"speed_tiers"}


async def test_codex_catalog_speed_tiers_registry_failure_is_silent(
    kt_home, monkeypatch
):
    """A models.dev failure leaves Codex rows exactly as the catalog left them."""
    (kt_home / "codex-auth.json").write_text(
        json.dumps(
            {
                "access_token": "codex-login",
                "account_id": "account",
                "expires_at": time.time() + 3600,
            }
        )
    )

    def codex(req):
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "slug": "gpt-6.3-astra",
                        "context_window": 272000,
                        "max_context_window": 872000,
                        "supported_reasoning_levels": [{"effort": "low"}],
                    }
                ]
            },
        )

    def registry_failure(request):
        raise httpx.ConnectError("models.dev unreachable")

    models = await discover_models(
        "codex",
        transport=httpx.MockTransport(codex),
        registry_transport=httpx.MockTransport(registry_failure),
    )
    (model,) = models
    assert model.speed_tiers == ()
    assert model.registry_fields == frozenset()
    assert model.max_context == 872000 + 128000


async def test_provider_failure_leaves_the_registry_prefetch_detached(kt_home):
    """A 401 from the provider no longer cancels the models.dev prefetch.

    The registry request finishes detached, records checked_at and lands
    its data, so a retry inside the check window makes no second request.
    """
    save_api_key("relay-401", "secret")
    save_backend(LLMBackend("relay-401", "openai", "https://relay-401.example/v1"))
    registry_calls = {"n": 0}
    registry_done = asyncio.Event()

    def registry(request):
        registry_calls["n"] += 1
        registry_done.set()
        return httpx.Response(
            200,
            json={
                "openai": {"models": {"gpt-6.3-astra": {"limit": {"context": 1050000}}}}
            },
        )

    def refuse(request):
        return httpx.Response(401, json={"error": "bad key"})

    with pytest.raises(ModelDiscoveryError, match="401"):
        await discover_models(
            "relay-401",
            transport=httpx.MockTransport(refuse),
            registry_transport=httpx.MockTransport(registry),
        )
    # The prefetch was not cancelled: it completed and recorded the check.
    await asyncio.wait_for(registry_done.wait(), timeout=5)
    from kohakuterrarium.llm import model_registry as _registry

    # Deterministically land the detached prefetch and its recorded check.
    for task in list(_registry._BACKGROUND_TASKS):
        if not task.done() and task.get_loop() is asyncio.get_running_loop():
            try:
                await asyncio.wait_for(asyncio.shield(task), 5)
            except Exception:  # noqa: BLE001 - product swallows these
                pass
    assert registry_calls["n"] == 1

    def endpoint(request):
        return httpx.Response(200, json={"data": [{"id": "gpt-6.3-astra"}]})

    models = await discover_models(
        "relay-401",
        transport=httpx.MockTransport(endpoint),
        registry_transport=httpx.MockTransport(registry),
    )
    # Within the check window: no second registry request, and the
    # previously-fetched data still fills the provider's bare row.
    assert registry_calls["n"] == 1
    (model,) = models
    assert model.max_context == 1_050_000


@pytest.mark.parametrize(
    ("row", "chats"),
    [
        ({"id": "qwen3.5-4b", "capabilities": ["text", "vision", "tools"]}, True),
        ({"id": "whisper-writer", "capabilities": ["text"]}, True),
        ({"id": "plain-name", "capabilities": ["rerank"]}, False),
        ({"id": "plain-name", "capabilities": ["embedding"]}, False),
        ({"id": "plain-name", "capabilities": ["audio.speech"]}, False),
        ({"id": "plain-name", "capabilities": ["tools"]}, True),
        ({"id": "plain-name", "capabilities": {"completion_chat": True}}, True),
        ({"id": "plain-name", "architecture": {"output_modalities": ["audio"]}}, False),
        ({"id": "bge-embed", "architecture": {"output_modalities": ["text"]}}, False),
        ({"id": "nomic-embed-text"}, False),
        ({"id": "snowflake-arctic-embed2:latest"}, False),
        ({"id": "Qwen3-Reranker-0.6B-4bit"}, False),
        ({"id": "qwen3:8b"}, True),
    ],
)
def test_a_row_says_itself_whether_it_chats_before_its_name_does(row, chats):
    assert is_chat_model(row) is chats
