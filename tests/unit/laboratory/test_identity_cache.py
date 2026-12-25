"""Unit tests for :mod:`kohakuterrarium.laboratory.identity_cache`."""

import asyncio
import time

import pytest

from kohakuterrarium.laboratory._internal.client import RequestRefusedError
from kohakuterrarium.llm.profiles.resolve import LLMPreset, save_profile
from kohakuterrarium.llm.presets.store import set_remote_preset, clear_remote_presets
from kohakuterrarium.laboratory.identity_cache import (
    DEFAULT_KEY_TTL_SECONDS,
    IdentityCache,
    IdentityNotFound,
)

from tests.helpers.waiting import wait_until


class _FakeSender:
    def __init__(self, responses=None, error=None, count_request=False):
        self.responses = responses or {}
        self.error = error
        self.calls = []
        self.count_request = count_request

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.calls.append((to_node, namespace, type, body))
        if self.error:
            return {"error": self.error}
        return self.responses.get(type)


# ── get_api_key ──────────────────────────────────────────────────


class TestGetApiKey:
    async def test_fetches_and_caches(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "sk-abc"}})
        c = IdentityCache(sender)
        out = await c.get_api_key("openai")
        assert out == "sk-abc"
        # Second call uses cache.
        out2 = await c.get_api_key("openai")
        assert out2 == "sk-abc"
        # Only one underlying request.
        assert len(sender.calls) == 1

    async def test_concurrent_fetch_coalesces(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "sk"}})
        c = IdentityCache(sender)
        # Run several concurrent fetches.
        results = await asyncio.gather(
            c.get_api_key("p"),
            c.get_api_key("p"),
            c.get_api_key("p"),
        )
        assert results == ["sk", "sk", "sk"]
        # Only one wire request.
        assert len(sender.calls) == 1

    async def test_lock_re_check_serves_waiters_from_cache(self):
        # A genuinely slow fetch: while the first task holds the lock and
        # awaits the wire, the other two block on the lock. When they
        # acquire it they must hit the post-lock re-check and return the
        # now-cached value WITHOUT a second wire request.
        gate = asyncio.Event()

        class _SlowSender:
            def __init__(self):
                self.calls = 0

            async def request(self, *, to_node, namespace, type, body, timeout):
                self.calls += 1
                await gate.wait()
                return {"key": "sk-slow"}

        sender = _SlowSender()
        c = IdentityCache(sender)
        first = asyncio.create_task(c.get_api_key("p"))
        # Let ``first`` reach ``await fetcher`` and take the lock.
        await asyncio.sleep(0.02)
        second = asyncio.create_task(c.get_api_key("p"))
        third = asyncio.create_task(c.get_api_key("p"))
        await asyncio.sleep(0.02)
        # Release the wire — first completes, then the queued waiters
        # acquire the lock and serve from the freshly-populated cache.
        gate.set()
        results = await asyncio.gather(first, second, third)
        assert results == ["sk-slow", "sk-slow", "sk-slow"]
        # Exactly one wire request despite three concurrent callers.
        assert sender.calls == 1

    async def test_not_found_raises(self):
        sender = _FakeSender(error={"kind": "not_found", "message": "no key"})
        c = IdentityCache(sender)
        with pytest.raises(IdentityNotFound):
            await c.get_api_key("openai")

    async def test_invalid_error_raises_value_error(self):
        sender = _FakeSender(error={"kind": "invalid", "message": "bad"})
        c = IdentityCache(sender)
        with pytest.raises(ValueError):
            await c.get_api_key("openai")

    async def test_unknown_error_raises_runtime(self):
        sender = _FakeSender(error={"kind": "boom", "message": "x"})
        c = IdentityCache(sender)
        with pytest.raises(RuntimeError):
            await c.get_api_key("openai")


# ── get_profile / get_mcp_server ────────────────────────────────


class TestGetProfileAndMCP:
    async def test_get_profile(self):
        sender = _FakeSender(
            responses={"get_profile": {"profile": {"name": "p", "model": "x"}}}
        )
        c = IdentityCache(sender)
        out = await c.get_profile("p")
        assert out == {"name": "p", "model": "x"}

    async def test_expired_host_profile_refetches_and_local_edit_wins(self):
        remote = dict(name="shared", provider="qwen", model="fresh")
        sender = _FakeSender(responses={"get_profile": {"profile": remote}})
        cache = IdentityCache(sender, profile_ttl=0)
        set_remote_preset("qwen", "shared", LLMPreset("shared", "old", "qwen"))
        try:
            assert (await cache.get_profile("qwen/shared"))["model"] == "fresh"
            save_profile(LLMPreset("shared", "local", "qwen"))
            assert (await cache.get_profile("qwen/shared"))["model"] == "local"
            assert len(sender.calls) == 1
        finally:
            clear_remote_presets()

    async def test_old_hosts_can_omit_builtin_and_cannot_supply_another_provider(self):
        cache = IdentityCache(
            _FakeSender(error={"kind": "not_found", "message": "missing"})
        )
        assert (await cache.get_profile("codex/gpt-6-sol"))["backend_type"] == "codex"
        wrong = IdentityCache(
            _FakeSender(responses={"get_profile": {"profile": {"provider": "other"}}})
        )
        with pytest.raises(IdentityNotFound):
            await wrong.get_profile("qwen/shared")

    async def test_get_mcp_server(self):
        sender = _FakeSender(
            responses={"get_mcp_server": {"server": {"name": "s", "url": "u"}}}
        )
        c = IdentityCache(sender)
        out = await c.get_mcp_server("s")
        assert out == {"name": "s", "url": "u"}


# ── sync_api_key ─────────────────────────────────────────────────


class TestSyncApiKey:
    async def test_returns_empty_when_not_cached(self):
        sender = _FakeSender()
        c = IdentityCache(sender)
        assert c.sync_api_key("openai") == ""

    async def test_returns_cached_value(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "sk-abc"}})
        c = IdentityCache(sender)
        await c.get_api_key("openai")
        assert c.sync_api_key("openai") == "sk-abc"

    async def test_a_key_past_its_time_is_used_while_it_is_renewed(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "old"}})
        c = IdentityCache(sender, key_ttl=0.0)
        await c.get_api_key("openai")
        await asyncio.sleep(0.02)
        sender.responses["get_api_key"] = {"key": "new"}
        # Any thread may build a model.
        assert await asyncio.to_thread(c.sync_api_key, "openai") == "old"
        await wait_until(lambda: len(sender.calls) == 2)
        assert c.sync_api_key("openai") == "new"

    async def test_a_key_the_host_removed_is_gone_after_one_use(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "old"}})
        c = IdentityCache(sender, key_ttl=0.0)
        await c.get_api_key("openai")
        await asyncio.sleep(0.02)
        sender.error = {"kind": "not_found", "message": "no key"}
        assert c.sync_api_key("openai") == "old"
        await wait_until(lambda: c.sync_api_key("openai") == "")

    async def test_a_host_that_is_away_takes_no_key_back(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "old"}})
        c = IdentityCache(sender, key_ttl=0.0)
        await c.get_api_key("openai")
        await asyncio.sleep(0.02)
        sender.responses.clear()  # A request without an answer fails.
        c.sync_api_key("openai")
        await wait_until(lambda: len(sender.calls) == 2)
        await asyncio.sleep(0.02)
        assert c.sync_api_key("openai") == "old"


# ── prefetch_for_provider ────────────────────────────────────────


class TestPrefetch:
    async def test_silent_on_not_found(self):
        sender = _FakeSender(error={"kind": "not_found", "message": "no"})
        c = IdentityCache(sender)
        # Doesn't raise even though there's no key.
        await c.prefetch_for_provider("openai")

    async def test_populates_cache(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "k"}})
        c = IdentityCache(sender)
        await c.prefetch_for_provider("openai")
        assert c.sync_api_key("openai") == "k"


# ── invalidate ───────────────────────────────────────────────────


class TestInvalidate:
    async def test_invalidate_all(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "k"}})
        c = IdentityCache(sender)
        await c.get_api_key("openai")
        c.invalidate(kind="all")
        assert c.sync_api_key("openai") == ""

    async def test_invalidate_specific(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "k"}})
        c = IdentityCache(sender)
        await c.get_api_key("openai")
        c.invalidate(kind="key", name="openai")
        assert c.sync_api_key("openai") == ""

    async def test_invalidate_kind_all_entries(self):
        sender = _FakeSender(responses={"get_api_key": {"key": "k"}})
        c = IdentityCache(sender)
        await c.get_api_key("a")
        await c.get_api_key("b")
        c.invalidate(kind="key")
        assert c.sync_api_key("a") == ""
        assert c.sync_api_key("b") == ""

    def test_invalidate_unknown_kind_raises(self):
        sender = _FakeSender()
        c = IdentityCache(sender)
        with pytest.raises(ValueError, match="unknown kind"):
            c.invalidate(kind="bogus")


# ── codex token sharing ──────────────────────────────────────────


class TestCodexTokens:
    async def test_get_codex_token_caches_and_returns_dict(self):
        sender = _FakeSender(
            responses={
                "get_codex_token": {
                    "tokens": {
                        "access_token": "at-1",
                        "refresh_token": "rt-1",
                        "expires_at": 9999999999,
                        "id_token": "id-1",
                        "account_id": "acc-1",
                    }
                }
            }
        )
        c = IdentityCache(sender)
        out = await c.get_codex_token()
        assert out["access_token"] == "at-1"
        # Cached.
        await c.get_codex_token()
        assert len(sender.calls) == 1

    def test_sync_codex_tokens_misses_when_unwarmed(self):
        # Cold cache → None (the codex resolver registered in
        # ``llm.codex.auth`` then treats this as "no tokens locally"
        # and the load returns None — host-canonical-by-design).
        sender = _FakeSender()
        c = IdentityCache(sender)
        assert c.sync_codex_tokens() is None

    async def test_sync_codex_tokens_returns_CodexTokens_after_warm(self):
        from kohakuterrarium.llm.codex.auth import CodexTokens

        sender = _FakeSender(
            responses={
                "get_codex_token": {
                    "tokens": {
                        "access_token": "at-warm",
                        "refresh_token": "rt-warm",
                        "expires_at": 9999999999,
                        "id_token": "id-warm",
                        "account_id": "acc-warm",
                    }
                }
            }
        )
        c = IdentityCache(sender)
        await c.prefetch_for_codex_if_needed()
        tokens = c.sync_codex_tokens()
        assert isinstance(tokens, CodexTokens)
        assert tokens.access_token == "at-warm"
        assert tokens.account_id == "acc-warm"

    @pytest.mark.parametrize("ahead", [2 * 86400, -2 * 86400])
    @pytest.mark.parametrize(("left", "ended"), [(3600, False), (-3600, True)])
    async def test_a_login_ends_in_time_when_the_clocks_differ(
        self, ahead, left, ended
    ):
        on_the_host = time.time() - ahead
        sent = {
            "access_token": "at",
            "expires_at": on_the_host + left,
            "expires_in": left,
        }
        c = IdentityCache(_FakeSender(responses={"get_codex_token": {"tokens": sent}}))
        await c.get_codex_token()
        assert c.sync_codex_tokens().is_expired() is ended

    async def test_invalidate_codex_clears(self):
        sender = _FakeSender(
            responses={
                "get_codex_token": {
                    "tokens": {
                        "access_token": "at",
                        "refresh_token": "rt",
                        "expires_at": 9999999999,
                        "id_token": "",
                        "account_id": "",
                    }
                }
            }
        )
        c = IdentityCache(sender)
        await c.get_codex_token()
        assert c.sync_codex_tokens() is not None
        c.invalidate(kind="codex")
        assert c.sync_codex_tokens() is None

    async def test_invalidate_all_clears_codex_too(self):
        sender = _FakeSender(
            responses={
                "get_codex_token": {
                    "tokens": {
                        "access_token": "at",
                        "refresh_token": "rt",
                        "expires_at": 9999999999,
                        "id_token": "",
                        "account_id": "",
                    }
                }
            }
        )
        c = IdentityCache(sender)
        await c.get_codex_token()
        c.invalidate(kind="all")
        assert c.sync_codex_tokens() is None


# ── module constants ────────────────────────────────────────────


class TestConstants:
    def test_default_ttls_present(self):
        assert DEFAULT_KEY_TTL_SECONDS > 0


async def test_a_host_that_refuses_the_summary_settings_is_not_asked_every_turn():
    asked = []

    class OldHost:
        async def request(self, **message):
            asked.append(message["type"])
            raise RequestRefusedError("not for workers")

    cache = IdentityCache(OldHost())
    for _turn in range(3):
        with pytest.raises(RequestRefusedError):
            await cache.get_session_summary()
    assert asked == ["get_session_summary"]
