"""The terminal catalog entry saves only explicitly selected models."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from kohakuterrarium.llm.profiles.outage import outage_policy
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.resolve import (
    load_backends,
    load_presets,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.llm.recovery.outage import OutagePolicy
from kohakuterrarium.mcp.transports import MCP_TRANSPORT_CHOICES
from kohakuterrarium.studio.identity.mcp.servers import load_servers
from kohakuterrarium.terminal.ktui.settings.edit import (
    TRANSPORTS,
    ConfigEdit,
    mcp_rows,
    model_rows,
)
from kohakuterrarium.terminal.ktui.settings.forms import Forms


def _left(work):
    """Nobody waits for what a form leaves running."""
    work.close()


async def test_a_model_chosen_from_the_catalog_is_saved_and_an_own_one_stays(
    monkeypatch,
):
    async def upstream(self, request):
        assert request.url.path == "/inference/go/v1/models"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "catalog-model",
                        "name": "Pretty name",
                        "limit": {"context": 64000},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", upstream)
    row = next(r for r in model_rows() if r["label"] == "Browse provider models")
    shell = SimpleNamespace(
        panel=AsyncMock(side_effect=["opencode-go", "catalog-model"]),
        app=Mock(),
        spawn=_left,
    )
    edit = ConfigEdit(shell)
    await edit.act(row["value"].removeprefix("cfg:"))
    model_item = shell.panel.await_args_list[1].args[0].items[0]
    assert (
        "catalog-model" in model_item["label"] and "Pretty name" in model_item["label"]
    )
    saved = load_presets().get(("opencode-go", "catalog-model"))
    assert saved.max_context == 64000
    assert any(
        i["value"] == "cfg:model:opencode-go/catalog-model" for i in model_rows()
    )

    saved.max_context = 1000
    save_profile(saved)
    shell.panel.side_effect = ["opencode-go", "catalog-model"]
    await edit.act(row["value"].removeprefix("cfg:"))
    assert load_presets()[("opencode-go", "catalog-model")].max_context == 1000


def test_mcp_form_offers_the_shared_transport_choices():
    assert tuple(TRANSPORTS) == MCP_TRANSPORT_CHOICES


@pytest.mark.parametrize(
    "new_name,destination,source_dialect,expected",
    [
        ("wide", "openai", "gemini", "gemini"),
        ("copy", "openai", "gemini", "gemini"),
        ("copy", "relay", None, None),
        ("copy", "anthropic", "gemini", None),
    ],
)
async def test_model_edit_keeps_fields_the_form_does_not_show(
    new_name, destination, source_dialect, expected
):
    if destination == "relay":
        save_backend(LLMBackend("relay", "openai", api_dialect="generic"))
        save_profile(LLMPreset("copy", "old", "relay", api_dialect="anthropic"))
    save_profile(
        LLMPreset(
            name="wide",
            model="m",
            provider="openai",
            max_context=300000,
            context_window=400000,
            api_dialect=source_dialect,
            variation_groups={"reasoning": {"high": {"reasoning_effort": "high"}}},
        )
    )
    shell = SimpleNamespace(
        panel=AsyncMock(return_value="edit"),
        forms=SimpleNamespace(
            ask=AsyncMock(
                return_value={
                    "name": new_name,
                    "provider": destination,
                    "model": "m",
                    "max_context": "350000",
                    "max_output": "8000",
                    "temperature": "",
                    "reasoning_effort": "",
                    "takes": "audio",
                    "price": "0,4 / 1.2 / - / 0.5",
                }
            )
        ),
        app=Mock(),
        spawn=_left,
    )
    await ConfigEdit(shell).model("openai/wide")
    saved = load_presets()[(destination, new_name)]
    assert (saved.max_context, saved.context_window) == (350000, 400000)
    assert list(saved.variation_groups) == ["reasoning"]
    assert saved.takes == ["audio"]
    assert saved.price == {"input": 0.4, "output": 1.2, "cache_write": 0.5}
    assert saved.api_dialect == expected


@pytest.mark.parametrize(
    ("provider", "asked"),
    [
        ("openai", {"max_output", "temperature", "service_tier"}),
        ("codex", {"reasoning_effort", "service_tier"}),
        ("grok-subscription", {"max_output", "temperature"}),
    ],
)
async def test_the_model_form_asks_for_what_the_chosen_provider_sends(provider, asked):
    kept = LLMPreset(
        "mine", "m", "openai", max_output=7000, temperature=0.3, reasoning_effort="low"
    )
    save_profile(kept)
    answers = {
        "provider": provider,
        "max_output": "8000",
        "temperature": "0.7",
        "reasoning_effort": "high",
        "service_tier": "flex",
        "takes": "auto",
    }
    labels = {
        "Provider": "provider",
        "Max output": "max_output",
        "Temperature": "temperature",
        "Reasoning effort": "reasoning_effort",
        "Service tier": "service_tier",
        "Takes beside text": "takes",
    }
    questions = []

    async def panel(spec):
        title = getattr(spec, "question", None) or spec.title
        if " · " not in title:
            return "edit"
        name = labels.get(title.split(" · ")[1], "")
        questions.append(name)
        return answers.get(name, "")

    shell = SimpleNamespace(
        mode="inline", panel=panel, app=Mock(), spawn=_left, size=(100, 30)
    )
    shell.forms = Forms(shell)
    await ConfigEdit(shell).model("openai/mine")
    shown = {"max_output", "temperature", "reasoning_effort", "service_tier"}
    assert set(questions) & shown == asked
    saved = load_presets()[(provider, "mine")]
    for field in shown:
        wanted = answers[field] if field in asked else getattr(kept, field)
        assert str(getattr(saved, field)) == str(wanted), field


async def test_a_model_whose_provider_is_gone_gets_another_one():
    save_backend(LLMBackend("shop", "openai"))
    save_profile(LLMPreset("mine", "m", "shop", max_output=7000))
    delete_backend("shop")

    async def ask(title, fields, check):
        values = {f["name"]: f["value"] for f in fields}
        shown = [f for f in fields if f.get("when", lambda _: True)(values)]
        assert "max_output" in [f["name"] for f in shown]
        return {f["name"]: f["value"] for f in shown} | {"provider": "openai"}

    shell = SimpleNamespace(
        panel=AsyncMock(return_value="edit"), app=Mock(), spawn=_left
    )
    shell.forms = SimpleNamespace(ask=ask)
    await ConfigEdit(shell).model("shop/mine")
    assert load_presets()[("openai", "mine")].max_output == 7000


@pytest.mark.parametrize("transport", ["openai", "anthropic", "codex"])
async def test_provider_edit_preserves_compatible_dialect(transport):
    kept = {"provider_name": "openai", "provider_native_tools": ["image_gen"]}
    save_backend(LLMBackend("relay", "openai", api_dialect="gemini", **kept))
    shell = SimpleNamespace(
        panel=AsyncMock(return_value="edit"),
        forms=SimpleNamespace(
            ask=AsyncMock(
                return_value={
                    "name": "relay",
                    "backend_type": transport,
                    "base_url": "https://relay.example/v1",
                    "api_key_env": "",
                }
            )
        ),
        app=Mock(),
        spawn=_left,
    )
    await ConfigEdit(shell).provider("relay")
    saved = load_backends()["relay"]
    assert saved.base_url == "https://relay.example/v1"
    assert saved.backend_type == transport
    assert saved.api_dialect == ("gemini" if transport == "openai" else None)
    if transport == "openai":
        assert {key: getattr(saved, key) for key in kept} == kept


class _Tries:
    """A form filled again until what is typed is taken; the last try is given up."""

    def __init__(self, *tries):
        self.tries, self.wrong = list(tries), []

    async def ask(self, title, fields, save=None):
        shown = {f["name"]: str(f["value"]) for f in fields}
        for typed in self.tries:
            values = shown | typed
            wrong = await save(values)
            if not wrong:
                return values
            self.wrong.append(wrong)
        return None


async def test_what_a_form_cannot_take_is_said_beside_its_field():
    forms = _Tries(
        {"name": "two words"}, {"name": "openai"}, {"name": "mine", "base_url": "x"}
    )
    shell = SimpleNamespace(
        forms=forms, app=Mock(), spawn=_left, sign_in=SimpleNamespace(key=AsyncMock())
    )
    edit = ConfigEdit(shell)
    assert await edit.provider("") == "mine"
    assert forms.wrong == [
        {"name": "needs a name without spaces"},
        {"name": "is taken by another provider"},
    ]
    shell.forms = _Tries(
        {"max_output": "lots", "temperature": "warm"},
        {"name": "big", "model": "big-1", "provider": "mine", "max_context": "9"},
    )
    await edit.model("")
    assert shell.forms.wrong == [
        {
            "name": "is needed",
            "model": "is needed",
            "max_output": "takes a whole number",
            "temperature": "takes a number",
        }
    ]
    assert load_presets()[("mine", "big")].max_context == 9
    shell.panel = AsyncMock(return_value="form")
    shell.forms = _Tries(
        {"connect_timeout": "soon", "env": "TOKEN"},
        {"name": "files", "command": "npx -y server-files", "env": "A='b c'"},
    )
    await edit.mcp("")
    assert [set(wrong) for wrong in shell.forms.wrong] == [
        {"name", "command", "connect_timeout", "env"}
    ]
    [files] = load_servers()
    assert (files["command"], files["args"]) == ("npx", ["-y", "server-files"])
    assert files["env"] == {"A": "b c"}


async def test_a_pasted_server_is_saved_with_what_its_readme_left_open():
    text = '{"mcpServers": {"gh": {"command": "gh-mcp", "env": {"TOKEN": "<token>"}}}}'
    shell = SimpleNamespace(
        panel=AsyncMock(side_effect=["paste", "nothing at all {", text]),
        forms=SimpleNamespace(ask=AsyncMock(return_value={"0": "ghp"})),
        app=Mock(),
        spawn=_left,
    )
    await ConfigEdit(shell).mcp("")
    assert shell.app.notify.call_args_list[0].args[1] == "error"
    assert [(s["name"], s["env"]) for s in load_servers()] == [("gh", {"TOKEN": "ghp"})]
    assert "gh" in [row["label"] for row in mcp_rows()]


@pytest.mark.parametrize(
    "answer, there, kept",
    [("provider", False, True), ("presets", False, False), ("no", True, True)]
    + [(None, True, True)],
)
async def test_deleting_a_provider_offers_its_presets_too(answer, there, kept):
    save_backend(LLMBackend("relay", "openai"))
    save_profile(LLMPreset("fast", "m1", "relay"))
    shell = SimpleNamespace(
        panel=AsyncMock(side_effect=["delete", answer]), app=Mock(), spawn=_left
    )
    await ConfigEdit(shell).act("provider:relay")
    asked = shell.panel.await_args_list[1].args[0]
    assert "Its models: fast" in asked.title
    assert ("relay" in load_backends()) is there
    assert (("relay", "fast") in load_presets()) is kept
    gone = [row["detail"] for row in model_rows() if row["label"] == "relay/fast"]
    expected = "m1" if there else "m1 · its provider is gone"
    assert gone == ([expected] if kept else [])
    assert shell.app.notify.called is not there


async def test_a_provider_without_presets_is_a_plain_question():
    save_backend(LLMBackend("relay", "openai"))
    shell = SimpleNamespace(
        panel=AsyncMock(side_effect=["delete", True]), app=Mock(), spawn=_left
    )
    await ConfigEdit(shell).act("provider:relay")
    assert shell.panel.await_args_list[1].args[0].question == "Delete provider relay?"
    assert "relay" not in load_backends()


async def test_what_a_creature_does_while_a_provider_is_silent():
    tries = ({"tries": "-1", "first_wait": "soon"}, {"tries": "0", "first_wait": "90"})
    shell = SimpleNamespace(panel=AsyncMock(return_value="outage"), app=Mock())
    shell.forms = _Tries(*tries)
    await ConfigEdit(shell).act("provider:openai")
    assert len(shell.forms.wrong) == 1
    assert outage_policy("openai") == OutagePolicy(tries=0, first_wait=90)
    shell.forms = _Tries({"enabled": "off"})
    await ConfigEdit(shell).act("provider:openai")
    assert not outage_policy("openai").enabled
