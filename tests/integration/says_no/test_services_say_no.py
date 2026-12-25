"""Integration test for services other than the creature's model that say no.

A person works with a creature over HTTP while its web search has no key, two MCP
servers cannot be used, pictures are refused and the model for compactions and
summaries has the wrong key. Each of these is told as what it means, and the creature
goes on. All services are servers of the test on this computer.
"""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from PIL import Image

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils.refusal import told_apart
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(120)

PICTURE = "data:image/png;base64,iVBORw0KGgo="
WRONG_KEY = Answer(status=401, error={"message": "Incorrect API key provided: k."})


class _Closed(BaseHTTPRequestHandler):
    """An MCP server that wants a sign-in, and a Git host without repositories."""

    def do_GET(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(401 if self.path.startswith("/mcp") else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_POST = do_DELETE = do_GET

    def log_message(self, *_args) -> None:
        pass


@pytest.fixture
def closed_door() -> Iterator[str]:
    """The address of a server that lets nobody in."""
    with LocalHTTPServer(("127.0.0.1", 0), _Closed) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


@pytest.fixture
def client(monkeypatch, tmp_path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("KT_SESSION_SUMMARY_SOURCE", raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GCM_INTERACTIVE", "never")
    monkeypatch.chdir(tmp_path)
    set_service(None)
    with real_llm_providers(), TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


def _clerk(root: Path, door: str) -> Path:
    config = {
        "name": "clerk",
        "system_prompt": "You help.",
        "controller": {"llm": "acme/think", "tool_format": "native"},
        "tools": [
            {"name": "read", "type": "builtin"},
            {
                "name": "web_search",
                "type": "builtin",
                "options": {"backend": "deepseek"},
            },
        ],
        "subagents": [{"name": "explore", "type": "builtin"}],
        "compact": {"keep_recent_turns": 1},
        "history": {
            "embedding": {
                "provider": "api",
                "model": "m",
                "base_url": f"{door}/v1",
                "api_key_env": "NOBODYS_KEY",
            }
        },
        "mcp_servers": [
            {"name": "files", "transport": "stdio", "command": "no-such-program"},
            {"name": "notes", "transport": "streamable_http", "url": f"{door}/mcp"},
        ],
    }
    folder = root / "clerk"
    folder.mkdir()
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return folder


def _posted(client: TestClient, path: str, body: dict) -> dict:
    answer = client.post(path, json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _kind(text: str) -> str:
    told = told_apart(text)
    return told[0].kind if told else f"not told: {text}"


def test_the_work_goes_on_and_says_what_was_refused(client, closed_door, tmp_path):
    with fake_model_server() as model:
        for name in ("acme", "other"):
            _posted(
                client,
                "/api/settings/backends",
                {"name": name, "backend_type": "openai", "base_url": model.base_url},
            )
            _posted(client, "/api/settings/keys", {"provider": name, "key": "k"})
            _posted(
                client,
                "/api/settings/profiles",
                {
                    "name": "think",
                    "model": f"{name}-think",
                    "provider": name,
                    "max_context": 128000,
                },
            )
        _posted(client, "/api/settings/compact-model", {"name": "other/think"})
        client.put("/api/settings/session-summary", json={"source": "off"})
        made = _posted(
            client,
            "/api/sessions/active/agents",
            {"config_path": str(_clerk(tmp_path, closed_door)), "name": "clerk"},
        )
        sid = made["session_id"]
        clerk = f"/api/sessions/{sid}/creatures/{made['agent_id']}"

        def events(kind: str) -> list[dict]:
            history = client.get(f"{clerk}/history").json()
            return [event for event in history["events"] if event["type"] == kind]

        def notes(kind: str) -> list[dict]:
            return [note for note in events("file_note") if note["kind"] == kind]

        # The search has no key: the model and the row of the call say the same.
        model.script.extend(
            [Answer(call=("web_search", {"query": "vue"})), Answer("No search.")]
        )
        _posted(client, f"{clerk}/chat", {"message": "What is new in Vue?"})
        (refused,) = events("tool_result")
        assert _kind(refused["error"]) == "no_key"
        assert "No key for DeepSeek is saved." in json.dumps(model.chats[-1])

        # The servers that are missing are named, each with its own reason.
        missing = {n["server"]: _kind(n["error"]) for n in notes("mcp_missing")}
        assert missing == {"files": "program", "notes": "denied"}

        # A refused picture is left out, and the person is told in that turn.
        model.script.extend(
            [
                Answer(status=400, error={"message": "Invalid image data."}),
                Answer("I could not see it."),
            ]
        )
        picture = [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": PICTURE}},
        ]
        said = _posted(client, f"{clerk}/chat", {"content": picture})
        assert said["response"] == "I could not see it."
        (left_out,) = notes("picture_left_out")
        assert (left_out["count"], left_out["service"]) == (1, "acme")
        assert left_out["said"] == "Invalid image data."
        assert left_out["turn_index"] == 2

        # So is one that a sub-agent looked at, and the line names the sub-agent.
        Image.new("RGB", (8, 8)).save(tmp_path / "plan.png")
        look = {"task": "Look at plan.png", "run_in_background": False}
        model.script.extend(
            [
                Answer(call=("explore", look)),
                Answer(call=("read", {"path": str(tmp_path / "plan.png")})),
                Answer(status=400, error={"message": "Invalid image data."}),
                Answer("The plan cannot be seen."),
                Answer("Nobody could see it."),
            ]
        )
        said = _posted(client, f"{clerk}/chat", {"message": "And the plan?"})
        assert said["response"] == "Nobody could see it."
        by_creature, by_subagent = notes("picture_left_out")
        assert "subagent" not in by_creature
        assert (by_subagent["subagent"], by_subagent["count"]) == ("explore", 1)

        # A question asked beside the chat says so too, where the person asked it.
        model.script.extend(
            [
                Answer(call=("read", {"path": str(tmp_path / "plan.png")})),
                Answer(status=400, error={"message": "Invalid image data."}),
                Answer("No plan to see."),
            ]
        )
        _posted(client, f"{clerk}/command", {"command": "btw", "args": "The plan?"})
        wait_until_sync(
            lambda: len(notes("picture_left_out")) == 3, what="the line of the side"
        )
        assert [n.get("side") for n in notes("picture_left_out")] == [None, None, True]

        def compacted() -> None:
            for number in range(3):
                model.script.append(Answer("kept " * 80))
                _posted(client, f"{clerk}/chat", {"message": f"{number} " * 80})

        # The model for compactions is refused: the creature's own writes the summary.
        compacted()
        model.script.extend([WRONG_KEY, Answer("Vue and a picture.")])
        _posted(client, f"{clerk}/command", {"command": "compact", "args": ""})
        wait_until_sync(lambda: events("compact_complete"), what="the compaction")
        assert "other does not accept the key" in json.dumps(
            events("compact_complete")[-1]
        )
        # Nobody writes it: the reason is that of the creature's own model.
        compacted()
        model.script.extend(
            [WRONG_KEY, Answer(status=402, error={"message": "Insufficient Balance"})]
        )
        _posted(client, f"{clerk}/command", {"command": "compact", "args": ""})
        wait_until_sync(lambda: events("processing_error"), what="the refusal")
        assert _kind(events("processing_error")[-1]["error"]) == "credit"

        # Asked for by hand, the summary says that the model did not write it.
        client.put(
            "/api/settings/session-summary",
            json={"source": "llm", "model": "other/think"},
        )
        model.script.append(WRONG_KEY)
        summary = _posted(client, f"/api/sessions/{sid}/summary/refresh", {})
        assert summary["summary"]["source"] != "llm" and summary["summary"]["text"]
        assert _kind(summary["failed"]) == "key"

        # A saved session without its model for embeddings is searched by words.
        assert client.delete(f"/api/sessions/active/{sid}").status_code == 200
        (saved,) = (tmp_path / "sessions").glob("*.kohakutr")
        answer = client.get(f"/api/sessions/{saved.stem}/search", params={"q": "vue"})
        assert answer.status_code == 200, answer.text
        found = answer.json()
        assert found["count"] and "NOBODYS_KEY" in found["warning"]


@pytest.mark.parametrize(
    "path, kind",
    [("/team/pack.git", "repository"), ("", "unreached")],
)
def test_a_package_that_cannot_be_had_says_why(client, closed_door, path, kind):
    url = f"{closed_door}{path}" if path else "http://127.0.0.1:1/team/pack.git"
    refused = client.post("/api/registry/install", json={"url": url})
    assert refused.status_code >= 400
    assert _kind(refused.json()["detail"]) == kind
