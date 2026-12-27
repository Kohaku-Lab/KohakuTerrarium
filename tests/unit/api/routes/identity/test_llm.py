"""Providers, presets and the default model over HTTP, on the files of the user."""

from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import api_keys, llm
from kohakuterrarium.llm.discovery import cache as catalog_cache
from kohakuterrarium.llm.discovery import discovery
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.profiles import resolve as profiles
from kohakuterrarium.studio.identity.llm import profiles as studio_profiles


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(llm.router)
    app.include_router(api_keys.router)
    app.dependency_overrides[get_service] = lambda: None
    return TestClient(app)


def _backend(client: TestClient, name: str) -> dict | None:
    rows = client.get("/backends").json()["backends"]
    return next((row for row in rows if row["name"] == name), None)


PRESET = {"name": "p", "model": "m", "provider": "openai"}


@pytest.mark.parametrize(
    "method, url, body, status, words",
    [
        ("POST", "/backends", ("mine", "anthropic", "generic"), 400, "api_dialect"),
        ("POST", "/backends", ("mine", "openai", "typo"), 400, "api_dialect"),
        ("POST", "/backends", ("gemini", "openai", "generic"), 400, "api_dialect"),
        ("POST", "/backends", ("grok-subscription", "openai", "generic"), 400, ""),
        ("POST", "/backends", ("mine", "weird", None), 400, "weird"),
        ("DELETE", "/backends/openai", None, 400, "openai"),
        (
            "POST",
            "/profiles",
            {"provider": "anthropic", "api_dialect": "generic"},
            400,
            "api_dialect",
        ),
        ("POST", "/profiles", {"api_dialect": "typo"}, 400, "api_dialect"),
        (
            "POST",
            "/profiles",
            {"variation_groups": {"g": {"o": {"model": "x"}}}},
            400,
            "variation patch target",
        ),
        ("POST", "/keys", {"provider": "openai", "key": ""}, 400, ""),
        (
            "POST",
            "/backends/deepseek/models?lang=de",
            None,
            409,
            "Für deepseek gibt es noch keinen Schlüssel.",
        ),
    ],
)
def test_what_is_refused_says_why_and_changes_nothing(
    client, method, url, body, status, words
):
    def everything():
        return [
            client.get(f"/{name}").json() for name in ("backends", "profiles", "keys")
        ]

    if isinstance(body, tuple):
        body = dict(zip(("name", "backend_type", "api_dialect"), body))
    elif url == "/profiles":
        body = {**PRESET, **body}
    before = everything()
    answer = client.request(method, url, json=body)
    assert answer.status_code == status, answer.text
    assert words in answer.json()["detail"]
    assert everything() == before


def test_the_dialect_that_was_chosen_wins_over_that_of_the_address(client, monkeypatch):
    """And saving without naming one keeps it."""
    google = "https://generativelanguage.googleapis.com/v1beta/openai/"
    monkeypatch.setenv("RELAY_BASE_URL", google)
    relay = {"name": "relay", "backend_type": "openai", "base_url": "${RELAY_BASE_URL}"}
    for sent, chosen, used in (
        ({}, None, "gemini"),
        ({"api_dialect": "generic"}, "generic", "generic"),
        ({}, "generic", "generic"),
        ({"api_dialect": None}, None, "gemini"),
    ):
        assert client.post("/backends", json={**relay, **sent}).is_success
        row = _backend(client, "relay")
        assert (row["api_dialect"], row["effective_api_dialect"]) == (chosen, used)


def test_a_dialect_that_another_program_saved_meanwhile_stays(client, monkeypatch):
    save = studio_profiles.save_profile

    def save_after_the_other(record, **said):
        save(replace(record, api_dialect="anthropic"))
        save(record, **said)

    assert client.post("/profiles", json={**PRESET, "api_dialect": "gemini"}).is_success
    monkeypatch.setattr(studio_profiles, "save_profile", save_after_the_other)
    assert client.post("/profiles", json=PRESET).is_success
    rows = client.get("/profiles").json()["profiles"]
    [row] = [row for row in rows if row["name"] == PRESET["name"]]
    assert row["api_dialect"] == "anthropic"


def test_new_draft_cannot_replace_a_preset_saved_in_another_window(client):
    original = {
        "provider": "deepseek",
        "model": "tuned",
        "name": "flash",
        "max_context": 8000,
    }
    assert client.post("/profiles", json=original).is_success
    response = client.post(
        "/profiles", json={**original, "model": "new", "create_only": True}
    )
    assert response.status_code == 409
    assert profiles.get_profile("flash", "deepseek").model == "tuned"


def test_a_model_list_is_asked_for_again_only_when_that_is_wanted(client, monkeypatch):
    """And the registry only by the user, never by what refreshes itself."""
    calls = []

    async def catalog(name, *, transport=None, registry_refresh=False):
        calls.append(registry_refresh)
        return [
            DiscoveredModel("gpt-6.1-sol", max_context=1_000_000, reasoning_levels=())
        ]

    monkeypatch.setattr(discovery, "discover_models", catalog)
    monkeypatch.setattr(catalog_cache, "_cache", catalog_cache.DiscoveryCache())
    for query, asked in (
        ("", [False]),
        ("", []),
        ("?revalidate=true", [False]),
        ("?refresh=true", [True]),
        ("?revalidate=true&refresh=true", [True]),
    ):
        calls.clear()
        client.post(f"/backends/codex/models{query}")
        assert calls == asked, query
