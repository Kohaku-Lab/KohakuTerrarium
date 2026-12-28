"""Integration test for a provider with several keys, some of which its service refuses.

A person keeps three keys for one provider and works with a creature over HTTP while one
is spent, one is limited and one is wrong. The service is a server of the test that knows
each key.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils.config_dir import config_path
from tests.helpers.models.fake_model_server import Answer, fake_model_server

pytestmark = pytest.mark.timeout(120)

WORK, PRIVATE, TEAM = KEYS = (
    "sk-work-000000000001",
    "sk-private-0000000002",
    "sk-team-000000000003",
)
SPENT = Answer(
    status=429,
    error={"message": "You exceeded your quota.", "code": "insufficient_quota"},
)
LIMITED = Answer(
    status=429, error={"message": "Slow down."}, headers={"Retry-After": "900"}
)


def _wrong(key: str) -> Answer:
    # As careless services do, it repeats the key.
    said = {"message": f"Incorrect API key provided: {key}", "code": "invalid_api_key"}
    return Answer(status=401, error=said)


@pytest.fixture
def client(monkeypatch, tmp_path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_SESSION_SUMMARY_SOURCE", "off")
    monkeypatch.chdir(tmp_path)
    set_service(None)
    with real_llm_providers(), TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


def _creature(root: Path, name: str = "clerk", **controller: str) -> str:
    config = {
        "name": name,
        "system_prompt": "You help.",
        "controller": {"llm": "acme/think", "tool_format": "native", **controller},
        "subagents": [{"name": "explore", "type": "builtin"}],
    }
    folder = root / name
    folder.mkdir()
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return str(folder)


def test_the_work_goes_on_with_the_next_key(client, tmp_path, caplog):
    said: list[str] = []

    def ask(method: str, path: str, **body) -> dict:
        answer = client.request(method, f"/api/{path}", json=body or None)
        assert answer.status_code == 200, answer.text
        said.append(answer.text)
        return answer.json()

    def keys() -> dict:
        (row,) = [
            one
            for one in ask("GET", "settings/keys")["providers"]
            if one["provider"] == "acme"
        ]
        return row

    def states() -> dict[str, str | None]:
        return {
            one["name"]: one["state"] and one["state"]["kind"] for one in keys()["keys"]
        }

    with fake_model_server() as service:
        address = {"name": "acme", "backend_type": "openai"}
        ask("POST", "settings/backends", **address, base_url=service.base_url)
        profile = {"name": "think", "model": "m", "provider": "acme"}
        ask("POST", "settings/profiles", **profile, max_context=128000)

        # The key from before is the first one; others stand behind it.
        ask("POST", "settings/keys", provider="acme", key=WORK)
        ids = {"": keys()["keys"][0]["id"]}
        for name, key in (("Private", PRIVATE), ("Team", TEAM)):
            added = ask("POST", "settings/keys", provider="acme", key=key, name=name)
            ids[name] = added["id"]
        there = keys()
        assert [one["name"] for one in there["keys"]] == ["", "Private", "Team"]
        assert [one["used"] for one in there["keys"]] == [True, False, False]
        assert there["keys"][1]["masked"].endswith(PRIVATE[-4:])
        assert there["rotate"] is True

        made = ask(
            "POST",
            "sessions/active/agents",
            config_path=_creature(tmp_path),
            name="clerk",
        )
        clerk = f"sessions/{made['session_id']}/creatures/{made['agent_id']}"

        def chat(message: str) -> str:
            return ask("POST", f"{clerk}/chat", message=message)["response"]

        def events(kind: str) -> list[dict]:
            history = ask("GET", f"{clerk}/history")
            return [event for event in history["events"] if event["type"] == kind]

        def changes() -> list[tuple[str, list[tuple[str, str]]]]:
            return [
                (note["key"], [(one["name"], one["why"]) for one in note["passed"]])
                for note in events("file_note")
                if note["kind"] == "key_changed"
            ]

        def asked_with(act) -> list[str]:
            before = len(service.keys_asked)
            act()
            return service.keys_asked[before:]

        # A spent key: the same turn goes on at once with the next one, and says so once.
        assert asked_with(lambda: chat("Hello")) == [WORK]
        service.refuses[WORK] = SPENT
        assert asked_with(lambda: chat("And now?")) == [WORK, PRIVATE]
        assert asked_with(lambda: chat("Again?")) == [PRIVATE]
        assert changes() == [("Private", [("", "spent")])]

        # A limited key rests for the time that its service told.
        service.refuses[PRIVATE] = LIMITED
        assert asked_with(lambda: chat("More")) == [PRIVATE, TEAM]
        resting = keys()["keys"][1]["state"]
        assert resting["told"] and 800 < resting["left_s"] <= 900
        assert changes()[1:] == [("Team", [("Private", "limited")])]

        # A sub-agent, which asks for the first time, takes the key that works.
        task = {"task": "Look around", "run_in_background": False}
        service.script.extend(
            [Answer(call=("explore", task)), Answer("Seen."), Answer("Done.")]
        )
        assert set(asked_with(lambda: chat("Have a look"))) == {TEAM}
        assert not events("processing_error")

        # The user chose a key for this conversation. It rests, so the next one answers;
        # once a try says that it works, it is used, though it is not the first.
        chosen = ask("PUT", f"{clerk}/keys", key_id=ids["Private"])
        assert (chosen["wanted"], chosen["whose"]) == (ids["Private"], "here")
        assert asked_with(lambda: chat("Go on")) == [TEAM]
        del service.refuses[PRIVATE]
        look = {"key_id": ids["Private"]}
        assert ask("POST", "settings/backends/acme/look", **look)["look"]["ok"]
        assert states() == {"": "spent", "Private": None, "Team": None}
        assert asked_with(lambda: chat("Go on")) == [PRIVATE]

        # A wrong key is passed over too. With the switch off it is not left.
        service.refuses[PRIVATE] = _wrong(PRIVATE)
        assert asked_with(lambda: chat("Go on")) == [PRIVATE, TEAM]
        assert changes()[-1] == ("Team", [("Private", "wrong")])
        ask("PATCH", "settings/keys/acme", rotate=False)
        assert asked_with(lambda: chat("Go on")) == [PRIVATE]
        (failed,) = events("processing_error")
        assert failed["refusal"]["kind"] == "key"
        ask("PATCH", "settings/keys/acme", rotate=True)

        # New order, a new name, and a chosen key that is taken away.
        ask("PATCH", "settings/keys/acme", order=[ids["Team"], ids[""]])
        ask("PATCH", "settings/keys/acme", id=ids["Team"], name="Everybody")
        ask("DELETE", f"settings/keys/acme?id={ids['Private']}")
        assert [one["name"] for one in keys()["keys"]] == ["Everybody", ""]
        assert asked_with(lambda: chat("Go on")) == [TEAM]
        assert changes()[-1] == ("Everybody", [("Private", "gone")])

        # A KT of before reads one key by the name of the provider: the first one.
        stored = yaml.safe_load((config_path() / "api_keys.yaml").read_text("utf-8"))
        assert stored["acme"] == TEAM

        # A creature may name its key; ``/model key`` tells and changes it.
        config = Path(_creature(tmp_path, name="worker", key_name="Everybody"))
        ask("PATCH", "settings/keys/acme", order=[ids[""]])
        other = ask(
            "POST", "sessions/active/agents", config_path=str(config), name="worker"
        )
        worker = f"sessions/{other['session_id']}/creatures/{other['agent_id']}"

        def command(args: str) -> str:
            asked = {"command": "model", "args": args}
            return ask("POST", f"{worker}/command", **asked)["output"]

        def work() -> list[str]:
            chat = {"message": "Hello"}
            return asked_with(lambda: ask("POST", f"{worker}/chat", **chat))

        assert work() == [TEAM]
        assert "Everybody" in command("key")
        del service.refuses[WORK]
        command("key Key 1")
        look = {"key_id": ids[""]}
        ask("POST", "settings/backends/acme/look", **look)
        assert work() == [WORK]

        # What was chosen holds after the session was closed and opened again.
        ask("PATCH", "settings/keys/acme", order=[ids["Team"]])
        ask("DELETE", f"sessions/active/agents/{other['agent_id']}")
        [saved] = [
            row["name"]
            for row in ask("GET", "sessions?refresh=true")["sessions"]
            if row["agents"] == ["worker"]
        ]
        again = ask("POST", f"sessions/{saved}/resume")
        [there] = ask("GET", f"sessions/active/{again['instance_id']}/creatures")
        worker = f"sessions/{again['instance_id']}/creatures/{there['creature_id']}"
        assert work() == [WORK]
        ask("DELETE", f"sessions/active/agents/{there['creature_id']}")

        # No key is in anything that KT answered, wrote or logged.
        ask("DELETE", "settings/backends/acme")
        client.delete(f"/api/sessions/active/agents/{made['agent_id']}")
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    for key in KEYS:
        assert key not in "\n".join(said)
        assert key not in caplog.text
        assert [path for path in files if key.encode() in path.read_bytes()] == []
    assert "acme" not in json.loads((config_path() / "key-lists.json").read_text())
