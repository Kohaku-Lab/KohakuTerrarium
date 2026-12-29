"""Unit tests for :mod:`kohakuterrarium.machines.answers.studio.identity`."""

import asyncio

import pytest

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles.resolve import LLMPreset, save_profile
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.machines.answers.studio import identity as mod
from kohakuterrarium.machines.answers.studio.identity import StudioIdentityAdapter
from tests.helpers.waiting import wait_until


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


# ── get_api_key ─────────────────────────────────────────────────


class TestGetApiKey:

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

    async def test_builtin_profile_can_prewarm_worker_credentials(self):
        adapter = StudioIdentityAdapter(_FakeNode())
        out = await adapter._dispatch(
            _msg("get_profile", {"provider": "codex", "name": "gpt-6-sol"})
        )
        assert out["profile"]["backend_type"] == "codex"
        assert out["profile"]["provider"] == "codex"
        assert out["profile"]["variation_groups"]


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
        await wait_until(lambda: ended == ["code"] * 2)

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


# ── get_codex_token ─────────────────────────────────────────────


class TestGetCodexToken:
    async def test_known(self, monkeypatch):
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


# ── codex_usage / codex_reset_consume ───────────────────────────


class TestCodexAccount:

    @pytest.mark.parametrize("key, credit", [("k1", "c1"), ("", "")])
    async def test_an_empty_choice_of_a_reset_is_none(self, monkeypatch, key, credit):
        """The service would look for a credit with an empty name."""

        async def consume(*, idempotency_key=None, credit_id=None):
            return {"used": [idempotency_key, credit_id]}

        monkeypatch.setattr(mod, "codex_consume_reset_credit", consume)
        adapter = StudioIdentityAdapter(_FakeNode())
        body = {"idempotency_key": key, "credit_id": credit}
        out = await adapter._dispatch(_msg("codex_reset_consume", body))
        assert out == {"used": [key or None, credit or None]}
