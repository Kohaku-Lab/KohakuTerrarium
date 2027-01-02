"""The models a provider lists: how each is asked and what is read of the answer."""

import json
import time

import httpx
import pytest

from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.discovery import words as words
from kohakuterrarium.llm.discovery.discovery import (
    DiscoveredModel,
    ModelDiscoveryError,
    discover_models,
    is_chat_model,
    suggested_presets,
    supports_discovery,
)
from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import get_existing_key
from kohakuterrarium.studio.identity.llm.backends import list_backends, remove_backend
from tests.helpers.loop_tasks import background_work_done
from tests.unit._fakes.package_backend import (
    PROVIDER_SOURCE,
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    model_registry.reset()
    yield tmp_path
    model_registry.reset()


async def _ask(name, *answers, registry=None):
    """The models of ``name`` and the requests it was asked with.

    An answer is JSON, a status alone or with its JSON, or an error to raise; the
    last one repeats.
    """
    requests = []

    def reply(request):
        requests.append(request)
        answer = answers[min(len(requests), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            answer = (answer, {"message": "no"})
        if isinstance(answer, tuple):
            return httpx.Response(answer[0], json=answer[1])
        return httpx.Response(200, json=answer)

    models = await discover_models(
        name,
        transport=httpx.MockTransport(reply),
        registry_transport=httpx.MockTransport(
            registry or (lambda request: httpx.Response(200, json={}))
        ),
    )
    await background_work_done()
    return models, requests


def _relay(name="relay", backend_type="openai", address="https://relay.example/v1"):
    save_backend(LLMBackend(name, backend_type, address, "RELAY_KEY"))
    save_api_key(name, "secret")


THINKS = {
    "id": "org/thinker",
    "architecture": {"output_modalities": ["text"]},
    "supported_parameters": ["tools", "reasoning"],
}
NEW = {
    "id": "org/new",
    "name": "New",
    "architecture": {"output_modalities": ["text"]},
    "context_length": 12345,
    "top_provider": {"max_completion_tokens": 1000},
}
GO = {
    "id": "deepseek-go",
    "name": "DeepSeek",
    "type": "chat",
    "limit": {"context": 64000},
    "modalities": {"input": ["text"]},
    "capabilities": {"reasoning": {"effort": ["high"]}},
}
OPENROUTER = [
    DiscoveredModel("org/new", "New", 12345, 1000, output_modalities=("text",)),
    DiscoveredModel(
        "org/thinker",
        "org/thinker",
        output_modalities=("text",),
        reasoning_levels=("low", "medium", "high"),
    ),
]
OF_GO = [
    DiscoveredModel(
        "deepseek-go",
        "DeepSeek",
        64000,
        input_modalities=("text",),
        reasoning_levels=("high",),
    )
]


@pytest.mark.parametrize(
    "name, key, url, header, rows, models",
    [
        (
            *("deepseek", "k", "https://api.deepseek.com/models"),
            ("authorization", "Bearer k"),
            [{"id": "ds"}],
            [DiscoveredModel("ds", "ds")],
        ),
        (
            *("mimo", "k", "https://api.xiaomimimo.com/v1/models"),
            ("api-key", "k"),
            [{"id": "mimo-v2.6-pro"}, {"id": "mimo-v2.5-asr"}, {"id": "mimo-tts-x"}],
            [DiscoveredModel("mimo-v2.6-pro", "mimo-v2.6-pro")],
        ),
        (
            *("openrouter", "", "https://openrouter.ai/api/v1/models"),
            ("authorization", None),
            [
                NEW,
                THINKS,
                {"id": "i", "architecture": {"output_modalities": ["image"]}},
            ],
            OPENROUTER,
        ),
        (
            *("openrouter", "k", "https://openrouter.ai/api/v1/models/user"),
            ("authorization", "Bearer k"),
            [NEW, THINKS],
            OPENROUTER,
        ),
        *(
            (
                *("opencode-go", key, "https://opencode.ai/inference/go/v1/models"),
                ("authorization", header),
                [GO, GO, {"type": "image"}],
                OF_GO,
            )
            for key, header in (("", None), ("k", "Bearer k"))
        ),
    ],
)
async def test_the_list_of_a_provider(name, key, url, header, rows, models):
    save_api_key("anthropic", "of another provider")
    save_api_key(name, key)
    found, (request,) = await _ask(name, {"data": rows})
    assert (str(request.url), found) == (url, models)
    assert request.headers.get(header[0]) == header[1]
    assert header[0] == "authorization" or "authorization" not in request.headers


ALPHA = {"id": "a", "display_name": "Alpha", "max_input_tokens": 10000}
GENERATES = {"supportedGenerationMethods": ["generateContent"]}
GEMINI = {"name": "models/a", "displayName": "Alpha", "inputTokenLimit": 10000}
EMBEDS = {"name": "models/e", "supportedGenerationMethods": ["embedContent"]}


@pytest.mark.parametrize(
    "name, header, path, pages, second",
    [
        (
            *("anthropic", "x-api-key", "/v1/models"),
            [
                {"data": [ALPHA], "has_more": True, "last_id": "a"},
                {"data": [{"id": "b"}], "has_more": False},
            ],
            ("after_id", "a"),
        ),
        (
            *("gemini", "x-goog-api-key", "/v1beta/models"),
            [
                {"models": [{**GEMINI, **GENERATES}, EMBEDS], "nextPageToken": "p2"},
                {"models": [{"name": "models/b", **GENERATES}]},
            ],
            ("pageToken", "p2"),
        ),
    ],
)
async def test_a_list_of_several_pages(name, header, path, pages, second):
    save_api_key(name, "private")
    found, requests = await _ask(name, *pages)
    listed = [(model.id, model.name, model.max_context) for model in found]
    assert listed == [("a", "Alpha", 10000), ("b", "b", None)]
    assert [request.url.path for request in requests] == [path, path]
    assert {request.headers[header] for request in requests} == {"private"}
    assert requests[1].url.params[second[0]] == second[1]


async def test_the_list_of_qwen_is_that_of_its_region():
    """It has pages of its own and names the models of other makers too."""
    backend = load_backends()["qwen"]
    host = "llm-team.ap-southeast-1.maas.aliyuncs.com"
    backend.base_url = f"https://{host}/compatible-mode/v1"
    save_backend(backend)
    save_api_key("qwen", "region-key")
    one = {
        "model": "qwen-one",
        "provider": "qwen",
        "capabilities": ["TG"],
        "model_info": {"context_window": 96000, "max_output_tokens": 4000},
        "inference_metadata": {"response_modality": ["Text"]},
    }
    rows = [
        [one, {"model": "embed", "capabilities": ["TR"]}],
        [{"model": "other", "provider": "other"}, {"model": "qwen-one"}],
        [{"model": "qwen-two"}],
    ]
    pages = [
        {"output": {"page_no": number, "total": 5, "models": page}}
        for number, page in enumerate(rows, 1)
    ]
    found, requests = await _ask("qwen", *pages)
    text = {"output_modalities": ("text",)}
    assert found == [
        DiscoveredModel("qwen-one", "qwen-one", 96000, 4000, **text),
        DiscoveredModel("qwen-two", "qwen-two"),
    ]
    assert [request.url.params["page_no"] for request in requests] == ["1", "2", "3"]
    assert (requests[0].url.host, requests[0].url.path) == (host, "/api/v1/models")
    assert requests[0].url.params["capabilities"] == "TG"
    assert requests[0].headers["authorization"] == "Bearer region-key"


@pytest.mark.parametrize(
    "name, answer, reason, answered",
    [
        ("unknown", 200, words.UNKNOWN, ""),
        ("no-url", 200, words.NOT_OFFERED, ""),
        ("openai", 200, words.NO_KEY, ""),
        (
            *("deepseek", (403, {"message": "example may not"})),
            *(words.NO_ACCESS, "HTTP 403 · *** may not"),
        ),
        ("deepseek", (400, {"odd": 1}), words.REFUSED, 'HTTP 400 · {"odd":1}'),
        ("deepseek", (503, {}), words.LATER, "HTTP 503 · {}"),
        ("deepseek", {"success": False, "message": "no"}, words.REFUSED, "no"),
        ("deepseek", [], words.UNREADABLE, "[]"),
        ("deepseek", {}, words.UNREADABLE, "{}"),
        ("deepseek", {"data": [{"a": 1}]}, words.UNREADABLE, '{"a": 1}'),
        (
            *("local", (404, {"error": "no such page"})),
            *(words.NO_LIST, "HTTP 404 · no such page"),
        ),
        (
            *("anthropic", {"data": [], "has_more": True, "last_id": "same"}),
            *(words.INCOMPLETE, ""),
        ),
        (
            "qwen",
            {"output": {"total": 1, "models": [{"model": "b", "capabilities": None}]}},
            *(words.UNREADABLE, "null}"),
        ),
        (
            "qwen",
            {"output": {"total": 5, "models": [{"model": "again"}]}},
            *(words.INCOMPLETE, ""),
        ),
    ],
)
async def test_a_failure_is_no_empty_list_and_says_what_was_answered(
    name, answer, reason, answered
):
    save_backend(LLMBackend("no-url", "openai", ""))
    save_backend(LLMBackend("local", "openai", "http://localhost:11434/v1"))
    for provider in ("deepseek", "anthropic", "qwen"):
        save_api_key(provider, "example")
    with pytest.raises(ModelDiscoveryError) as error:
        await _ask(name, answer)
    said, *more = str(error.value).split("\n")
    assert said == reason.format(name=name)
    told = words.ANSWERED.format(said="")
    assert [line.startswith(told) for line in more] == [True] * bool(answered)
    assert not answered or more[0].endswith(answered)


async def test_an_address_nobody_reaches_is_told_with_the_reason():
    save_api_key("deepseek", "k")
    with pytest.raises(ModelDiscoveryError) as error:
        await _ask("deepseek", httpx.ConnectError("no route"))
    assert "api.deepseek.com" in str(error.value) and "no route" in str(error.value)


async def test_an_empty_list_is_one():
    save_api_key("deepseek", "k")
    assert (await _ask("deepseek", {"data": []}))[0] == []


class TestWhichKeyIsSent:
    async def test_the_one_of_the_name_the_user_gave(self, monkeypatch):
        backend = load_backends()["deepseek"]
        backend.name, backend.api_key_env = "work-deepseek", "WORK_KEY"
        save_backend(backend)
        save_api_key("deepseek", "private one")
        save_api_key("work-deepseek", "${WORK_REFERENCE}")
        monkeypatch.setenv("WORK_REFERENCE", "work")
        _, (request,) = await _ask("work-deepseek", {"data": []})
        assert request.headers["authorization"] == "Bearer work"

    async def test_the_key_of_the_maker_never_goes_to_another_address(
        self, monkeypatch
    ):
        for name, official in (
            ("deepseek", "DEEPSEEK_API_KEY"),
            ("qwen", "DASHSCOPE_API_KEY"),
        ):
            monkeypatch.setenv(official, "official")
            assert get_existing_key(name) == "official"
            team = "https://team.example/api/v1"
            save_backend(LLMBackend(name, "openai", team, "TEAM_KEY"))
            assert not get_existing_key(name)
            rows = {row["name"]: row for row in list_backends()}
            assert not rows[name]["available"]
        with pytest.raises(ModelDiscoveryError, match="settings of the provider"):
            await discover_models("deepseek")
        monkeypatch.setenv("TEAM_KEY", "team-only")
        _, (request,) = await _ask("deepseek", {"data": [{"id": "m"}]})
        assert str(request.url) == f"{team}/models"
        assert request.headers["authorization"] == "Bearer team-only"

    async def test_none_for_a_server_nearby(self, monkeypatch):
        save_backend(LLMBackend("local", "openai", "http://localhost:11434/v1"))
        monkeypatch.setenv("local", "a variable of that name")
        _, (request,) = await _ask("local", {"data": [{"id": "m"}]})
        assert "authorization" not in request.headers


@pytest.mark.parametrize(
    "facts, levels, default",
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
async def test_the_levels_openrouter_reports(facts, levels, default):
    row = {
        "id": "org/thinker",
        "supported_parameters": ["reasoning"],
        "reasoning": facts,
    }
    models, _ = await _ask("openrouter", {"data": [row]})
    (draft,) = suggested_presets("openrouter", models)
    options = draft["variation_groups"]["reasoning"]
    assert options == {
        level: {"extra_body.reasoning.effort": level} for level in levels
    }
    assert list(options) == levels
    chosen = {"reasoning": {"effort": default}} if default else None
    assert draft.get("extra_body") == chosen


@pytest.mark.parametrize(
    "effort, default",
    [
        ({"supported_levels": ["low", "high"], "default_level": "HIGH"}, "high"),
        ({"default_level": 42}, ""),
    ],
)
async def test_the_first_level_a_relay_reports(effort, default):
    _relay()
    (model,), _ = await _ask("relay", {"data": [{"id": "m", "effort": effort}]})
    assert model.default_reasoning_level == default


async def test_a_relay_may_list_its_levels_under_another_name():
    """``effort.supported_levels`` goes before ``reasoning_efforts``; neither is needed."""
    _relay()
    efforts = ["Low", "high", 3, "max"]
    rows = {
        ("low", "high", "max"): {"reasoning_efforts": efforts},
        ("medium",): {
            "reasoning_efforts": efforts,
            "effort": {"supported_levels": ["medium"]},
        },
        ("low",): {"effort": {"supported_levels": []}, "reasoning_efforts": ["low"]},
        (): {"reasoning_efforts": "high"},
    }
    data = [{"id": f"m{n}", **row} for n, row in enumerate(rows.values())]
    models, _ = await _ask("relay", {"data": data})
    assert [model.reasoning_levels for model in models] == list(rows)


class TestSubscriptions:
    @pytest.fixture
    def codex(self, config):
        login = {"access_token": "codex-login", "account_id": "account"}
        login["expires_at"] = time.time() + 3600
        (config / "codex-auth.json").write_text(json.dumps(login))

    @pytest.mark.parametrize("reachable", [True, False])
    async def test_codex(self, codex, reachable):
        def levels(*names):
            return [{"effort": name} for name in names]

        rows = [
            {"slug": "off", "visibility": "hide"},
            {
                "slug": "gpt-6.3-astra",
                "display_name": "Astra",
                "context_window": 272000,
                "max_context_window": 872000,
                "default_reasoning_level": "LOW",
                "supported_reasoning_levels": levels(
                    "low", "max", "ultra", "persistent"
                ),
            },
            {
                "slug": "mode",
                "default_reasoning_level": "persistent",
                "supported_reasoning_levels": levels("high", "persistent"),
            },
        ]

        def registry(request):
            if not reachable:
                raise httpx.ConnectError("no network")
            facts = {
                "limit": {"context": 5},
                "experimental": {"modes": {"fast": FAST_MODE}},
            }
            known = {"openai": {"models": {"gpt-6.3-astra": facts}}}
            return httpx.Response(200, json=known)

        (astra, mode), (request,) = await _ask(
            "codex", {"models": rows}, registry=registry
        )
        assert request.url.host == "chatgpt.com"
        assert request.url.path == "/backend-api/codex/models"
        assert request.headers["authorization"] == "Bearer codex-login"
        assert request.headers["ChatGPT-Account-ID"] == "account"
        assert (astra.name, astra.max_context) == ("Astra", 872000 + 128000)
        assert astra.reasoning_levels == ("low", "max")
        assert astra.default_reasoning_level == "low"
        # only the speeds come from models.dev
        speeds = (("fast", "priority"),) if reachable else ()
        assert astra.speed_tiers == speeds
        assert astra.registry_fields == ({"speed_tiers"} if reachable else set())
        assert (mode.reasoning_levels, mode.default_reasoning_level) == (("high",), "")

    @pytest.mark.parametrize("status", [200, 401, 403, 500])
    async def test_grok_tries_its_other_login_only_when_the_first_is_refused(
        self, config, monkeypatch, status
    ):
        with pytest.raises(ModelDiscoveryError, match="signed in to Grok"):
            await discover_models("grok-subscription")
        monkeypatch.setenv("GROK_HOME", str(config))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(config / "opencode.json"))
        monkeypatch.setenv("PATH", "")
        login_consent.allow(login_consent.GROK_CLI)
        login_consent.allow(login_consent.OPENCODE)
        first = {"access_token": "first", "expires_at": time.time() + 86400}
        (config / "auth.json").write_text(json.dumps(first))
        second = {"xai": {"access": "second"}}
        (config / "opencode.json").write_text(json.dumps(second))
        asked = []

        def reply(request):
            asked.append((request.url.host, request.headers["authorization"]))
            if request.url.host == "api.x.ai":
                return httpx.Response(200, json={"data": [{"id": "of-second"}]})
            return httpx.Response(status, json={"data": [{"id": "of-first"}]})

        call = discover_models(
            "grok-subscription", transport=httpx.MockTransport(reply)
        )
        expected = [
            ("cli-chat-proxy.grok.com", "Bearer first"),
            ("api.x.ai", "Bearer second"),
        ]
        if status in (200, 401):
            name = "of-first" if status == 200 else "of-second"
            assert [model.id for model in await call] == [name]
        else:
            with pytest.raises(ModelDiscoveryError, match=f"HTTP {status}"):
                await call
        assert asked == expected[: 2 if status == 401 else 1]

    @pytest.mark.parametrize(
        "row",
        [
            {
                "model": "grok-9",
                "context_window": 300_000,
                "reasoning_efforts": [
                    {"value": "low", "label": "Low"},
                    {"value": "high", "label": "High", "default": True},
                ],
            },
            {
                "id": "grok-9",
                "context_length": 300_000,
                "capabilities": {
                    "reasoning_effort": ["low", "high"],
                    "default_reasoning_effort": "high",
                },
            },
            {
                "modelId": "grok-9",
                "_meta": {
                    "contextWindow": 300_000,
                    "reasoningEffort": "high",
                    "reasoningEfforts": ["low", "high"],
                },
            },
        ],
        ids=["of a sign-in", "of an API key", "in _meta"],
    )
    async def test_xai_says_how_long_and_how_hard_a_model_thinks(
        self, config, monkeypatch, row
    ):
        """In three forms, as its own open-source CLI reads them."""
        monkeypatch.setenv("GROK_HOME", str(config))
        monkeypatch.setenv("PATH", "")
        login_consent.allow(login_consent.GROK_CLI)
        login = {"access_token": "first", "expires_at": time.time() + 86400}
        (config / "auth.json").write_text(json.dumps(login))
        rows = [row, {**row, "hidden": True, "id": "not-yet", "model": "not-yet"}]
        (found,) = await discover_models(
            "grok-subscription",
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json={"data": rows})
            ),
        )
        assert (found.id, found.max_context) == ("grok-9", 300_000)
        assert found.reasoning_levels == ("low", "high")
        assert found.default_reasoning_level == "high"


# Says that models.dev took the default level away.
CLEARED = {"default_reasoning_level"}
FAST_MODE = {"provider": {"body": {"service_tier": "priority"}}}


class TestTheFactsOfModelsDev:
    """Asked for the models of a relay, whose own list often holds names only."""

    FACTS = {
        "limit": {"context": 1050000, "input": 922000, "output": 99000},
        "modalities": {"input": ["text", "image"], "output": ["text"]},
        "reasoning": True,
        "reasoning_options": [{"type": "effort", "values": ["low", "high"]}],
    }
    REPORTED = {
        "context_window": 100000,
        "max_output_tokens": 4096,
        "input_modalities": ["audio"],
        "output_modalities": ["audio", "text"],
        "effort": {"supported_levels": ["low", "medium"], "default_level": "medium"},
    }
    FIELDS = {
        "max_context": 1050000,
        "max_output": 99000,
        "input_modalities": ("text", "image"),
        "output_modalities": ("text",),
        "reasoning_levels": ("low", "high"),
    }

    async def _model(self, facts, reported, name="m", backend_type="openai"):
        _relay(backend_type=backend_type)
        known = {"openai": {"models": {"m": facts}}}
        asked = []

        def registry(request):
            asked.append(request)
            return httpx.Response(200, json=known)

        rows = {"data": [{"id": name, **reported}]}
        (model,), _ = await _ask("relay", rows, registry=registry)
        assert [str(request.url) for request in asked] == [
            "https://models.dev/api.json"
        ]
        assert "authorization" not in asked[0].headers
        return model

    @pytest.mark.parametrize("backend_type", ["openai", "codex"])
    @pytest.mark.parametrize("name", ["m", "vendor/m"])
    @pytest.mark.parametrize("reported", [{}, REPORTED])
    async def test_they_go_before_what_the_relay_says(
        self, backend_type, name, reported
    ):
        model = await self._model(self.FACTS, reported, name, backend_type)
        assert {field: getattr(model, field) for field in self.FIELDS} == self.FIELDS
        assert model.registry_fields - CLEARED == set(self.FIELDS)
        assert model.default_reasoning_level == "", "the level it named is not offered"

    async def test_what_they_lack_is_taken_from_the_relay(self):
        facts = {**self.FACTS, "limit": {"input": 5}}
        model = await self._model(facts, self.REPORTED)
        assert (model.max_context, model.max_output) == (100000, 4096)
        assert model.registry_fields - CLEARED == {
            *("input_modalities", "output_modalities", "reasoning_levels")
        }

    async def test_the_level_of_the_relay_stays_the_first_when_it_is_offered(self):
        effort = {"supported_levels": ["low", "high"], "default_level": "high"}
        model = await self._model(self.FACTS, {"effort": effort})
        assert model.default_reasoning_level == "high"
        (draft,) = suggested_presets("relay", [model])
        assert draft["extra_body"] == {"reasoning": {"effort": "high"}}

    async def test_a_model_they_do_not_know(self):
        model = await self._model(self.FACTS, self.REPORTED, "private-model")
        assert (model.max_context, model.input_modalities) == (100000, ("audio",))
        assert model.reasoning_levels == ("low", "medium")
        assert model.registry_fields == set()

    async def test_without_them_the_list_is_that_of_the_relay(self):
        _relay()

        def unreachable(request):
            raise httpx.ConnectError("no network")

        rows = {"data": [{"id": "m"}]}
        found, _ = await _ask("relay", rows, registry=unreachable)
        assert found == [DiscoveredModel("m", "m")]

    @pytest.mark.parametrize(
        "address", ["https://api.openai.com/v1", "http://localhost:11434/v1"]
    )
    async def test_some_are_never_looked_up(self, address):
        _relay(address=address)
        asked = []

        def registry(request):
            asked.append(request)
            return httpx.Response(200, json={})

        rows = {"data": [{"id": "m", "context_window": 922000}]}
        (model,), _ = await _ask("relay", rows, registry=registry)
        assert not asked and model.max_context == 922000

    async def test_a_relay_that_refuses_costs_no_second_request(self):
        _relay()
        asked = []

        def registry(request):
            asked.append(request)
            return httpx.Response(200, json={"openai": {"models": {"m": self.FACTS}}})

        with pytest.raises(ModelDiscoveryError, match="401"):
            await _ask("relay", 401, registry=registry)
        await background_work_done()
        rows = {"data": [{"id": "m"}]}
        (model,), _ = await _ask("relay", rows, registry=registry)
        assert len(asked) == 1 and model.max_context == 1050000


@pytest.mark.parametrize(
    "address, local",
    [
        *((f"http://{host}/v1", True) for host in ("localhost:11434", "a.localhost")),
        *((f"http://{host}/v1", True) for host in ("127.0.0.1:8000", "192.168.1.5")),
        *((f"http://{host}/v1", True) for host in ("10.0.0.1", "169.254.1.1", "[::1]")),
        *((address, False) for address in ("https://relay.example/v1", "", "no url")),
    ],
)
def test_an_address_nearby(address, local):
    assert is_local_endpoint(address) is local


def _named(name, **fields):
    return {"id": name, **fields}


@pytest.mark.parametrize(
    "row, chats",
    [
        (_named("qwen3.5-4b", capabilities=["text", "vision", "tools"]), True),
        (_named("whisper-writer", capabilities=["text"]), True),
        (_named("plain-name", capabilities=["rerank"]), False),
        (_named("plain-name", capabilities=["embedding"]), False),
        (_named("plain-name", capabilities=["audio.speech"]), False),
        (_named("plain-name", capabilities=["tools"]), True),
        (_named("plain-name", capabilities={"completion_chat": True}), True),
        (_named("plain-name", architecture={"output_modalities": ["audio"]}), False),
        (_named("bge-embed", architecture={"output_modalities": ["text"]}), False),
        *(
            (_named(name), True)
            for name in (
                "qwen3:8b",
                "gpt-6.1-sol",
                "openai/gpt-5-image",
                "google/gemini-3-pro-image",
                "gemini-2.5-flash-image",
            )
        ),
        *(
            (_named(name), False)
            for name in (
                "nomic-embed-text",
                "snowflake-arctic-embed2:latest",
                "Qwen3-Reranker-0.6B-4bit",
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
                "step-asr",
                "step-tts-mini",
            )
        ),
    ],
)
def test_a_row_says_itself_whether_it_chats_before_its_name_does(row, chats):
    assert is_chat_model(row) is chats


CATALOG = """
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
class CatalogProvider(EchoProvider):
    @classmethod
    async def discover_models(cls, backend):
        """


class TestPackages:
    def _install(self, home, body, **fields):
        entry = echo_backend(model_discovery=True, **fields)
        entry["class"] = "CatalogProvider"
        source = PROVIDER_SOURCE + CATALOG + body
        install_backend_package(home, "demo", [entry], source=source)

    async def test_a_package_lists_its_own_models(self, kt_home):  # noqa: F811
        body = "return [DiscoveredModel(backend.name + '-1', max_context=16000)]"
        self._install(kt_home, body, credentials="external")
        assert supports_discovery(load_backends()["echo"])

        def registry(request):
            raise AssertionError("models.dev knows nothing of them")

        models, requests = await _ask("echo", {}, registry=registry)
        assert models == [DiscoveredModel("echo-1", max_context=16000)]
        assert requests == []

    @pytest.mark.parametrize(
        "body",
        ['raise RuntimeError("private secret")', "return [DiscoveredModel(123)]"],
    )
    async def test_one_that_fails(self, kt_home, body):  # noqa: F811
        self._install(kt_home, body)
        with pytest.raises(ModelDiscoveryError, match="package") as error:
            await discover_models("echo")
        assert "secret" not in str(error.value)


def test_a_provider_of_the_user_with_a_name_kt_has():
    address = "https://example.com/private/v1"
    save_backend(LLMBackend("deepseek", "openai", address, "CUSTOM_KEY"))
    row = next(row for row in list_backends() if row["name"] == "deepseek")
    assert row["source"] == "user" and not row["built_in"]
    assert remove_backend("deepseek")
    assert load_backends()["deepseek"].base_url == "https://api.deepseek.com"
    old = LLMBackend.from_dict("local", {"backend_type": "openai", "base_url": None})
    assert not supports_discovery(old)
