"""Providers, presets and the default model over HTTP, on the files of the user."""

from dataclasses import replace
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import api_keys, llm
from kohakuterrarium.llm.discovery import cache as catalog_cache
from kohakuterrarium.llm.discovery import discovery
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.profiles import resolve as profiles
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.identity.llm import backends as studio_backends
from kohakuterrarium.studio.identity.llm import profiles as studio_profiles

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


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
        ("DELETE", "/backends/ghost", None, 404, "ghost"),
        ("DELETE", "/backends/openai", None, 400, "openai"),
        ("POST", "/profiles", {"provider": "ghost"}, 404, "ghost"),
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
        ("DELETE", "/profiles/openai/ghost", None, 404, "ghost"),
        ("POST", "/keys", {"provider": "ghost", "key": "k"}, 404, "ghost"),
        ("POST", "/keys", {"provider": "openai", "key": ""}, 400, ""),
        ("DELETE", "/keys/ghost", None, 404, "ghost"),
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


def test_backend_types_include_package_types(client, kt_home):  # noqa: F811
    install_backend_package(kt_home, "pkg-x", [echo_backend()])
    rows = client.get("/backend-types").json()["backend_types"]
    package_rows = [r for r in rows if r["source"] == "package"]
    assert [(r["name"], r["package"]) for r in package_rows] == [("echo", "pkg-x")]
    assert "openai" in {r["name"] for r in rows}


def test_delete_backend_success(client, monkeypatch, tmp_path):
    """The presets go when asked, and the answer says what named one."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    gem = Gem(id="g1", name="Amber", model="my/fast")
    GemFolder(tmp_path / "users" / "7" / "gems" / "g1").save(gem)
    (tmp_path / "users" / "7" / "sessions").mkdir()
    backend = {"name": "my", "backend_type": "openai"}
    preset = {"name": "fast", "model": "m", "provider": "my"}
    assert client.post("/backends", json=backend).status_code == 200
    assert client.post("/profiles", json=preset).status_code == 200
    client.post("/default-model", json={"name": "my/fast"})

    kept = client.delete("/backends/my").json()
    assert kept["presets"] == [] and kept["kept_presets"] == ["my/fast"]
    assert client.get("/profiles").json()["profiles"][0]["provider_missing"]
    assert client.get("/default-model").json()["default_model"] == "my/fast"

    assert client.post("/backends", json=backend).status_code == 200
    gone = client.delete("/backends/my?presets=true").json()
    assert gone == {
        "status": "deleted",
        "name": "my",
        "presets": ["my/fast"],
        "kept_presets": [],
        "without_model": [
            {"kind": "default", "name": "", "model": "my/fast"},
            {"kind": "gem", "name": "Amber", "model": "my/fast"},
        ],
    }
    assert client.get("/profiles").json()["profiles"] == []
    assert client.get("/default-model").json()["default_model"] != "my/fast"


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


def test_profile_list_keeps_raw_and_effective_dialect_in_sync(client, monkeypatch):
    payload = {"name": "fast", "model": "gpt-4", "provider": "openai"}
    assert client.post(
        "/profiles", json={**payload, "api_dialect": "generic"}
    ).is_success
    load_profiles = studio_profiles.load_profiles

    def read_then_update():
        resolved = load_profiles()
        studio_profiles.save_profile_record(**payload, api_dialect="gemini")
        return resolved

    with monkeypatch.context() as patch:
        patch.setattr(studio_profiles, "load_profiles", read_then_update)
        row = client.get("/profiles").json()["profiles"][0]
    assert row["api_dialect"] == row["effective_api_dialect"] == "generic"
    updated = client.get("/profiles").json()["profiles"][0]
    assert updated["api_dialect"] == updated["effective_api_dialect"] == "gemini"


@pytest.mark.parametrize(
    ("collection", "module", "save_name", "payload", "other_edit"),
    [
        (
            "backends",
            studio_backends,
            "save_backend",
            {"name": "relay"},
            {"base_url": "https://relay.example"},
        ),
        (
            "profiles",
            studio_profiles,
            "save_profile",
            {"name": "test-profile", "provider": "openai", "model": "test-model"},
            {"model": "updated-model"},
        ),
    ],
)
def test_omitted_dialect_preserves_an_override_written_before_the_core_save(
    client, monkeypatch, collection, module, save_name, payload, other_edit
):
    route = f"/{collection}"
    assert client.post(route, json={**payload, "api_dialect": "gemini"}).is_success
    save = getattr(module, save_name)

    def save_after_competing_write(record, **kwargs):
        save(replace(record, api_dialect="anthropic"))
        return save(record, **kwargs)

    monkeypatch.setattr(module, save_name, save_after_competing_write)
    assert client.post(route, json={**payload, **other_edit}).is_success
    rows = client.get(route).json()[collection]
    [row] = [one for one in rows if one["name"] == payload["name"]]
    assert row["api_dialect"] == "anthropic"
    assert {key: row[key] for key in other_edit} == other_edit


@pytest.mark.parametrize(
    "name, status, kept",
    [
        ("acme-fast", 200, "acme/acme-fast"),
        ("acme/acme-fast", 200, "acme/acme-fast"),
        ("anthropic/claude-opus-4.8", 200, "anthropic/claude-opus-4.8"),
        # Both anthropic and openrouter have it.
        ("claude-opus-4.8", 400, "acme/other"),
        ("no-such-preset", 404, "acme/other"),
        ("", 200, ""),
    ],
)
def test_the_default_model_is_kept_with_its_provider(client, name, status, kept):
    client.post("/backends", json={"name": "acme", "backend_type": "openai"})
    for preset in ("acme-fast", "other"):
        body = {"name": preset, "model": "m", "provider": "acme"}
        assert client.post("/profiles", json=body).is_success
    client.post("/default-model", json={"name": "other"})
    answer = client.post("/default-model", json={"name": name})
    assert answer.status_code == status
    assert profiles._load_yaml().get("default_model", "") == kept
    if kept:
        assert client.get("/default-model").json()["default_model"] == kept


def test_legacy_context_group_is_not_shown_and_survives_an_editor_save(client):
    groups = {
        "context": {
            "200k": {"max_context": 200000},
            "long": {"max_context": 1000000},
        },
        "reasoning": {"high": {"reasoning_effort": "high"}},
    }
    legacy = {"model": "m", "max_context": 200000, "variation_groups": groups}
    profiles._save_yaml({"version": 3, "presets": {"openai": {"cc": legacy}}})

    def shown(path, key):
        rows = client.get(path).json()
        rows = rows["profiles"] if path == "/profiles" else rows
        return next(r for r in rows if (r["provider"], r["name"]) == key)

    for path in ("/profiles", "/models"):
        row = shown(path, ("openai", "cc"))
        assert row["variation_groups"] == {"reasoning": groups["reasoning"]}
        assert row["context_window"] == 1000000

    # The editor posts back what it was shown, with one field changed.
    row = shown("/profiles", ("openai", "cc"))
    body = {k: row[k] for k in ("name", "model", "provider", "max_context")}
    body |= {"variation_groups": row["variation_groups"], "max_output": 4096}
    assert client.post("/profiles", json=body).is_success
    stored = profiles._load_yaml()["presets"]["openai"]["cc"]
    assert stored["variation_groups"] == groups
    assert stored["max_output"] == 4096
    assert profiles.get_profile("cc@context=long", "openai").max_context == 10**6

    # A discovery draft carries its aliases through the same route.
    draft = {"name": "d", "model": "m", "provider": "openai"}
    draft["context_aliases"] = {"long": 700000}
    assert client.post("/profiles", json=draft).is_success
    assert profiles.get_profile("d@long", "openai").max_context == 700000


def test_rows_carry_drafts_existing_presets_and_windows(client, monkeypatch):
    levels = ("low", "medium", "high", "xhigh", "max", "ultra")

    reads = []

    async def catalog(name, *, transport=None, registry_refresh=False):
        assert name == "codex"
        reads.append(name)
        return [
            DiscoveredModel(
                "gpt-6.1-sol", max_context=1_000_000, reasoning_levels=levels
            ),
            DiscoveredModel(
                "gpt-6.7-sol", max_context=1_000_000, reasoning_levels=levels
            ),
        ]

    monkeypatch.setattr(discovery, "discover_models", catalog)
    monkeypatch.setattr(catalog_cache, "_cache", catalog_cache.DiscoveryCache())
    first = client.post("/backends/codex/models").json()
    datetime.fromisoformat(first["fetched_at"])
    known, new = first["models"]
    cached = client.post("/backends/codex/models").json()
    assert cached["fetched_at"] == first["fetched_at"] and reads == ["codex"]
    refreshed = client.post("/backends/codex/models?refresh=true").json()
    assert reads == ["codex", "codex"]
    assert refreshed["fetched_at"] >= first["fetched_at"]
    assert refreshed["models"] == first["models"]
    assert known["has_preset"] is True
    assert known["reasoning_levels"] == list(levels)
    assert known["context_window"] == 1_000_000
    assert known["preset"]["name"] == "gpt-6.1-sol"
    assert new["has_preset"] is False
    assert new["context_window"] == 1_000_000
    draft = new["preset"]
    assert list(draft["variation_groups"]) == ["reasoning", "speed"]
    assert list(draft["variation_groups"]["reasoning"]) == list(levels)
    assert draft["max_context"] == 1_000_000
    assert draft["context_window"] == 1_000_000

    # The draft posts back unchanged through the editor route.
    assert client.post("/profiles", json=draft).is_success
    saved = profiles.get_profile("gpt-6.7-sol@context=700k", "codex")
    assert (saved.max_context, saved.context_window) == (700000, 1_000_000)
    assert saved.reasoning_effort == draft["reasoning_effort"]
    listed = {
        (p["provider"], p["name"]): p
        for p in client.get("/profiles").json()["profiles"]
    }
    assert listed[("codex", "gpt-6.7-sol")]["context_window"] == 1_000_000
    # Rows are rebuilt per request, so a cached catalog sees the new preset.
    rows = client.post("/backends/codex/models").json()["models"]
    assert reads == ["codex", "codex"]
    assert [row["has_preset"] for row in rows] == [True, True]


def test_revalidate_waits_but_never_rechecks_the_registry(client, monkeypatch):
    """revalidate is for automatic clients: fresh catalog, no registry hit."""
    calls = []

    async def catalog(name, *, transport=None, registry_refresh=False):
        calls.append(registry_refresh)
        return [
            DiscoveredModel("gpt-6.1-sol", max_context=1_000_000, reasoning_levels=())
        ]

    monkeypatch.setattr(discovery, "discover_models", catalog)
    monkeypatch.setattr(catalog_cache, "_cache", catalog_cache.DiscoveryCache())
    # A plain automatic call: no wait, no registry recheck.
    client.post("/backends/codex/models")
    assert calls == [False]
    # revalidate=true waits for fresh data but keeps registry_refresh off.
    client.post("/backends/codex/models?revalidate=true")
    assert calls == [False, False]
    # refresh=true is the user asking: the registry may recheck early.
    client.post("/backends/codex/models?refresh=true")
    assert calls == [False, False, True]
    # Both flags: only refresh turns the registry flag on.
    client.post("/backends/codex/models?revalidate=true&refresh=true")
    assert calls == [False, False, True, True]
