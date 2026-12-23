"""Detection says what is there and opens nothing."""

import builtins
import io
import json
import os
import subprocess

import pytest

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.setup import detect, programs
from kohakuterrarium.studio.setup.detect import local_servers, logins
from kohakuterrarium.studio.setup.flow import SetupFlow
from tests.helpers.fake_model_server import fake_model_server

SECRET = "sk-proj-do-not-read-me"


@pytest.fixture(autouse=True)
def quiet_computer(monkeypatch, tmp_path):
    """No model server and no program on PATH unless a test adds one."""
    monkeypatch.setattr(local_servers, "_SERVERS", {})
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
    assert sources.found[0].needs_consent
    login_consent.allow("codex-cli")
    assert not logins.find_logins()[0].needs_consent


async def test_a_server_is_listed_with_its_chat_models(monkeypatch):
    with fake_model_server() as server:
        server.models = ["qwen3:8b", "nomic-embed-text"]
        monkeypatch.setattr(local_servers, "_SERVERS", {"ollama": server.base_url})
        (found,) = await local_servers.find_servers()
        assert found.models == ("qwen3:8b",)
        server.models = []
        (found,) = await local_servers.find_servers()
        assert "no model yet" in found.view("en")["detail"]["text"]
    assert await local_servers.find_servers() == []


@pytest.mark.parametrize(
    ("printed", "group", "detail"),
    [
        ('{"loggedIn": true, "email": "me@example.com"}', "found", "detail"),
        ('{"loggedIn": false}', "other", "signed_out"),
        ("not json", "found", "unknown"),
        (None, "other", "absent"),
    ],
)
async def test_claude_code_itself_says_whether_it_is_signed_in(
    monkeypatch, printed, group, detail
):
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


@pytest.mark.parametrize("lang", ["en", "zh-CN", "zh-TW"])
async def test_the_view_can_be_drawn_in_every_language(lang, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    view = await SetupFlow().view(lang, search=True)
    assert view["language"] == lang and view["needed"] and view["step"] == "model"
    ids = [source["id"] for source in (*view["found"], *view["other"])]
    assert ids[0] == "env:openai" and len(ids) == len(set(ids))
    assert {"codex:codex", "openrouter:openrouter", "key", "address"} <= set(ids)
    assert SECRET not in json.dumps(view)
