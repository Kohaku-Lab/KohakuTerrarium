"""Unit tests for :mod:`kohakuterrarium.laboratory.adapters.studio.identity`."""

import asyncio

from kohakuterrarium.llm.profiles.resolve import LLMPreset, save_profile
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.adapters.studio import identity as mod
from kohakuterrarium.laboratory.adapters.studio.identity import StudioIdentityAdapter


class _FakeNode:
    def __init__(self):
        self.registered = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        self.registered.pop(ns, None)


def _msg(type_, body=None) -> AppMessage:
    return AppMessage(
        namespace=StudioIdentityAdapter.NAMESPACE,
        type=type_,
        body=body or {},
        sender_node=HOST_NODE_ID,
        request_id=None,
        in_reply_to=None,
    )


# ── construction ────────────────────────────────────────────────


class TestConstruction:
    def test_init_and_detach(self):
        node = _FakeNode()
        adapter = StudioIdentityAdapter(node)
        assert StudioIdentityAdapter.NAMESPACE in node.registered
        adapter.detach()
        assert StudioIdentityAdapter.NAMESPACE in node.unregistered


# ── get_api_key ─────────────────────────────────────────────────


class TestGetApiKey:
    async def test_known_key(self, monkeypatch):
        monkeypatch.setattr(mod, "get_existing_key", lambda p: "sk-abc")
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_api_key", {"provider": "openai"}))
        assert out == {"key": "sk-abc"}

    async def test_missing_provider(self, monkeypatch):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_api_key", {}))
        assert out["error"]["kind"] == "invalid"

    async def test_missing_key_returns_not_found(self, monkeypatch):
        monkeypatch.setattr(mod, "get_existing_key", lambda p: "")
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_api_key", {"provider": "openai"}))
        assert out["error"]["kind"] == "not_found"


# ── get_profile / list_profiles ─────────────────────────────────


class TestGetProfile:
    async def test_provider_qualified_profile(self):
        for provider in ("deepseek", "qwen"):
            save_profile(LLMPreset("shared", f"{provider}-model", provider))
        adapter = StudioIdentityAdapter(_FakeNode())

        async def fetch(name):
            return await adapter._dispatch(_msg("get_profile", {"name": name}))

        assert (await fetch("qwen/shared"))["profile"]["model"] == "qwen-model"
        assert (await fetch("shared"))["error"]["kind"] == "invalid"
        assert (await fetch("other/shared"))["error"]["kind"] == "not_found"

    async def test_known_profile(self):
        save_profile(LLMPreset("p1", "x", "openai"))
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_profile", {"name": "p1"}))
        assert out["profile"]["name"] == "p1" and out["profile"]["model"] == "x"

    async def test_missing(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_profile", {"name": "p1"}))
        assert out["error"]["kind"] == "not_found"

    async def test_builtin_profile_can_prewarm_worker_credentials(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(
            _msg("get_profile", {"provider": "codex", "name": "gpt-6-sol"})
        )
        assert out["profile"]["backend_type"] == "codex"
        assert out["profile"]["provider"] == "codex"
        assert out["profile"]["variation_groups"]

    async def test_missing_name(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_profile", {}))
        assert out["error"]["kind"] == "invalid"

    async def test_list_profiles(self, monkeypatch):
        monkeypatch.setattr(mod, "list_profiles_payload", lambda: [{"name": "p1"}])
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("list_profiles"))
        assert out == {"profiles": [{"name": "p1"}]}


# ── MCP servers ─────────────────────────────────────────────────


class TestMcpServers:
    async def test_get_mcp_server_known(self, monkeypatch):
        monkeypatch.setattr(mod, "load_servers", lambda: [{"name": "s1"}])
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_mcp_server", {"name": "s1"}))
        assert out == {"server": {"name": "s1"}}

    async def test_get_mcp_server_missing(self, monkeypatch):
        monkeypatch.setattr(mod, "load_servers", lambda: [])
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_mcp_server", {"name": "s1"}))
        assert out["error"]["kind"] == "not_found"

    async def test_get_mcp_server_missing_name(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_mcp_server", {}))
        assert out["error"]["kind"] == "invalid"

    async def test_the_host_edits_the_servers_of_this_machine(self, monkeypatch):
        """Added, changed, not changed from an old state, and taken away again."""
        adapter = StudioIdentityAdapter(_FakeNode())

        async def ask(op, **body):
            return await adapter._dispatch(_msg(op, body))

        server = {"name": "fs", "transport": "stdio", "command": "npx"}
        await ask("save_mcp_server", server=server)
        [row] = (await ask("list_mcp_servers"))["servers"]
        assert (row["command"], row["probe_timeout"]) == ("npx", 185.0)
        change = {"name": "fs", "based_on": row}
        await ask("change_mcp_server", **change, changes={"command": "uvx"})
        late = await ask("change_mcp_server", **change, changes={"command": "bun"})
        assert late["error"]["kind"] == "changed"
        [row] = (await ask("list_mcp_servers"))["servers"]
        assert row["command"] == "uvx"
        await ask("remove_mcp_server", name="fs")
        assert await ask("list_mcp_servers") == {"servers": []}


# ── codex sign-in by code ───────────────────────────────────────


class TestCodexLoginByCode:
    async def test_the_code_comes_first_and_the_end_when_asked(self, monkeypatch):
        finish = asyncio.Event()

        async def login(*, way, on_device_code):
            assert way == "code"
            on_device_code("https://x/device", "AB-12", 900)
            await finish.wait()
            return {"status": "ok", "expires_at": 7.0}

        monkeypatch.setattr(mod, "codex_login_async", login)
        adapter = StudioIdentityAdapter(_FakeNode())
        shown = await adapter._dispatch(_msg("codex_login_code"))
        assert shown == {"url": "https://x/device", "code": "AB-12", "seconds": 900}
        waiting = asyncio.create_task(adapter._dispatch(_msg("codex_login_wait")))
        await asyncio.sleep(0)
        assert not waiting.done()
        finish.set()
        assert await waiting == {"status": "ok", "expires_at": 7.0}

    async def test_a_new_one_ends_the_earlier_one_and_detaching_ends_both(
        self, monkeypatch
    ):
        ended = []

        async def login(*, way, on_device_code):
            on_device_code("https://x/device", "AB-12", 900)
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(way)

        monkeypatch.setattr(mod, "codex_login_async", login)
        adapter = StudioIdentityAdapter(_FakeNode())
        nothing = await adapter._dispatch(_msg("codex_login_wait"))
        assert nothing["error"]["kind"] == "invalid"
        await adapter._dispatch(_msg("codex_login_code"))
        first = asyncio.create_task(adapter._dispatch(_msg("codex_login_wait")))
        await asyncio.sleep(0)
        await adapter._dispatch(_msg("codex_login_code"))
        assert "took the place" in (await first)["error"]["message"]
        assert ended == ["code"]
        adapter.detach()
        await asyncio.sleep(0.01)
        assert ended == ["code"] * 2

    async def test_two_at_once_leave_the_later_one_and_answer_both(self, monkeypatch):
        gate = asyncio.Event()

        async def login(*, way, on_device_code):
            await gate.wait()
            on_device_code("https://x/device", "AB-12", 900)
            await asyncio.Event().wait()

        monkeypatch.setattr(mod, "codex_login_async", login)
        adapter = StudioIdentityAdapter(_FakeNode())
        first = asyncio.create_task(adapter._dispatch(_msg("codex_login_code")))
        await asyncio.sleep(0.01)
        second = asyncio.create_task(adapter._dispatch(_msg("codex_login_code")))
        await asyncio.sleep(0.01)
        gate.set()
        assert "took the place" in (await first)["error"]["message"]
        assert (await second)["code"] == "AB-12"
        adapter.detach()

    async def test_a_sign_in_that_gives_no_code_says_why(self, monkeypatch):
        async def login(*, way, on_device_code):
            raise SignInFailed("code_off", service="ChatGPT")

        monkeypatch.setattr(mod, "codex_login_async", login)
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("codex_login_code"))
        assert "does not offer the sign-in with a code" in out["error"]["message"]


# ── unknown type ────────────────────────────────────────────────


class TestUnknown:
    async def test_unknown_type(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("mystery"))
        assert out["error"]["kind"] == "unknown_type"


# ── error mapping: LookupError ──────────────────────────────────


class TestLookupErrorMapping:
    async def test_lookup_error_maps_to_not_found(self, monkeypatch):
        # A LookupError that is NOT a KeyError (KeyError has its own
        # earlier arm) is still translated to the ``not_found`` kind.
        adapter = StudioIdentityAdapter(_FakeNode())

        def _boom(body):
            raise LookupError("profile registry offline")

        monkeypatch.setattr(adapter, "_op_get_profile", _boom)
        out = await adapter._dispatch(_msg("get_profile", {"name": "p"}))
        assert out["error"]["kind"] == "not_found"
        assert "profile registry offline" in out["error"]["message"]


# ── get_codex_token ─────────────────────────────────────────────


class TestGetCodexToken:
    async def test_known(self, monkeypatch):
        from kohakuterrarium.llm.codex.auth import CodexTokens

        def _fake_load(cls, path=None):
            return CodexTokens(
                access_token="at-1",
                refresh_token="rt-1",
                expires_at=9999999999,
                id_token="id-1",
                account_id="acc-1",
            )

        monkeypatch.setattr(mod.CodexTokens, "load", classmethod(_fake_load))
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_codex_token"))
        assert out["tokens"].pop("expires_in") > 0
        assert out == {
            "tokens": {
                "access_token": "at-1",
                "expires_at": 9999999999,
                "account_id": "acc-1",
            }
        }

    async def test_missing(self, monkeypatch):
        monkeypatch.setattr(
            mod.CodexTokens, "load", classmethod(lambda cls, path=None: None)
        )
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("get_codex_token"))
        assert out.get("error", {}).get("kind") == "not_found"


# ── codex_usage / codex_reset_consume ───────────────────────────


class TestCodexAccount:
    async def test_usage_dispatches_to_usage_fn(self, monkeypatch):
        # Regression guard: the verb must dispatch to the node-local
        # usage client, NOT fall through to the unknown-type arm.
        async def fake_usage():
            return {"status": "ok", "source": "live", "snapshots": []}

        monkeypatch.setattr(mod, "codex_get_usage", fake_usage)
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("codex_usage"))
        assert out == {"status": "ok", "source": "live", "snapshots": []}
        assert "error" not in out

    async def test_reset_consume_passes_body_params(self, monkeypatch):
        seen = {}

        async def fake_consume(*, idempotency_key=None, credit_id=None):
            seen["idempotency_key"] = idempotency_key
            seen["credit_id"] = credit_id
            return {"outcome": "reset", "idempotency_key": idempotency_key}

        monkeypatch.setattr(mod, "codex_consume_reset_credit", fake_consume)
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(
            _msg("codex_reset_consume", {"idempotency_key": "k1", "credit_id": "c1"})
        )
        assert seen == {"idempotency_key": "k1", "credit_id": "c1"}
        assert out["outcome"] == "reset"

    async def test_reset_consume_empty_strings_become_none(self, monkeypatch):
        seen = {}

        async def fake_consume(*, idempotency_key=None, credit_id=None):
            seen["idempotency_key"] = idempotency_key
            seen["credit_id"] = credit_id
            return {"outcome": "nothingToReset", "idempotency_key": "gen"}

        monkeypatch.setattr(mod, "codex_consume_reset_credit", fake_consume)
        adapter = StudioIdentityAdapter(_FakeNode())
        await adapter._dispatch(
            _msg("codex_reset_consume", {"idempotency_key": "", "credit_id": ""})
        )
        # Empty strings normalize to None so the client generates a key
        # and redeems any credit (never sends an empty credit_id).
        assert seen == {"idempotency_key": None, "credit_id": None}


class TestGrokUsageDispatch:
    async def test_grok_usage_dispatches_to_node_local_service(self, monkeypatch):
        async def fake_usage():
            return {"status": "not_logged_in", "source": "live", "products": []}

        monkeypatch.setattr(mod, "grok_get_usage", fake_usage)
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(_msg("grok_usage"))
        assert out == {"status": "not_logged_in", "source": "live", "products": []}
        assert "error" not in out
