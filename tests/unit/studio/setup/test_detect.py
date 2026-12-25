"""Detection says what is there and opens nothing."""

import asyncio
import builtins
import io
import json
import os
import subprocess
from contextlib import suppress

import pytest

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup import detect, programs
from kohakuterrarium.studio.setup.detect import local_servers
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.texts import LANGUAGES
from tests.helpers.models.fake_model_server import fake_model_server

SECRET = "sk-proj-do-not-read-me"


@pytest.fixture(autouse=True)
def quiet_computer(monkeypatch, tmp_path):
    """No model server and no program on PATH unless a test adds one."""
    monkeypatch.setattr(local_servers, "_ADDRESSES", {})
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("GROK_HOME", str(tmp_path / "grok"))
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "none.json"))


class _WatchedEnvironment(dict):
    """Fails when the value of a key variable is read."""

    def __getitem__(self, name):
        assert "API_KEY" not in name, f"read {name}"
        return super().__getitem__(name)

    def get(self, name, default=None):
        assert "API_KEY" not in name, f"read {name}"
        return super().get(name, default)


async def test_logins_and_keys_are_found_without_being_read(monkeypatch):
    path = login_consent.login_path("codex-cli")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SECRET)
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    login_consent.ensure_recorded()
    opened = []
    for module in (builtins, io):
        real = module.open
        monkeypatch.setattr(
            module,
            "open",
            lambda file, *a, _real=real, **k: opened.append(str(file))
            or _real(file, *a, **k),
        )
    environment = _WatchedEnvironment(os.environ)
    with monkeypatch.context() as patched:
        patched.setattr(
            "kohakuterrarium.studio.setup.detect.environment.os.environ", environment
        )
        sources = await detect.find_sources()
    assert [(s.kind, s.provider) for s in sources.found] == [
        ("codex-cli", "codex"),
        ("env", "anthropic"),
    ]
    assert str(path) not in opened
    shown = json.dumps([source.view("en") for source in sources.found])
    assert SECRET not in shown and "ANTHROPIC_API_KEY" in shown
    assert "Login information found" in shown
    assert not login_consent.allowed("codex-cli")


async def test_a_server_is_listed_with_its_chat_models(monkeypatch):
    with fake_model_server() as server:
        server.models = ["qwen3:8b", "nomic-embed-text"]
        monkeypatch.setattr(local_servers, "_ADDRESSES", {server.base_url: "ollama"})
        (found,) = await local_servers.find_servers()
        assert found.models == ("qwen3:8b",)
        server.models = []
        (found,) = await local_servers.find_servers()
        assert "no model yet" in found.view("en")["detail"]["text"]
    assert await local_servers.find_servers() == []


@pytest.mark.parametrize(
    ("said", "provider", "title"),
    [
        ("rapid-mlx", "rapid-mlx", "Rapid-MLX :{port} on this computer"),
        ("vllm", "vllm", "vLLM :{port} on this computer"),
        ("llamacpp", "llamacpp", "llama.cpp :{port} on this computer"),
        ("tabbyAPI", "tabbyapi", "TabbyAPI :{port} on this computer"),
        ("me", "", "Local server on port {port}"),
        (None, "", "Local server on port {port}"),
    ],
)
async def test_a_shared_port_is_named_by_what_its_server_says(
    monkeypatch, said, provider, title
):
    with fake_model_server() as one, fake_model_server() as other:
        one.row = other.row = {"owned_by": said}
        addresses = {one.base_url: "", other.base_url: ""}
        monkeypatch.setattr(local_servers, "_ADDRESSES", addresses)
        found = await local_servers.find_servers()
        views = [source.view("en") for source in found]
        assert [view["base_url"] for view in views] == list(addresses)
        assert [view["provider"] for view in views] == [provider, provider]
        assert [view["title"]["text"] for view in views] == [
            title.format(port=one.port),
            title.format(port=other.port),
        ]
        assert "running, models: 1." in views[0]["detail"]["text"]
        assert views[0]["id"] != views[1]["id"]


async def test_what_a_server_says_counts_more_than_its_port(monkeypatch):
    with fake_model_server() as server:
        monkeypatch.setattr(local_servers, "_ADDRESSES", {server.base_url: "ollama"})
        titles = []
        for said in ("library", "rapid-mlx"):
            server.row = {"owned_by": said}
            [source] = await local_servers.find_servers()
            titles.append(source.view("en")["title"]["text"])
    assert titles == ["Ollama on this computer", "Rapid-MLX on this computer"]


@pytest.mark.parametrize(
    "page",
    [
        "<!doctype html><title>KohakuTerrarium</title>",
        {},
        [],
        {"detail": "Not Found"},
        {"data": [{"id": "golf", "name": "a car"}]},
        {"object": "list", "data": [{"id": "golf"}]},
        {"object": "list", "data": [{"id": 7, "object": "model"}]},
        {"object": "list", "data": ["golf"]},
        {"object": "list", "data": "golf"},
        {"object": "list", "data": []},
    ],
)
async def test_another_web_server_on_the_port_is_not_offered(monkeypatch, page):
    with fake_model_server() as server:
        server.page = page
        monkeypatch.setattr(local_servers, "_ADDRESSES", {server.base_url: ""})
        assert await local_servers.find_servers() == []


async def test_a_server_that_only_embeds_is_not_offered_on_a_shared_port(monkeypatch):
    with fake_model_server() as server:
        server.row = {"owned_by": "vllm", "capabilities": ["embedding"]}
        monkeypatch.setattr(local_servers, "_ADDRESSES", {server.base_url: ""})
        assert await local_servers.find_servers() == []


async def test_servers_that_never_finish_cost_the_time_of_one(monkeypatch):
    asked, all_asked = [], asyncio.Event()

    async def drip(_reader, writer):
        asked.append(writer)
        if len(asked) == 5:
            all_asked.set()
        with suppress(ConnectionError, asyncio.CancelledError):
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 9999\r\n\r\n")
            while True:
                writer.write(b" ")
                await writer.drain()
                await asyncio.sleep(0.05)

    slow = [await asyncio.start_server(drip, "127.0.0.1", 0) for _ in range(5)]
    ports = [server.sockets[0].getsockname()[1] for server in slow]
    addresses = {f"http://127.0.0.1:{port}/v1": "" for port in ports}
    monkeypatch.setattr(local_servers, "_ADDRESSES", addresses)
    # No answer is given up before each of them was asked.
    monkeypatch.setattr(local_servers, "_CONNECT_SECONDS", 30)
    monkeypatch.setattr(local_servers, "_ANSWER_SECONDS", 30)
    search = asyncio.create_task(local_servers.find_servers())
    await asyncio.wait_for(all_asked.wait(), 20)
    search.cancel()
    await asyncio.wait([search])
    monkeypatch.setattr(local_servers, "_ANSWER_SECONDS", 0.1)
    assert await asyncio.wait_for(local_servers.find_servers(), 20) == []
    for server in slow:
        server.close()


@pytest.mark.parametrize(
    ("printed", "group", "detail", "profile"),
    [
        ('{"loggedIn": true, "email": "me@example.com"}', "found", "detail", ""),
        ('{"loggedIn": true, "email": "me@example.com"}', "found", "detail", "mobile"),
        ('{"loggedIn": false}', "other", "signed_out", ""),
        ("not json", "found", "unknown", ""),
        (None, "other", "absent", ""),
    ],
)
async def test_claude_code_itself_says_whether_it_is_signed_in(
    monkeypatch, printed, group, detail, profile
):
    monkeypatch.setenv("KT_PROFILE", profile)

    def which(name):
        return "/bin/claude" if name == "claude" and printed else None

    asked = []

    def run(command, **_kwargs):
        asked.append(command)
        return subprocess.CompletedProcess(command, 0, printed, "")

    monkeypatch.setattr(programs.shutil, "which", which)
    monkeypatch.setattr(programs.subprocess, "run", run)
    sources = await detect.find_sources()
    (source,) = [s for s in getattr(sources, group) if s.provider == "claude-code"]
    assert source.detail == detail
    view = source.view("en")
    assert view["button"] == "Install kt-claude-code and use it"
    assert "terms of Claude Code" in view["terms"]
    assert "example.com" not in json.dumps(view)
    assert asked == ([["/bin/claude", "auth", "status", "--json"]] if printed else [])


@pytest.mark.parametrize("lang", LANGUAGES)
async def test_the_view_can_be_drawn_in_every_language(lang, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    view = await SetupFlow().view(lang, search=True)
    assert view["language"] == lang and view["needed"] and view["step"] == "model"
    ids = [source["id"] for source in (*view["found"], *view["other"])]
    assert ids[0] == "env:openai" and len(ids) == len(set(ids))
    assert {"codex", "openrouter", "key", "address"} <= set(ids)
    assert SECRET not in json.dumps(view)
    monkeypatch.delenv("OPENAI_API_KEY")
    alone = await SetupFlow().view(lang, search=True)
    assert not alone["found"]


async def test_the_subscriptions_stand_together_and_a_phone_leads_to_a_computer(
    monkeypatch,
):
    subscriptions = ["codex", "program:claude-code", "program:agy"]
    ways = [source.view("en") for source in (await detect.find_sources()).other]
    assert [way["id"] for way in ways[:3]] == subscriptions
    parts = [way["part"] for way in ways]
    assert parts == sorted(parts, reverse=True)
    assert {way["id"] for way in ways if way["part"] == "other"} == {
        "openrouter",
        "key",
        "address",
    }
    monkeypatch.setenv("KT_PROFILE", "mobile")
    there = [source.view("en") for source in (await detect.find_sources()).other]
    assert [way["id"] for way in there] == [way["id"] for way in ways]
    for way in there:
        assert way["elsewhere"] == (way["kind"] in ("program", "grok")), way["id"]
        assert not way["elsewhere"] or (way["how"] and way["button"])
