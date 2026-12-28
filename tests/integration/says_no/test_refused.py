"""Integration test for a model service that says no for good.

Creatures with a real provider ask a stand-in service on this computer that answers
with the error bodies the providers document, or is no model service at all.
"""

import asyncio
import json
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.recovery.outage import GO_ON_TEXT
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.modules.output.questions.deeds import approval_question
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_run_classes,
)
from kohakuterrarium.utils.refusal import TITLES, Refusal, told_apart
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

RETURNS = (datetime.now(timezone.utc) + timedelta(days=10)).replace(
    hour=0, minute=0, second=0, microsecond=0
)
DAY = RETURNS.date().isoformat()
PAGE = "<html><head><title>404 Not Found</title></head><body>nginx</body></html>"


def _said(status: int, message: str, **more) -> Answer:
    return Answer(status=status, error={"message": message, **more})


def _anthropic(status: int, kind: str, message: str) -> Answer:
    error = {"type": kind, "message": message}
    return Answer(status=status, body={"type": "error", "error": error})


# provider, what it answers, the kind it is told as, and when it answers again
CASES = {
    "openai key": (
        "relay",
        _said(401, "Incorrect API key provided: sk-a.", code="invalid_api_key"),
        "key",
    ),
    "gemini key": (
        "relay",
        Answer(
            status=400, body=[{"error": {"code": 400, "message": "API key not valid."}}]
        ),
        "key",
    ),
    "anthropic key": (
        "claude",
        _anthropic(401, "authentication_error", "invalid x-api-key"),
        "key",
    ),
    "openai credit": (
        "relay",
        _said(
            429,
            "You exceeded your current quota.",
            type="insufficient_quota",
            code="insufficient_quota",
        ),
        "credit",
    ),
    "openrouter credit": ("relay", _said(402, "Insufficient credits."), "credit"),
    "anthropic credit": (
        "claude",
        _anthropic(400, "invalid_request_error", "Your credit balance is too low."),
        "credit",
    ),
    "anthropic limit": (
        "claude",
        _anthropic(
            400,
            "invalid_request_error",
            "You have reached your specified API usage limits. You will regain "
            f"access on {DAY} at 00:00 UTC.",
        ),
        "limit",
        RETURNS,
    ),
    "openrouter limit": (
        "relay",
        _said(
            403,
            "Key limit exceeded (daily limit).",
            metadata={"scope": "daily", "resets_at": f"{DAY}T00:00:00Z"},
        ),
        "limit",
        RETURNS,
    ),
    "openai model": (
        "relay",
        _said(404, "The model `m` does not exist.", code="model_not_found"),
        "model",
    ),
    "codex plan": (
        "relay",
        Answer(
            status=400,
            body={"detail": "The 'm' model is not supported when using Codex."},
        ),
        "model",
    ),
    "deepseek credit": ("relay", _said(402, "Insufficient Balance"), "credit"),
    "kimi credit": (
        "relay",
        _said(
            429,
            "Account balance is insufficient",
            type="exceeded_current_quota_error",
        ),
        "credit",
    ),
    "glm credit": (
        "relay",
        _said(
            429,
            "Insufficient balance or no resource package. Please recharge.",
            code="1113",
        ),
        "credit",
    ),
    "kimi key": (
        "relay",
        _said(401, "Invalid Authentication", type="invalid_authentication_error"),
        "key",
    ),
    "glm model": (
        "relay",
        _said(400, "Unknown Model, please check the model code.", code="1211"),
        "model",
    ),
    "ollama model": (
        "relay",
        _said(404, 'model "m" not found, try pulling it first', type="api_error"),
        "model",
    ),
    "lm studio context": (
        "relay",
        Answer(
            status=400,
            body={
                "error": "The number of tokens to keep from the initial prompt is "
                "greater than the context length."
            },
        ),
        "context",
    ),
    "country": (
        "relay",
        _said(403, "Not supported", code="unsupported_country_region_territory"),
        "region",
    ),
    "no right": (
        "relay",
        _said(401, "Missing scopes: model.request"),
        "model",
    ),
    "web page": (
        "relay",
        Answer(status=403, body="<html><title>Just a moment...</title></html>"),
        "not_allowed",
    ),
    "openai context": (
        "relay",
        _said(400, "Too many tokens.", code="context_length_exceeded"),
        "context",
    ),
    "anthropic context": (
        "claude",
        _anthropic(400, "invalid_request_error", "prompt is too long: 9 tokens > 8"),
        "context",
    ),
    "openai content": (
        "relay",
        _said(400, "Your prompt was flagged.", code="invalid_prompt"),
        "content",
    ),
    "openrouter content": (
        "relay",
        _said(403, 'It was flagged for "violence".', metadata={"reasons": ["v"]}),
        "content",
    ),
    "a page instead of a stream": ("relay", Answer(status=200, body=PAGE), "address"),
    "a page for anthropic": ("claude", Answer(status=200, body=PAGE), "address"),
    "a page that is missing": ("relay", Answer(status=404, body=PAGE), "address"),
    "nothing": ("relay", Answer(status=200, body=""), "address"),
    # Events that are no JSON, one of them with the key that was sent.
    "an empty event": ("relay", Answer(status=200, body="data: \n\n"), "unreadable"),
    "words": (
        "relay",
        Answer(status=200, body="data: upstream broke, key wrong-key-1\n\n"),
        "unreadable",
    ),
    "words for anthropic": (
        "claude",
        Answer(status=200, body="event: message_start\ndata: upstream broke\n\n"),
        "unreadable",
    ),
}


def _write_configs(server, root: Path) -> None:
    """Two providers on ``server`` and the creatures alice, bob and clara."""
    root_url = server.base_url.removesuffix("/v1")
    for name, kind, url in (
        ("relay", "openai", server.base_url),
        ("claude", "anthropic", root_url),
    ):
        save_backend(LLMBackend(name=name, backend_type=kind, base_url=url))
        save_api_key(name, "wrong-key-1")
        preset = LLMPreset(name="m", provider=name, model="m", max_context=100_000)
        save_profile(replace(preset, retry_policy={"base_delay": 0.01}))
    for creature, model in (("alice", "relay"), ("bob", "relay"), ("clara", "claude")):
        config = {
            "name": creature,
            "system_prompt": f"You are {creature}.",
            "controller": {
                "llm": f"{model}/m",
                "tool_format": "native",
                "temperature": 0.3,
            },
            "subagents": [{"name": "explore", "type": "builtin"}],
            "input": {"type": "none"},
            "output": {"type": "none"},
        }
        (root / creature).mkdir()
        (root / creature / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")


def _texts(chat: dict) -> str:
    return json.dumps(chat["messages"], ensure_ascii=False)


async def test_every_refusal_is_told_by_what_it_means(tmp_path):
    with real_llm_providers(), fake_model_server() as server:
        _write_configs(server, tmp_path)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            by_provider = {
                "relay": await engine.add_creature(str(tmp_path / "alice")),
                "claude": await engine.add_creature(str(tmp_path / "clara")),
            }
            for name, (provider, answer, kind, *until) in CASES.items():
                creature = by_provider[provider]
                asked = len(server.chats)
                # A summary that would make room is refused in the same way.
                asks_again = kind in ("context", "unreadable")
                server.script += [answer] * (9 if asks_again else 1)
                result = await creature.agent.run(name, raise_on_error=False)
                server.script.clear()
                told = result.error_details.get("refusal") or {}
                assert (result.status, told.get("kind")) == ("error", kind), name
                assert (told["provider"], told["own"]) == (provider, True), name
                assert "<" not in told["said"] and "{" not in told["said"], name
                # Asking again would only be refused again, but for a shorter one.
                if not asks_again:
                    assert len(server.chats) == asked + 1, name
                if kind == "unreadable":
                    assert told["said"] and "wrong-key-1" not in told["said"], name
                for moment in until:
                    returns_at = result.error_details["returns_at"]
                    assert datetime.fromisoformat(returns_at) == moment, name
                # The message stays, and the turn can go on.
                assert creature.agent.conversation_history[-1]["content"] == name
                status = creature.turn_status()
                assert status["state"] == "failed" and status["cut_off"], name
                rows = creature.agent.session_store.get_events(creature.name)
                saved = [r for r in rows if r["type"] == "processing_error"][-1]
                assert saved["refusal"] == told, name


async def test_a_team_hears_of_a_refusal_and_goes_on_after_the_repair(tmp_path):
    with real_llm_providers(), fake_model_server() as server:
        server.key = "right"
        _write_configs(server, tmp_path)
        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            alice = await engine.add_creature(str(tmp_path / "alice"))
            bob = await engine.add_creature(str(tmp_path / "bob"), graph=alice.graph_id)
            await engine.wire_output(alice, OutputWiringEntry(to=bob.creature_id))
            await engine.wire_output(bob, OutputWiringEntry(to=alice.creature_id))

            def state(creature) -> str:
                return (creature.turn_status() or {}).get("state", "")

            async def rests(creature, wanted: str) -> None:
                await wait_until(lambda: state(creature) == wanted, timeout=20)

            # Both use the key that is refused: each is told once of the other, and
            # they do not go on waking each other.
            await alice.agent.run("write the plan", raise_on_error=False)
            await rests(bob, "failed")
            await wait_until(lambda: len(server.chats) == 3, timeout=20)
            await rests(alice, "failed")
            await asyncio.sleep(0.2)
            assert len(server.chats) == 3
            assert "relay does not accept the key" in _texts(server.chats[1])

            # The right key is entered while they run; nobody types the message again.
            save_api_key("relay", "right")
            server.script += [Answer("The plan."), Answer("Read."), Answer("Good.")]
            await engine.unwire_output(bob, engine.list_output_wiring(bob)[0]["id"])
            assert alice.go_on()
            await rests(alice, "completed")
            await rests(bob, "completed")
            went_on = server.chats[3]["messages"]
            assert "write the plan" in _texts(server.chats[3])
            assert went_on[-1]["content"].endswith(GO_ON_TEXT)
            assert "The plan." in _texts(server.chats[4])

            # Another key is saved between two turns: the next one uses it at once.
            server.key = "newer"
            save_api_key("relay", "newer")
            before = len(server.chats)
            assert (await bob.agent.run("read it again")).ok
            assert len(server.chats) == before + 1

            # A wrong address is corrected while they run.
            server.script.clear()
            before = len(server.chats)
            backend = {"name": "relay", "backend_type": "openai"}
            wrong = server.base_url.removesuffix("/v1") + "/shop"
            save_backend(LLMBackend(**backend, base_url=wrong))
            alice.agent.switch_model("relay/m")
            result = await alice.agent.run("next", raise_on_error=False)
            assert result.error_details["refusal"]["kind"] == "address"
            # Hers and the one of bob, who is told of it.
            await wait_until(lambda: len(server.chats) == before + 2, timeout=20)
            await rests(bob, "completed")
            save_backend(LLMBackend(**backend, base_url=server.base_url))
            asked = len(server.chats)
            assert alice.go_on()
            await rests(alice, "completed")
            # What her config writes about the model goes along to the right address.
            assert server.chats[asked]["temperature"] == 0.3

            # A sub-agent that is refused gives its parent the reason to work with.
            await wait_until(lambda: len(server.chats) == asked + 2, timeout=20)
            await rests(bob, "completed")
            for edge in engine.list_output_wiring(alice):
                await engine.unwire_output(alice, edge["id"])
            task = {"task": "look around", "run_in_background": False}
            server.script += [Answer(call=("explore", task))]
            server.script += [_said(402, "Insufficient credits."), Answer("I see.")]
            assert (await alice.agent.run("look")).text == "I see."
            assert "The account at relay has no credit left" in _texts(server.chats[-1])


async def test_a_refused_turn_is_still_known_after_a_restart_and_goes_on(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_state, "BOOT_ID", run_state.BOOT_ID)
    with real_llm_providers(), fake_model_server() as server:
        save_backend(
            LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
        )
        save_profile(LLMPreset(name="m", provider="relay", model="m"))
        save_api_key("relay", "right")
        config = tmp_path / "alice"
        config.mkdir()
        (config / "config.yaml").write_text(
            yaml.safe_dump({"name": "alice", "controller": {"llm": "relay/m"}}), "utf-8"
        )
        engine = Terrarium(session_dir=tmp_path / "sessions")
        alice = await engine.add_creature(str(config), pwd=str(tmp_path))
        path = engine._session_stores[alice.graph_id].path
        server.script += [_said(402, "Insufficient credits.")]
        await alice.agent.run("write the plan", raise_on_error=False)
        failed = alice.turn_status()
        assert (failed["state"], failed["cut_off"]) == ("failed", True)

        for boot in ("second", "third"):
            await engine.shutdown()
            monkeypatch.setattr(run_state, "BOOT_ID", boot)
            engine = Terrarium(session_dir=tmp_path / "sessions")
            await engine.adopt_session(path)
            (alice,) = engine.list_creatures()
            classes = read_run_classes(path)
            assert classes == {"alice": "idle"}
            await apply_run_classes(engine, alice.graph_id, classes, nudge=True)
            back = alice.turn_status()
            assert (back["state"], back["cut_off"]) == ("failed", True)
            for at in ("started_at", "ended_at"):
                moved = datetime.fromisoformat(back[at]) - datetime.fromisoformat(
                    failed[at]
                )
                assert abs(moved) < timedelta(seconds=5)

        server.script += [Answer("The plan.")]
        assert alice.go_on()
        await wait_until(
            lambda: alice.turn_status()["state"] == "completed", timeout=20
        )
        assert "write the plan" in _texts(server.chats[-1])
        await engine.shutdown()


def _locale(name: str, language: str) -> dict[str, str]:
    """The texts of one file of the page's locales in one language."""
    page = Path(__file__).parents[3] / (
        f"src/kohakuterrarium-frontend/src/platform/i18n/locales/{name}.js"
    )
    after = re.split(rf'\n  "?{language}"?: \{{\n', page.read_text("utf-8"))[1]
    return dict(re.findall(r'"([\w.-]+)":\s+"(.+?)",\n', after.split("\n  }")[0]))


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN", "ja", "ko", "de"])
@pytest.mark.parametrize(
    ("tool", "args", "deed", "what"),
    [
        ("write", {"path": "a/list.md"}, "write", "list.md"),
        ("multi_edit", {"path": "C:\\b\\list.md"}, "change", "list.md"),
        ("bash", {"command": "ls"}, "command", ""),
        ("group_add_node", {"name": "scout"}, "addCreature", "scout"),
        (
            "group_channel",
            {"action": "create", "channel": "tips"},
            "addChannel",
            "tips",
        ),
        ("group_channel", {"action": "close", "channel": "tips"}, "", ""),
        ("glob", {"pattern": "*"}, "", ""),
    ],
)
def test_the_terminal_asks_in_the_words_of_the_page(
    monkeypatch, language, tool, args, deed, what
):
    monkeypatch.setenv("LC_ALL", language.replace("-", "_"))
    sentences, deeds = _locale("chat/widgets", language), _locale(
        "shell/touch/touch", language
    )
    done = deeds[f"touch.ask.do.{deed}"].replace("{what}", what) if deed else ""
    shown = [{"name": name, "value": value} for name, value in args.items()]
    for who in ("", "helper"):
        key = f"chat.widget.allow{'That' if deed else 'Tool'}{'Sub' if who else ''}"
        expected = sentences[key].replace("{what}", done)
        expected = expected.replace("{tool}", tool).replace("{name}", who)
        payload = {"tool": tool, "subagent": who, "args": shown}
        assert approval_question(payload, say) == expected


def test_what_a_model_reads_is_found_again_by_the_page_and_the_terminals():
    """The page translates a sub-agent's error by the English titles, which it repeats."""
    page = Path(__file__).parents[3] / (
        "src/kohakuterrarium-frontend/src/platform/i18n/locales/failures/refused.js"
    )
    english = page.read_text("utf-8").split('"zh-TW": {')[0]
    assert (
        dict(re.findall(r'"chat\.refused\.title\.(\w+)": "(.+?)",', english)) == TITLES
    )
    for kind in TITLES:
        refusal = Refusal(kind, "My relay", model="big.model", said="No: it is not.")
        found, rest = told_apart(f"{refusal.plain()}\nIt answers again later.")
        assert (found.kind, found.said) == (kind, refusal.said)
        assert rest == "It answers again later."
