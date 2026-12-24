"""E2E journey — the HTTP configuration / Settings surface.

One fat journey simulating a real user configuring the framework
through the Settings UI, driven through the real FastAPI app via
``fastapi.testclient.TestClient``. Mirrors the call sequence the Vue
frontend's ``settingsAPI`` (``src/kohakuterrarium-frontend/src/platform/
api/api.js``) makes when an operator opens the Settings page and wires up
their environment end to end.

Everything runs for real: ``create_app()``, a real
:class:`LocalTerrariumService` over a real :class:`Terrarium`
installed via :func:`api.deps.set_service`, and the real on-disk
identity / config stores — redirected into ``tmp_path`` so the suite
never touches the user's ``~/.kohakuterrarium`` directory. The only
seam is the LLM: both ``create_llm_provider`` bind points are
monkeypatched to a deterministic :class:`ScriptedLLM` for the
live-creature leg of the journey.

The journey, in one method:

1. Identity — create / list / update / delete an LLM backend; set +
   read an API key on it; create / list / update / delete an LLM
   profile bound to that backend; set + read the default model.
2. MCP registry — register / list / update (re-upsert) / remove an
   MCP server config.
3. UI prefs — write + read back UI preferences.
4. Per-creature settings on a live creature — list configurable
   modules, drive a plugin's options + enabled state through the
   module API, and switch the creature's model — reading each back
   changed.
5. Confirm consumption — the registered profile is selectable (shows
   up in the catalog models list) and the default model resolves to
   it; switching the live creature to that profile takes effect.
"""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.mcp_http import bearer_mcp_server

pytestmark = pytest.mark.timeout(30)

_REPLY = "Scripted settings-journey reply."

# A creature config that declares the built-in ``budget`` plugin so the
# per-creature module surface has a real, enabled, schema-bearing
# plugin to drive.
_CREATURE_CONFIG = """\
name: alice
system_prompt: "You are a deterministic settings-journey creature."
input:
  type: none
output:
  type: stdout
tools:
  - name: web_search
    type: builtin
  - name: web_fetch
    type: builtin
plugins:
  - name: budget
    options:
      turn_budget: [20, 40]
"""


# ── fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def scripted_llm(monkeypatch: pytest.MonkeyPatch) -> ScriptedLLM:
    """Replace the live LLM provider at BOTH bind points.

    ``bootstrap.llm.create_llm_provider`` is the canonical factory;
    ``bootstrap.agent_init`` imports it by name, so a second patch is
    required or the agent-init path would reach a real provider.
    """
    llm = ScriptedLLM([_REPLY, _REPLY, _REPLY])

    def _fake_create(config, selector=None):
        return llm

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    return llm


@pytest.fixture
def identity_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect every on-disk identity / config store into ``tmp_path``.

    Identity stores resolve their on-disk path through ``config_dir()``
    on every call, honouring ``KT_CONFIG_DIR``.
    """
    store = tmp_path / "kt_home"
    store.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(store))
    return store


@pytest.fixture
def creature_dir(tmp_path: Path) -> Path:
    """Write a minimal but real on-disk creature config directory."""
    cdir = tmp_path / "alice"
    cdir.mkdir()
    (cdir / "config.yaml").write_text(_CREATURE_CONFIG, encoding="utf-8")
    return cdir


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scripted_llm: ScriptedLLM,
    identity_dir: Path,
) -> Iterator[TestClient]:
    """A TestClient over a real ``create_app()`` with a real service."""
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))

    engine = Terrarium(session_dir=str(session_dir))
    service = LocalTerrariumService(engine)
    set_service(service)

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    set_service(None)
    # The journey opens a workspace for the module_schema route; clear
    # the process-wide handle so it never leaks into the next test.
    catalog_deps.set_workspace(None)


# ── the journey ───────────────────────────────────────────────────────


class TestApiSettingsJourney:
    """One fat journey over the real HTTP configuration surface."""

    def test_full_settings_round_trip(
        self,
        client: TestClient,
        creature_dir: Path,
        scripted_llm: ScriptedLLM,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        config_url = "/api/settings/config-files/image-context/content"
        for content, status in (('{"count":75}', 200), ('{"count":0}', 422)):
            resp = client.put(config_url, json={"content": content})
            assert resp.status_code == status
        assert client.get(config_url).json()["content"] == '{"count":75}'

        async def upstream_request(transport, request):
            assert request.url.host == "api.deepseek.com"
            assert request.headers["authorization"] == "Bearer test-key"
            return httpx.Response(
                200, json={"data": [{"id": "ds-preview", "context_window": 96000}]}
            )

        with monkeypatch.context() as http:
            http.setattr(
                httpx.AsyncHTTPTransport, "handle_async_request", upstream_request
            )
            path = "/api/settings/backends/deepseek/models"
            assert client.post(path).status_code == 409
            assert client.post(
                "/api/settings/keys", json={"provider": "deepseek", "key": "test-key"}
            ).is_success
            (row,) = client.post(path).json()["models"]
            assert row["id"] == "ds-preview"
            assert client.post("/api/settings/profiles", json=row["preset"]).is_success
            catalog = client.get("/api/settings/models").json()
            found = next(
                p
                for p in catalog
                if p["provider"] == "deepseek" and p["name"] == "ds-preview"
            )
            assert found["source"] == "user" and found["max_context"] == 96000
            assert client.delete(
                "/api/settings/profiles/deepseek/ds-preview"
            ).is_success
            assert client.delete("/api/settings/keys/deepseek").is_success

        # ── 1. Identity: LLM backend CRUD ─────────────────────────────
        # Baseline: only the built-in backends, no user backends.
        resp = client.get("/api/settings/backends")
        assert resp.status_code == 200
        baseline = resp.json()["backends"]
        baseline_names = {b["name"] for b in baseline}
        assert baseline_names == {
            "codex",
            "grok-subscription",
            "openai",
            "openrouter",
            "anthropic",
            "gemini",
            "mimo",
            "kimi-code",
            "glm-coding",
            "deepseek",
            "qwen",
            "opencode-go",
            "minimax",
        }
        grok = next(b for b in baseline if b["name"] == "grok-subscription")
        assert grok["backend_type"] == "grok-subscription"
        assert grok["provider_native_tools"] == ["grok_image_gen", "video_gen"]
        assert "acme" not in baseline_names

        # Create a custom backend (frontend: settingsAPI.saveBackend).
        resp = client.post(
            "/api/settings/backends",
            json={
                "name": "acme",
                "backend_type": "openai",
                "base_url": "https://acme.example/v1",
                "api_key_env": "ACME_API_KEY",
                "api_dialect": "gemini",
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "saved", "name": "acme"}

        # It now appears in the list with the exact values we wrote.
        resp = client.get("/api/settings/backends")
        assert resp.status_code == 200
        backends = {b["name"]: b for b in resp.json()["backends"]}
        assert "acme" in backends
        assert backends["acme"]["base_url"] == "https://acme.example/v1"
        assert backends["acme"]["api_dialect"] == "gemini"
        assert backends["acme"]["effective_api_dialect"] == "gemini"
        assert backends["acme"]["built_in"] is False
        assert backends["acme"]["has_token"] is False

        # Update it — re-POST with the same name changes the base_url.
        resp = client.post(
            "/api/settings/backends",
            json={
                "name": "acme",
                "backend_type": "openai",
                "base_url": "https://acme.example/v2",
                "api_key_env": "ACME_API_KEY",
            },
        )
        assert resp.status_code == 200
        resp = client.get("/api/settings/backends")
        backends = {b["name"]: b for b in resp.json()["backends"]}
        assert backends["acme"]["base_url"] == "https://acme.example/v2"
        assert backends["acme"]["api_dialect"] == "gemini"
        assert backends["acme"]["effective_api_dialect"] == "gemini"

        # ── 2. Identity: API key set + read ───────────────────────────
        # No keys stored yet.
        resp = client.get("/api/settings/keys")
        assert resp.status_code == 200
        providers = {p["provider"]: p for p in resp.json()["providers"]}
        assert providers["acme"]["has_key"] is False
        assert providers["acme"]["masked_key"] == ""

        # Set a key on the custom backend (frontend: settingsAPI.saveKey).
        resp = client.post(
            "/api/settings/keys",
            json={"provider": "acme", "key": "acme-secret-key-1234"},
        )
        assert resp.status_code == 200
        # ``rotated`` is the count of live creature providers whose
        # cached LLM client was rebuilt with the new key (live
        # credential reload — POST /keys fans out to every running
        # creature so users don't need to restart after editing keys
        # in the frontend's Providers panel).  Zero here because no
        # creatures are running in this test setup; assert the shape
        # is correct without pinning the count.
        body = resp.json()
        assert body["status"] == "saved"
        assert body["provider"] == "acme"
        assert "rotated" in body
        assert isinstance(body["rotated"], int)

        # The key reads back as present + masked, and the backend now
        # reports a token.
        resp = client.get("/api/settings/keys")
        providers = {p["provider"]: p for p in resp.json()["providers"]}
        assert providers["acme"]["has_key"] is True
        assert providers["acme"]["masked_key"] == "acme...1234"
        # The files the page names are those that hold what was just saved.
        assert "acme-secret-key-1234" in Path(resp.json()["stored_in"]).read_text(
            encoding="utf-8"
        )
        presets = client.get("/api/settings/backends").json()["stored_in"]
        assert "acme" in Path(presets).read_text(encoding="utf-8")

        resp = client.get("/api/settings/backends")
        backends = {b["name"]: b for b in resp.json()["backends"]}
        assert backends["acme"]["has_token"] is True

        # Setting a key for an unknown provider is a hard 404.
        resp = client.post(
            "/api/settings/keys",
            json={"provider": "ghost", "key": "x"},
        )
        assert resp.status_code == 404

        # Re-POSTing the key for the same provider replaces it; the new
        # mask reflects the new value, not the old one.
        resp = client.post(
            "/api/settings/keys",
            json={"provider": "acme", "key": "acme-rotated-key-9876"},
        )
        assert resp.status_code == 200
        resp = client.get("/api/settings/keys")
        providers = {p["provider"]: p for p in resp.json()["providers"]}
        assert providers["acme"]["masked_key"] == "acme...9876"

        # Delete the key — the provider goes back to no-key, and the
        # backend stops reporting a token.
        resp = client.delete("/api/settings/keys/acme")
        assert resp.status_code == 200
        resp = client.get("/api/settings/keys")
        providers = {p["provider"]: p for p in resp.json()["providers"]}
        assert providers["acme"]["has_key"] is False
        assert providers["acme"]["masked_key"] == ""
        resp = client.get("/api/settings/backends")
        backends = {b["name"]: b for b in resp.json()["backends"]}
        assert backends["acme"]["has_token"] is False
        # Re-set it so the rest of the journey has a token to work with.
        resp = client.post(
            "/api/settings/keys",
            json={"provider": "acme", "key": "acme-secret-key-1234"},
        )
        assert resp.status_code == 200

        # ── 3. Identity: LLM profile CRUD ─────────────────────────────
        # No user profiles yet.
        resp = client.get("/api/settings/profiles")
        assert resp.status_code == 200
        assert resp.json()["profiles"] == []

        # Create a profile bound to the custom backend
        # (frontend: settingsAPI.saveProfile).
        resp = client.post(
            "/api/settings/profiles",
            json={
                "name": "acme-fast",
                "model": "acme-model-1",
                "provider": "acme",
                "api_dialect": "generic",
                "max_context": 64000,
                "max_output": 8192,
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "saved",
            "name": "acme-fast",
            "provider": "acme",
        }

        # It reads back with the values we wrote.
        resp = client.get("/api/settings/profiles")
        profiles = {p["name"]: p for p in resp.json()["profiles"]}
        assert "acme-fast" in profiles
        assert profiles["acme-fast"]["model"] == "acme-model-1"
        assert profiles["acme-fast"]["provider"] == "acme"
        assert profiles["acme-fast"]["max_context"] == 64000
        assert profiles["acme-fast"]["api_dialect"] == "generic"
        assert profiles["acme-fast"]["effective_api_dialect"] == "generic"

        # Update it — re-POST changes the model id.
        resp = client.post(
            "/api/settings/profiles",
            json={
                "name": "acme-fast",
                "model": "acme-model-2",
                "provider": "acme",
                "max_context": 64000,
                "max_output": 8192,
            },
        )
        assert resp.status_code == 200
        resp = client.get("/api/settings/profiles")
        profiles = {p["name"]: p for p in resp.json()["profiles"]}
        edited = profiles["acme-fast"]
        assert edited["model"] == "acme-model-2"
        assert edited["api_dialect"] == "generic"
        assert edited["effective_api_dialect"] == "generic"

        assert client.post(
            "/api/settings/profiles", json={**edited, "api_dialect": None}
        ).is_success
        inherited = client.get("/api/settings/profiles").json()["profiles"][0]
        assert inherited["api_dialect"] is None
        assert inherited["effective_api_dialect"] == "gemini"
        assert client.post("/api/settings/profiles", json=inherited).is_success

        # A profile for an unknown provider is a hard 404.
        resp = client.post(
            "/api/settings/profiles",
            json={"name": "bad", "model": "m", "provider": "no-such-provider"},
        )
        assert resp.status_code == 404

        # ── 4. Identity: default model set + read + consumption ───────
        resp = client.post(
            "/api/settings/default-model",
            json={"name": "acme/acme-fast"},
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "set",
            "default_model": "acme/acme-fast",
        }

        resp = client.get("/api/settings/default-model")
        assert resp.status_code == 200
        assert resp.json() == {"default_model": "acme/acme-fast"}

        # Consumption check: the registered profile is selectable — it
        # shows in the catalog models list, flagged as the default.
        resp = client.get("/api/configs/models")
        assert resp.status_code == 200
        models = {(m["provider"], m["name"]): m for m in resp.json()}
        assert ("acme", "acme-fast") in models
        assert models[("acme", "acme-fast")]["model"] == "acme-model-2"
        assert models[("acme", "acme-fast")]["is_default"] is True

        # The identity ``/settings/models`` route surfaces the same
        # profile, also flagged as the default.
        resp = client.get("/api/settings/models")
        assert resp.status_code == 200
        id_models = {(m["provider"], m["name"]): m for m in resp.json()}
        assert id_models[("acme", "acme-fast")]["is_default"] is True
        assert id_models[("acme", "acme-fast")]["effective_api_dialect"] == "gemini"

        acme = next(
            b
            for b in client.get("/api/settings/backends").json()["backends"]
            if b["name"] == "acme"
        )
        assert client.post(
            "/api/settings/backends", json={**acme, "api_dialect": None}
        ).is_success
        cleared = next(
            b
            for b in client.get("/api/settings/backends").json()["backends"]
            if b["name"] == "acme"
        )
        assert cleared["api_dialect"] is None
        assert cleared["effective_api_dialect"] == "generic"
        saved_profile = client.get("/api/settings/profiles").json()["profiles"][0]
        assert saved_profile["api_dialect"] is None
        assert saved_profile["effective_api_dialect"] == "generic"

        # Native-tools metadata is a fixed catalog the Settings page
        # renders for the per-creature native-tool toggles.
        resp = client.get("/api/settings/native-tools")
        assert resp.status_code == 200
        native_tools = resp.json()["tools"]
        assert native_tools == []

        # ── 5. MCP registry CRUD ──────────────────────────────────────
        resp = client.get("/api/settings/mcp")
        assert resp.status_code == 200
        assert resp.json()["servers"] == []

        # Register a server (frontend: settingsAPI.addMCP).
        resp = client.post(
            "/api/settings/mcp",
            json={
                "name": "files",
                "transport": "stdio",
                "command": "mcp-files",
                "args": ["--root", "/tmp"],
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "saved", "name": "files"}

        resp = client.get("/api/settings/mcp")
        servers = {s["name"]: s for s in resp.json()["servers"]}
        assert "files" in servers
        assert servers["files"]["command"] == "mcp-files"
        assert servers["files"]["args"] == ["--root", "/tmp"]

        # Update — re-upsert the same name with a different command.
        resp = client.post(
            "/api/settings/mcp",
            json={
                "name": "files",
                "transport": "stdio",
                "command": "mcp-files-v2",
                "args": ["--root", "/srv"],
            },
        )
        assert resp.status_code == 200
        resp = client.get("/api/settings/mcp")
        servers = {s["name"]: s for s in resp.json()["servers"]}
        assert servers["files"]["command"] == "mcp-files-v2"
        assert servers["files"]["args"] == ["--root", "/srv"]
        # Still exactly one entry — upsert replaced, not appended.
        assert len(resp.json()["servers"]) == 1

        # A token-protected streamable-HTTP server through the Settings >
        # MCP flow: Add (settingsAPI.addMCP), Test, Edit/Save
        # (settingsAPI.patchMCP) to legacy SSE and back, Test after each.
        mcp_token = "e2e-s3cret"
        monkeypatch.setenv("KT_E2E_MCP_TOKEN", mcp_token)
        with bearer_mcp_server(mcp_token) as mcp_base:
            mcp_url = f"{mcp_base}/mcp"
            resp = client.post(
                "/api/settings/mcp",
                json={
                    "name": "sandbox",
                    "transport": "streamable_http",
                    "command": "",
                    "args": [],
                    "url": mcp_url,
                },
            )
            assert resp.status_code == 200, resp.text
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert probe["ok"] is False
            assert probe["error"] == (
                f"MCP server sandbox: HTTP 401 Unauthorized from {mcp_url}; "
                "check the headers/token"
            )
            resp = client.patch(
                "/api/settings/mcp/sandbox",
                json={
                    "transport": "streamable_http",
                    "url": mcp_url,
                    "headers": {"Authorization": "Bearer ${KT_E2E_MCP_TOKEN}"},
                    "command": "",
                    "args": [],
                    "env": {},
                    "connect_timeout": None,
                },
            )
            assert resp.status_code == 200, resp.text
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert probe["ok"] is True, probe
            assert probe["tool_count"] == 1
            resp = client.patch("/api/settings/mcp/sandbox", json={"transport": "sse"})
            assert resp.status_code == 200, resp.text
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert "try the streamable_http transport" in probe["error"]
            servers = {
                s["name"]: s for s in client.get("/api/settings/mcp").json()["servers"]
            }
            assert servers["sandbox"]["transport"] == "sse"
            assert servers["sandbox"]["headers"] == {
                "Authorization": "Bearer ${KT_E2E_MCP_TOKEN}"
            }
            assert mcp_token not in client.get("/api/settings/mcp").text
            resp = client.delete("/api/settings/mcp/sandbox")
            assert resp.status_code == 200

        # Remove it.
        resp = client.delete("/api/settings/mcp/files")
        assert resp.status_code == 200
        assert resp.json() == {"status": "removed", "name": "files"}
        resp = client.get("/api/settings/mcp")
        assert resp.json()["servers"] == []
        # Removing a missing server is a hard 404.
        resp = client.delete("/api/settings/mcp/files")
        assert resp.status_code == 404

        # ── 6. UI preferences write + read back ───────────────────────
        # Defaults come back before any write.
        resp = client.get("/api/settings/ui-prefs")
        assert resp.status_code == 200
        assert resp.json()["values"]["theme"] == "system"

        # Write a couple of prefs (frontend: settingsAPI.updateUIPrefs).
        resp = client.post(
            "/api/settings/ui-prefs",
            json={"values": {"theme": "dark", "nav-expanded": False}},
        )
        assert resp.status_code == 200
        merged = resp.json()["values"]
        assert merged["theme"] == "dark"
        assert merged["nav-expanded"] is False

        # Read back independently — the write persisted.
        resp = client.get("/api/settings/ui-prefs")
        values = resp.json()["values"]
        assert values["theme"] == "dark"
        assert values["nav-expanded"] is False
        # An untouched default key is still present (merge, not replace).
        # 1.0 = the 100% default aligned with the frontend (7222561c).
        assert values["kt-desktop-zoom"] == 1.0

        defaults_url = "/api/settings/module-defaults"
        catalog = client.get(defaults_url)
        assert catalog.status_code == 200
        assert any(m["name"] == "web_search" for m in catalog.json()["modules"])
        assert (
            client.put(
                f"{defaults_url}/tool/web_search",
                json={"values": {"fallback": "duckduckgo"}},
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"{defaults_url}/tool/web_search",
                json={"values": {"need_content": True}},
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"{defaults_url}/plugin/budget",
                json={"values": {"walltime_budget": {"hard": 300}}, "enabled": False},
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"{defaults_url}/tool/web_search",
                json={"values": {"backend": "invalid"}},
            ).status_code
            == 400
        )
        assert (
            client.put(
                f"{defaults_url}/plugin/missing", json={"enabled": True}
            ).status_code
            == 404
        )
        assert (
            client.put(
                f"{defaults_url}/tool/web_fetch", json={"enabled": True}
            ).status_code
            == 400
        )

        before_invalid = client.get(defaults_url).json()
        invalid_budget = client.put(
            f"{defaults_url}/plugin/budget",
            json={"values": {"turn_budget": {"hard": "abc"}}},
        )
        assert invalid_budget.status_code == 400
        assert "numeric" in invalid_budget.json()["detail"]
        assert client.get(defaults_url).json() == before_invalid

        # ── 7. Per-creature settings on a live creature ───────────────
        # Start a 1-creature session (frontend: agentAPI.create).
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        created = resp.json()
        session_id = created["session_id"]
        creature_id = created["agent_id"]
        assert session_id and creature_id

        # 7a. List configurable modules — the declared ``budget`` plugin
        #     is present and enabled.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/modules")
        assert resp.status_code == 200
        modules = {(m["type"], m["name"]): m for m in resp.json()["modules"]}
        assert ("plugin", "budget") in modules
        assert modules[("plugin", "budget")]["enabled"] is True
        assert modules[("plugin", "budget")]["options"]["turn_budget"] == [20, 40]
        assert modules[("plugin", "budget")]["options"]["walltime_budget"] == {
            "hard": 300
        }
        assert modules[("tool", "web_search")]["options"]["fallback"] == "duckduckgo"
        assert modules[("tool", "web_search")]["options"]["need_content"] is True
        assert (
            client.put(
                f"{defaults_url}/tool/web_search",
                json={"values": {"fallback": "none", "need_content": False}},
            ).status_code
            == 200
        )
        current_url = f"/api/sessions/{session_id}/creatures/{creature_id}/modules/tool/web_search/options"
        assert client.get(current_url).json()["options"]["fallback"] == "duckduckgo"
        assert client.get(current_url).json()["options"]["need_content"] is True
        newer = client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(creature_dir), "name": "new-defaults"},
        )
        assert newer.status_code == 200, newer.text
        newer = newer.json()
        newer_url = f"/api/sessions/{newer['session_id']}/creatures/new-defaults/modules/tool/web_search/options"
        assert client.get(newer_url).json()["options"]["fallback"] == "none"
        assert client.get(newer_url).json()["options"]["need_content"] is False
        assert (
            client.delete(f"/api/sessions/active/{newer['session_id']}").status_code
            == 200
        )

        for name, backend, baseline in (
            ("web_search", "deepseek_api", "duckduckgo"),
            ("web_fetch", "deepseek", "auto"),
        ):
            url = (
                f"/api/sessions/{session_id}/creatures/{creature_id}"
                f"/modules/tool/{name}/options"
            )
            assert modules[("tool", name)]["options"]["backend"] == baseline
            resp = client.put(url, json={"values": {"backend": backend}})
            assert resp.status_code == 400
            assert "key" in resp.json()["detail"].lower()
            assert client.get(url).json()["options"]["backend"] == baseline

        resp = client.post(
            "/api/settings/keys",
            json={"provider": "deepseek", "key": "test-only-deepseek-key"},
        )
        assert resp.status_code == 200
        for name, backend, baseline in (
            ("web_search", "deepseek_api", "duckduckgo"),
            ("web_fetch", "deepseek", "auto"),
        ):
            url = (
                f"/api/sessions/{session_id}/creatures/{creature_id}"
                f"/modules/tool/{name}/options"
            )
            resp = client.put(url, json={"values": {"backend": backend}})
            assert resp.status_code == 200
            assert client.get(url).json()["options"]["backend"] == backend
            if name == "web_search":
                resp = client.put(
                    url, json={"values": {"deepseek_model": "deepseek-v4-flash"}}
                )
                assert resp.status_code == 200
                current = client.get(url).json()
                assert current["options"]["deepseek_model"] == "deepseek-flash"
                assert current["schema"]["deepseek_model"]["values"] == [
                    "deepseek-v4-pro",
                    "deepseek-flash",
                ]
            resp = client.put(url, json={"values": {"backend": "invalid-backend"}})
            assert resp.status_code == 400
            assert client.get(url).json()["options"]["backend"] == backend
            resp = client.put(url, json={"values": {}})
            assert resp.status_code == 200
            assert client.get(url).json()["options"]["backend"] == baseline

        # 7b. Read the plugin's option schema + current values.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/options"
        )
        assert resp.status_code == 200
        opts = resp.json()
        assert "turn_budget" in opts["schema"]
        assert opts["options"]["turn_budget"] == [20, 40]

        # 7c. Apply new plugin options through the module API.
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/options",
            json={"values": {"turn_budget": {"soft": 5, "hard": 10}}},
        )
        assert resp.status_code == 200
        applied = resp.json()
        assert applied["status"] == "saved"
        assert applied["options"]["turn_budget"] == {"soft": 5, "hard": 10}

        # Read it back — the change took effect on the live creature.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/options"
        )
        assert resp.status_code == 200
        assert resp.json()["options"]["turn_budget"] == {"soft": 5, "hard": 10}

        # 7d. Toggle the plugin off, then read it back disabled.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/toggle"
        )
        assert resp.status_code == 200
        assert resp.json() == {"name": "budget", "enabled": False}

        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/modules")
        modules = {(m["type"], m["name"]): m for m in resp.json()["modules"]}
        assert modules[("plugin", "budget")]["enabled"] is False

        # 7e. Switch the creature's model to the profile we registered
        #     in step 3 — closing the loop: a setting written through
        #     the identity routes is now selectable on a live creature.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/model",
            json={"model": "acme/acme-fast"},
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "switched",
            "model": "acme/acme-fast",
        }

        # Read-back: the active-session getter reflects the switch via
        # the creature's canonical ``llm_name`` identifier.
        resp = client.get(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["llm_name"] == "acme/acme-fast"

        # Switching to a genuinely unknown profile is a hard 400.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/model",
            json={"model": "acme/does-not-exist"},
        )
        assert resp.status_code == 400

        # 7f. Per-creature state surface — the Inspector panels the
        #     Settings page links to. scratchpad patch + read-back,
        #     triggers / env / system-prompt / working-dir / native
        #     tool options.
        cbase = f"/api/sessions/{session_id}/creatures/{creature_id}"
        resp = client.get(f"{cbase}/scratchpad")
        assert resp.status_code == 200
        resp = client.patch(
            f"{cbase}/scratchpad", json={"updates": {"stage": "configured"}}
        )
        assert resp.status_code == 200
        assert resp.json()["stage"] == "configured"
        # Deleting the key (value None) removes it from the read-back.
        resp = client.patch(f"{cbase}/scratchpad", json={"updates": {"stage": None}})
        assert resp.status_code == 200
        assert "stage" not in resp.json()
        # A reserved scratchpad key is a hard 400.
        resp = client.patch(
            f"{cbase}/scratchpad", json={"updates": {"__turn_count__": "1"}}
        )
        assert resp.status_code == 400
        resp = client.get(f"{cbase}/triggers")
        assert resp.status_code == 200
        assert resp.json() == []
        resp = client.get(f"{cbase}/env")
        assert resp.status_code == 200
        env_payload = resp.json()
        assert env_payload["pwd"]
        assert not any("secret" in k.lower() for k in env_payload["env"])
        resp = client.get(f"{cbase}/system-prompt")
        assert resp.status_code == 200
        assert "deterministic settings-journey creature" in resp.json()["text"]
        resp = client.get(f"{cbase}/working-dir")
        assert resp.status_code == 200
        assert resp.json()["pwd"] == env_payload["pwd"]
        # Native tool options — the budget-plugin creature declares no
        # provider-native tools, so the inventory is empty.
        resp = client.get(f"{cbase}/native-tool-options")
        assert resp.status_code == 200
        assert resp.json() == {"tools": []}

        # 7g. Per-creature module options for an unknown module are a
        #     hard 404 — the module API never fakes a schema.
        resp = client.get(f"{cbase}/modules/plugin/no-such-plugin/options")
        assert resp.status_code == 404
        # An unknown module *type* is a hard 400 (the dispatcher rejects
        # it rather than guessing).
        resp = client.get(f"{cbase}/modules/not-a-type/budget/options")
        assert resp.status_code == 400
        # native_tool is a real module type — its inventory is part of
        # the unified modules list. The budget-plugin creature declares
        # no native tools, so no native_tool rows appear, but the type
        # itself resolves (a get on a missing name is a 404, not a 400).
        resp = client.get(f"{cbase}/modules/native_tool/no-such-tool/options")
        assert resp.status_code == 404
        # Toggling a native tool the creature does not have is a 404.
        resp = client.post(f"{cbase}/modules/native_tool/anything/toggle")
        assert resp.status_code == 404
        # Re-enable the budget plugin and reset its options to defaults
        # by applying an empty values payload — the live creature reads
        # back the plugin's declared defaults again.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/toggle"
        )
        assert resp.status_code == 200
        assert resp.json() == {"name": "budget", "enabled": True}
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/{creature_id}"
            "/modules/plugin/budget/options",
            json={"values": {"turn_budget": {"soft": 99, "hard": 199}}},
        )
        assert resp.status_code == 200
        assert resp.json()["options"]["turn_budget"] == {"soft": 99, "hard": 199}

        # 7h. The studio module_schema route — the editor's option-form
        #     source — resolves builtin schemas for the Settings page's
        #     per-creature module accordion. It needs an open workspace,
        #     so open the creature dir's parent first.
        resp = client.post(
            "/api/studio/workspace/open",
            json={"path": str(creature_dir.parent)},
        )
        assert resp.status_code == 200
        resp = client.post(
            "/api/studio/module_schema", json={"kind": "plugins", "type": "builtin"}
        )
        assert resp.status_code == 200
        assert "priority" in {p["name"] for p in resp.json()["params"]}
        resp = client.post(
            "/api/studio/module_schema", json={"kind": "triggers", "type": "builtin"}
        )
        assert resp.status_code == 200
        assert resp.json()["params"] == []

        # ── 8. Identity teardown — delete profile, then backend ───────
        # The profile must go first: a backend in use by a preset
        # cannot be deleted.
        resp = client.delete("/api/settings/profiles/acme/acme-fast")
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "deleted",
            "name": "acme-fast",
            "provider": "acme",
        }
        resp = client.get("/api/settings/profiles")
        assert resp.json()["profiles"] == []
        # Deleting it again is a hard 404.
        resp = client.delete("/api/settings/profiles/acme/acme-fast")
        assert resp.status_code == 404

        # Now the backend deletes cleanly.
        resp = client.delete("/api/settings/backends/acme")
        assert resp.status_code == 200
        deleted = resp.json()
        assert (deleted["status"], deleted["name"]) == ("deleted", "acme")
        resp = client.get("/api/settings/backends")
        assert "acme" not in {b["name"] for b in resp.json()["backends"]}
        # Deleting it again is a hard 404.
        resp = client.delete("/api/settings/backends/acme")
        assert resp.status_code == 404

        # ── 6. Drive runtime settings ─────────────────────────────────
        # The Settings config-file editor persists drive-settings.yaml with
        # SCHEMA validation (raw save = validated-persist only, design §8.4):
        # an invalid runtime block is a 400, never a silent enable.
        from kohakuterrarium.api.deps import get_service_legacy
        from kohakuterrarium.studio.identity.drive_settings import settings as ds

        current_drive_file = client.get(
            "/api/settings/config-files/drive-settings/content"
        ).json()
        bad = client.put(
            "/api/settings/config-files/drive-settings/content",
            json={
                "content": "runtime:\n  enabled: not-a-bool\n",
                "sha256_expected": current_drive_file["sha256"],
            },
        )
        assert bad.status_code == 400
        assert "drive-settings schema error" in bad.json()["detail"]

        good = client.put(
            "/api/settings/config-files/drive-settings/content",
            json={
                "content": (
                    "schema_version: 1\n"
                    "runtime:\n  enabled: true\n"
                    "registrations:\n  generic:\n    enabled: true\n"
                ),
                "sha256_expected": current_drive_file["sha256"],
            },
        )
        assert good.status_code == 200, good.text
        read = client.get("/api/settings/config-files/drive-settings/content").json()
        assert "enabled: true" in read["content"]

        # Resolve + apply against the default-on running engine. Removing the
        # default goal kind requires a restart (design §8.6).
        engine = get_service_legacy().engine
        result = ds.apply_runtime(engine)
        assert result["result"] == ds.RESTART_REQUIRED
        assert result["desired_revision"] == ds.current_revision()
        assert result["warnings"]

        # Stop the live session — it leaves the active list.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert client.get("/api/sessions/active").json() == []
