"""The settings of one person: a provider from its key to its end, and the ``kt config`` side.

Through the HTTP API and the ``kt`` command on one configuration folder.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.terminal.kt_here import editor_that_adds, kt_here

pytestmark = pytest.mark.timeout(60)

SETTINGS = "/api/settings"
CREATURE = """\
name: jewel
system_prompt: "You look after things."
input: {type: none}
output: {type: stdout}
"""


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "home" / "sessions"))
    set_service(None)
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


@pytest.fixture
def kt(monkeypatch, capsys) -> Callable[..., str]:
    return kt_here(monkeypatch, capsys)


def _done(answer) -> dict:
    assert answer.status_code == 200, answer.text
    return answer.json()


def _provider(client: TestClient) -> None:
    body = {"name": "acme", "base_url": "https://acme.example/v1"}
    _done(client.post(f"{SETTINGS}/backends", json=body))


def test_a_provider_from_its_key_to_every_setting_that_it_leaves_without_a_model(
    client, kt, tmp_path
):
    def presets() -> set[str]:
        return {
            f"{one['provider']}/{one['name']}"
            for one in _done(client.get(f"{SETTINGS}/profiles"))["profiles"]
        }

    def key_of(provider: str) -> bool:
        rows = _done(client.get(f"{SETTINGS}/keys"))["providers"]
        return any(row["provider"] == provider and row["has_key"] for row in rows)

    def choose_models() -> None:
        _done(client.post(f"{SETTINGS}/default-model", json={"name": "large"}))
        _done(client.post(f"{SETTINGS}/compact-model", json={"name": "acme/small"}))

    def saved() -> dict:
        rows = _done(client.get(f"{SETTINGS}/backends"))["backends"]
        return next(row for row in rows if row["name"] == "acme")

    kept = {"name": "acme", "api_key_env": "ACME_KEY"}
    _done(client.post(f"{SETTINGS}/backends", json=kept))
    # The page does not show the variable of the key, so an edit there keeps it.
    _provider(client)
    assert saved()["base_url"] == "https://acme.example/v1"
    assert saved()["api_key_env"] == "ACME_KEY"
    assert "reasoning_effort" not in saved()["model_fields"]
    _done(client.post(f"{SETTINGS}/backends", json=kept | {"api_key_env": ""}))
    _provider(client)
    assert saved()["api_key_env"] == ""

    _done(client.post(f"{SETTINGS}/keys", json={"provider": "acme", "key": "k-1234"}))
    for provider, name in [("acme", "small"), ("acme", "large"), ("openai", "mine")]:
        body = {"name": name, "provider": provider, "model": "gpt-4o-mini"}
        _done(client.post(f"{SETTINGS}/profiles", json=body))
    price = _done(client.get(f"{SETTINGS}/prices", params={"model": "acme/small"}))
    assert price["model"] == "gpt-4o-mini" and price["price"]["output"] > 0
    assert (price["provider"], price["subscription"]) == ("acme", False)

    # Every place that can name a model names one of this provider.
    choose_models()
    summary = f"{SETTINGS}/session-summary"
    _done(client.put(summary, json={"model": "acme/small", "every_n_turns": 3}))
    wrong = client.put(summary, json={"every_n_turns": 0})
    assert wrong.status_code == 400
    assert _done(client.get(summary))["every_n_turns"] == 3
    pictures = f"{SETTINGS}/pictures"
    _done(client.put(pictures, json={"model": "acme/painter"}))
    (tmp_path / "jewel").mkdir()
    (tmp_path / "jewel" / "config.yaml").write_text(CREATURE, encoding="utf-8")
    gem = {"name": "Ruby", "creature": str(tmp_path / "jewel"), "model": "acme/small"}
    _done(client.post("/api/gems", json=gem))

    # Deleted without its presets: they wait, and each setting is named.
    everywhere = {
        ("default", "", "acme/large"),
        ("compact", "", "acme/small"),
        ("summary", "", "acme/small"),
        ("pictures", "", "acme/painter"),
        ("gem", "Ruby", "acme/small"),
    }
    told = _done(client.delete(f"{SETTINGS}/backends/acme"))
    assert {
        (one["kind"], one["name"], one["model"]) for one in told["without_model"]
    } == everywhere
    assert set(told["kept_presets"]) == {"acme/large", "acme/small"}
    assert not key_of("acme")
    assert client.delete(f"{SETTINGS}/backends/acme").status_code == 404

    # Added again, everything works as before.
    _provider(client)
    default_model = _done(client.get(f"{SETTINGS}/default-model"))["default_model"]
    assert default_model == "acme/large"
    models = {
        f"{one['provider']}/{one['name']}"
        for one in _done(client.get(f"{SETTINGS}/models"))
        if one["available"]
    }
    assert "acme/small" not in models
    _done(client.post(f"{SETTINGS}/keys", json={"provider": "acme", "key": "k-1234"}))

    # Deleted with them, in the terminal: what is kept elsewhere is told too.
    assert _done(client.get(pictures))["model"] == ""
    _done(client.put(pictures, json={"model": "acme/painter"}))
    said = kt("config", "provider", "delete", "acme", "--presets")
    for name in ("acme/large", "acme/small", "acme/painter", "summaries"):
        assert name in said
    assert presets() == {"openai/mine"}
    assert _done(client.get(f"{SETTINGS}/compact-model"))["compact_model"] == ""
    left = _done(client.get(f"{SETTINGS}/default-model"))["default_model"]
    assert not left.startswith("acme/")
    kt("config", "provider", "delete", "acme", ends=1)
    kt("config", "provider", "delete", "openai", ends=1)


def test_the_settings_of_the_terminal_are_those_of_the_page(
    client, kt, tmp_path, monkeypatch
):
    home = config_dir()

    def servers() -> dict[str, dict]:
        rows = _done(client.get(f"{SETTINGS}/mcp"))["servers"]
        return {row["name"]: row for row in rows}

    # Each list says which file it read, and it is the one of this folder.
    for topic, name in [
        ("mcp", "mcp_servers"),
        ("key", "api_keys"),
        ("llm", "llm_profiles"),
    ]:
        file = kt("config", "path", name).strip()
        assert Path(file).parent == home
        assert file in kt("config", topic, "list")
    kt("config", "path", "nothing", ends=1)

    # An MCP server, with nothing pasted asked for line by line; a mistake saves nothing.
    typed = ("", "files", "stdio", "mcp-files", '["--root", "/data"]', '{"A": "1"}')
    kt("config", "mcp", "add", answers=(*typed, "", "", "4.5"))
    assert servers()["files"]["args"] == ["--root", "/data"]
    kt(
        "config",
        "mcp",
        "add",
        answers=("", "bad", "stdio", "x", "[1", "", "", "", ""),
        ends=1,
    )
    kt("config", "mcp", "add", answers=("", "bad", "carrier-pigeon"), ends=1)
    assert set(servers()) == {"files"}
    # Editing with empty answers keeps what was there.
    kt("config", "mcp", "edit", "files", answers=("", "", "mcp-files-2") + ("",) * 5)
    changed = servers()["files"]
    assert (changed["command"], changed["env"], changed["connect_timeout"]) == (
        "mcp-files-2",
        {"A": "1"},
        4.5,
    )

    # The same file in the user's own editor.
    more = "- {name: mail, transport: http, url: 'http://127.0.0.1:9/mcp'}\n"
    monkeypatch.setenv("EDITOR", editor_that_adds(tmp_path, more))
    kt("config", "edit", "mcp_servers")
    assert set(servers()) == {"files", "mail"} and "mail" in kt("config", "mcp", "list")
    kt("config", "mcp", "delete", "mail")
    kt("config", "mcp", "delete", "mail", ends=1)
    assert set(servers()) == {"files"}

    # The servers that one creature brings itself.
    creature = tmp_path / "jewel"
    creature.mkdir()
    own = {"mcp_servers": [{"name": "stones", "transport": "http", "url": "http://x/"}]}
    (creature / "config.yaml").write_text(
        CREATURE + yaml.safe_dump(own), encoding="utf-8"
    )
    # Those of a project are for whoever works in its folder.
    deep = tmp_path / "shop" / "deep"
    deep.mkdir(parents=True)
    path = {"path": str(deep.parent)}
    at = f"/api/projects/{_done(client.post('/api/projects', json=path))['id']}"
    given = {"servers": [{"name": "till", "command": "x", "env": {"A": "s3cret"}}]}
    _done(client.post(f"{at}/mcp", json=given))
    listed = _done(client.get(f"{at}/mcp"))["servers"]
    [shown] = [one for one in listed if one["source"] == "project"]
    assert shown == {"name": "till", "about": "x", "source": "project", "enabled": True}
    rows = _done(client.get("/api/projects"))["projects"]
    assert [one["mcp_servers"] for one in rows if one["name"] == "shop"] == [1]
    said = kt("mcp", "list", "--agent", str(creature))
    assert "stones" in said and "till" not in said
    monkeypatch.chdir(deep)
    assert "till" in kt("mcp", "list", "--agent", str(creature))
    # One of everybody's can be off for the project; what lists projects says no key.
    _done(client.put(f"{at}/mcp/files", json={"enabled": False}))
    said = kt("mcp", "list", "--agent", str(creature))
    assert "off for this creature" in said and "s3cret" not in said
    assert "s3cret" not in client.get("/api/projects").text
    _done(client.put(f"{at}/mcp/files", json={"enabled": True}))
    _done(client.delete(f"{at}/mcp/till"))
    assert "till" not in kt("mcp", "list", "--agent", str(creature))
    kt("mcp", "list", "--agent", str(tmp_path / "nobody"), ends=1)

    # A preset changed on the page or in the terminal keeps what neither asks for.
    _provider(client)
    tuned = {
        "name": "tuned",
        "provider": "acme",
        "model": "m-1",
        "max_context": 64000,
        "provider_native_tools": ["image_gen"],
        "context_aliases": {"half": 32000},
        "background": True,
    }
    _done(client.post(f"{SETTINGS}/profiles", json=tuned))
    asked = ("name", "provider", "model", "max_context")
    _done(
        client.post(f"{SETTINGS}/profiles", json={name: tuned[name] for name in asked})
    )
    kt("config", "llm", "edit", "acme/tuned", answers=("", "m-2") + ("",) * 8)
    kept = yaml.safe_load((home / "llm_profiles.yaml").read_text("utf-8"))
    [preset] = [one for one in _presets(kept) if one["model"] == "m-2"]
    for field in (
        "max_context",
        "provider_native_tools",
        "context_aliases",
        "background",
    ):
        assert preset[field] == tuned[field], field
    kt("config", "llm", "default", "acme/tuned")
    default = _done(client.get(f"{SETTINGS}/default-model"))["default_model"]
    assert default == "acme/tuned"

    # A model may have a slash in its name, as those of OpenRouter have.
    for name in ("org/wide", "openai/wide"):
        body = {"name": name, "model": name, "provider": "acme"}
        _done(client.post(f"{SETTINGS}/profiles", json={**body, "background": True}))
        _done(client.post(f"{SETTINGS}/profiles", json=body))
    kept = yaml.safe_load((home / "llm_profiles.yaml").read_text("utf-8"))
    wide = [one for one in _presets(kept) if one["model"].endswith("/wide")]
    assert [one["background"] for one in wide] == [True, True]
    chosen = _done(client.post(f"{SETTINGS}/default-model", json={"name": "org/wide"}))
    assert chosen["default_model"] == "acme/org/wide"
    # Where another provider is meant, the page says the whole name.
    other = client.post(f"{SETTINGS}/default-model", json={"name": "openai/wide"})
    assert other.status_code == 404 and "acme/openai/wide" in other.json()["detail"]
    # Taken back, no model that was chosen before stays the default.
    _done(client.post(f"{SETTINGS}/default-model", json={"name": ""}))
    default = _done(client.get(f"{SETTINGS}/default-model"))["default_model"]
    assert not default.startswith("acme/")

    # Every kind of provider that the page offers can be chosen in the terminal.
    types = _done(client.get(f"{SETTINGS}/backend-types"))["backend_types"]
    kinds = [one["name"] for one in types]
    assert "grok-subscription" in kinds
    for kind in kinds:
        kt("config", "provider", "edit", "any", answers=(kind,) + ("",) * 4)
        rows = _done(client.get(f"{SETTINGS}/backends"))["backends"]
        assert {one["name"]: one["backend_type"] for one in rows}["any"] == kind

    # A key typed here is the one that the page has.
    kt("config", "key", "set", "acme", "k-9876")
    rows = _done(client.get(f"{SETTINGS}/keys"))["providers"]
    assert [row["has_key"] for row in rows if row["provider"] == "acme"] == [True]

    # Defaults of the sandbox saved by another version: they stay editable.
    old = {"env": "filtered", "tmp": "private", "syscall": "any", "network": "deny"}
    saved = {"plugin": {"sandbox": {"options": old}}}
    (home / "module-defaults.json").write_text(json.dumps(saved), encoding="utf-8")
    default = f"{SETTINGS}/module-defaults/plugin/sandbox"
    _done(client.put(default, json={"values": {"fs_read": "workspace"}}))
    rows = _done(client.get(f"{SETTINGS}/module-defaults"))["modules"]
    [sandbox] = [row for row in rows if row["name"] == "sandbox"]
    own = sandbox["options"]
    assert (own["network"], own["fs_read"]) == ("deny", "workspace")
    assert own["syscall"] == "shell" and not {"env", "tmp"} & set(own)
    assert "any" not in sandbox["schema"]["syscall"]["values"]

    # Drives: one field, and one that is wrong.
    kt("config", "drive", "set", "max_active_per_creature", "8")
    kt("config", "drive", "set", "registration:goal", "off")
    kt("config", "drive", "set", "enabled", "perhaps", ends=1)
    now = _done(client.get(f"{SETTINGS}/drives"))
    assert now["runtime"]["max_active_per_creature"] == 8
    assert {one["name"]: one["enabled"] for one in now["registrations"]} == {
        "generic": True,
        "goal": False,
    }
    kt("config", "drive", "set", "retry.max_attempts", "3")
    kt("config", "drive", "set", "retry.jitter", "0.5")
    for name in ("retention.max_events", "retry.often", "max_activ"):
        kt("config", "drive", "set", name, "3", ends=1)
    # A value that KT does not have, in the file of another version, does no harm.
    file = home / "drive-settings.yaml"
    written = yaml.safe_load(file.read_text("utf-8"))
    written["runtime"]["retention"] = "soon"
    file.write_text(yaml.safe_dump(written), encoding="utf-8")
    now = _done(client.get(f"{SETTINGS}/drives"))
    assert not now["parse_error"]
    assert now["runtime"]["retry"] | {"max_attempts": 3, "jitter": 0.5} == (
        now["runtime"]["retry"]
    )
    assert "generic" in kt("config", "drive", "apply")
    # Whether idle conversations are compacted: off, by the switch, by a number, and
    # it stays when the model for compactions changes.
    idle = f"{SETTINGS}/compact-idle"
    assert _done(client.get(idle)) == {"tokens": 0, "default": 100_000}
    assert "when_idle: off" in kt("config", "compaction", "show")
    kt("config", "compaction", "set", "when_idle", "on")
    assert _done(client.get(idle))["tokens"] == 100_000
    assert _done(client.put(idle, json={"tokens": 150_000}))["tokens"] == 150_000
    for wrong in ({"tokens": -1}, {"tokens": "many"}, {"tokens": True}, {}):
        assert client.put(idle, json=wrong).status_code == 400
    kt("config", "compaction", "set", "when_idle", "soon", ends=1)
    kt("config", "compaction", "set", "model", "no/such", ends=1)
    kt("config", "compaction", "set", "model", "default")
    assert "150000" in kt("config", "compaction", "show")
    kt("config", "compaction", "set", "when_idle", "off")
    assert _done(client.get(idle))["tokens"] == 0
    # The model that draws, chosen in the terminal as on the page.
    drawing = f"{SETTINGS}/pictures"
    _provider(client)
    kt("config", "pictures", "add", "acme", "painter-x", "--format", "gemini")
    assert "acme/painter-x" in kt("config", "pictures", "list")
    kt("config", "pictures", "set", "model", "acme/painter-x")
    kt("config", "pictures", "set", "last_pictures", "3")
    now = _done(client.get(drawing))
    assert (now["model"], now["last_pictures"]) == ("acme/painter-x", 3)
    [own] = [one for one in now["models"] if one["own"]]
    assert own["format"] == "gemini"
    for field, wrong in (("model", "no/such"), ("last_pictures", "17")):
        kt("config", "pictures", "set", field, wrong, ends=1)
    assert "acme/painter-x" in kt("config", "pictures")
    kt("config", "pictures", "delete", "acme", "painter-x")
    kt("config", "pictures", "delete", "acme", "painter-x", ends=1)
    kt("config", "pictures", "set", "last_pictures", "default")
    now = _done(client.get(drawing))
    assert (now["model"], now["last_pictures"]) == ("", -1)
    # A file that somebody broke by hand is said, and is not written over.
    broken = home / "drive-settings.yaml"
    broken.write_text("runtime: [", encoding="utf-8")
    assert _done(client.get(f"{SETTINGS}/drives"))["parse_error"]
    kt("config", "drive", "show", ends=1)
    kt("config", "drive", "set", "max_active_per_creature", "9", ends=1)
    assert broken.read_text("utf-8") == "runtime: ["


def _presets(data: object) -> Iterator[dict]:
    """Every mapping in ``data`` that has a model."""
    if isinstance(data, dict):
        if "model" in data:
            yield data
        for value in data.values():
            yield from _presets(value)
