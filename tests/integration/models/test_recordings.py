"""Sounds and videos, from a person or a tool to the models that hear and to the others.

A person gives a creature a sound and a video over HTTP and changes its model. What the
models get is read from the requests at their service, a server of the test.
"""

import base64
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.system.converter import nothing_opens
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.recordings import film, sounding, tone
from tests.helpers.waiting import wait_until_sync

pytest.importorskip("av")
pytestmark = pytest.mark.timeout(180)

MODELS = {
    "hears": ["image", "audio"],
    "watches": ["image", "audio", "video"],
    "sees": ["image"],
    "reads": [],
    "deaf": ["image", "audio"],
}
REFUSAL = {"message": "This model does not support audio input."}


@pytest.fixture
def client(monkeypatch, tmp_path) -> Iterator[TestClient]:
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("KT_SESSION_SUMMARY_SOURCE", raising=False)
    monkeypatch.chdir(tmp_path)
    set_service(None)
    with real_llm_providers(), TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


def _posted(client: TestClient, path: str, body: dict | None = None) -> dict:
    answer = client.post(path, json=body or {})
    assert answer.status_code == 200, answer.text
    return answer.json()


def _parts(request: dict, kind: str) -> list[dict]:
    """The parts of one kind in all messages of a request."""
    contents = [message["content"] for message in request["messages"]]
    parts = [part for one in contents if isinstance(one, list) for part in one]
    return [part for part in parts if part["type"] == kind]


def _told(request: dict) -> str:
    said = [message["content"] for message in request["messages"]]
    texts = [one for one in said if isinstance(one, str)]
    return "\n".join([*texts, *(part["text"] for part in _parts(request, "text"))])


def _first_question(request: dict) -> str:
    asked = [one for one in request["messages"] if one["role"] == "user"]
    return json.dumps(asked[0])


def _ear(root: Path) -> Path:
    config = {
        "name": "ear",
        "system_prompt": "You listen.",
        "controller": {"llm": "acme/hears", "tool_format": "native"},
        "tools": [{"name": "read", "type": "builtin"}],
        "compact": {"keep_recent_turns": 1},
    }
    folder = root / "ear"
    folder.mkdir()
    (folder / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return folder


def test_each_model_gets_of_a_recording_what_it_takes(client, tmp_path):
    video = film(tmp_path / "walk.mp4", 4)
    with fake_model_server() as service:
        backend = {"name": "acme", "backend_type": "openai"}
        backend["base_url"] = service.base_url
        _posted(client, "/api/settings/backends", backend)
        _posted(client, "/api/settings/keys", {"provider": "acme", "key": "k"})
        for name, takes in MODELS.items():
            row = {"name": name, "model": name, "provider": "acme", "takes": takes}
            _posted(client, "/api/settings/profiles", {**row, "max_context": 128_000})
        client.put("/api/settings/session-summary", json={"source": "off"})
        path = {"config_path": str(_ear(tmp_path)), "name": "ear"}
        made = _posted(client, "/api/sessions/active/agents", path)
        ear = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"

        def ask(said, *script: Answer) -> dict:
            """Ask the creature; the last request that its model got."""
            service.script.extend([*script, Answer("Yes.")])
            body = {"content": said} if isinstance(said, list) else {"message": said}
            assert _posted(client, f"{ear}/chat", body)["response"] == "Yes."
            return service.chats[-1]

        def turn_to(model: str) -> None:
            _posted(client, f"{ear}/model", {"model": f"acme/{model}"})

        # The model that hears gets the sound, with nothing of KT in the part.
        sound = {"name": "note.wav", "mime": "audio/wav"}
        sound["data_base64"] = base64.b64encode(tone(3)).decode("ascii")
        heard = ask(
            [{"type": "text", "text": "Listen."}, {"type": "file", "file": sound}]
        )
        (part,) = _parts(heard, "input_audio")
        assert set(part) == {"type", "input_audio"}
        assert set(part["input_audio"]) == {"data", "format"}
        raw = base64.b64decode(part["input_audio"]["data"], validate=True)
        begins = {"wav": b"RIFF", "mp3": (b"ID3", b"\xff")}
        assert raw.startswith(begins[part["input_audio"]["format"]])
        assert "LUFS" in _told(heard) and "note.wav" in _told(heard)

        # A later request begins alike, or the service reads the whole talk anew.
        again = ask("And now?")
        assert _first_question(again) == _first_question(heard)

        # A page that is open says at once what the other model gets of a file.
        with client.websocket_connect(f"/ws{ear.removeprefix('/api')}/chat") as page:
            assert page.receive_json()["given"]["sound"]
            turn_to("sees")
            while (told := page.receive_json()).get("activity_type") != "session_info":
                pass
            assert (told["given"]["sound"], told["given"]["frames"]) == (False, True)
        # One that only sees is told how long and loud it is.
        blind = ask("Still?")
        assert not _parts(blind, "input_audio")
        assert "3.00 s" in _told(blind) and "LUFS" in _told(blind)
        # and shown its tones, in a picture that is the same in every later request
        (drawn,) = _parts(blind, "image_url")

        # A video that the read tool opens: pictures from it, all of it, or its sound too.
        look = Answer(call=("read", {"path": str(video), "offset": 1, "limit": 2}))
        seen = ask("Look at the walk.", look)
        first, *frames = _parts(seen, "image_url")
        assert first == drawn
        assert len(frames) > 1 and not _parts(seen, "video_url")
        turn_to("watches")
        (whole,) = _parts(watched := ask("Watch it."), "video_url")
        assert whole["video_url"]["url"].startswith("data:video/mp4;base64,")
        assert set(whole) == {"type", "video_url"}
        assert not _parts(watched, "image_url")
        # Chat Completions takes nothing but text from a tool.
        results = [one for one in watched["messages"] if one["role"] == "tool"]
        assert all(isinstance(one["content"], str) for one in results)
        turn_to("hears")
        both = ask("Hear it.")
        assert len(_parts(both, "input_audio")) == 2
        assert len(_parts(both, "image_url")) == len(frames)
        assert _first_question(both) == _first_question(heard)
        turn_to("reads")
        words = ask("Read it.")
        assert not _parts(words, "image_url") and not _parts(words, "input_audio")

        # A model that KT was told hears, and does not: it goes on without, and once.
        turn_to("deaf")
        # Fault: another creature that could not be built ended the turn of this one.
        with pytest.raises(ConfigError) as unbuilt:
            Agent(AgentConfig(name="unbuilt"), tools=["no tool"])
        with client.websocket_connect(f"/ws{ear.removeprefix('/api')}/chat") as page:
            assert page.receive_json()["given"]["sound"]
            without = ask("Really?", Answer(status=400, error=REFUSAL))
            # The page says so of the next sound, before that is sent.
            while (told := page.receive_json()).get("activity_type") != "session_info":
                pass
            assert (told["given"]["sound"], told["given"]["frames"]) == (False, True)
        assert unbuilt.tb is not None
        assert drawn in _parts(without, "image_url")
        assert not _parts(without, "input_audio") and "LUFS" in _told(without)
        history = client.get(f"{ear}/history").json()["events"]
        (note,) = [
            one
            for one in history
            if one["type"] == "file_note" and one["kind"] == "picture_left_out"
        ]
        assert note["recording"] and note["count"] == 2
        before = len(service.chats)
        assert not _parts(ask("Again?"), "input_audio")
        assert len(service.chats) == before + 1

        # What a compaction reads are words, and a session that goes on has it all again.
        turn_to("hears")
        sent = ask("Once more.")
        (saved,) = (tmp_path / "sessions").glob("*.kohakutr")
        closed = client.delete(f"/api/sessions/active/{made['session_id']}")
        assert closed.status_code == 200, closed.text
        back = _posted(client, f"/api/sessions/{saved.stem}/resume")
        live = client.get(f"/api/sessions/active/{back['instance_id']}").json()
        ear = (
            f"/api/sessions/{back['instance_id']}/creatures/"
            f"{live['creatures'][0]['creature_id']}"
        )
        resumed = ask("Back again.")
        assert _parts(resumed, "input_audio") == _parts(sent, "input_audio")
        before = len(service.chats)
        service.reply = "They listened to a tone and watched a walk."
        _posted(client, f"{ear}/command", {"command": "compact", "args": ""})
        wait_until_sync(lambda: len(service.chats) > before)
        assert not _parts(service.chats[before], "input_audio")
        assert len(json.dumps(service.chats[before])) < 60_000

        # One that is refused for its length is made anew, with the sound in it.
        said = [{"type": "text", "text": "This one."}, {"type": "file", "file": sound}]
        too_long = {"message": "maximum context length is 8192 tokens"}
        too_long["code"] = "context_length_exceeded"
        shorter = [Answer(status=400, error=too_long), Answer("They listened.")]
        rescued = ask(said, *shorter)
        assert len(_parts(rescued, "input_audio")) == 1
        assert not _parts(rescued, "file")


def test_a_computer_without_a_converter_gets_one_when_asked(
    client, tmp_path, monkeypatch
):
    """The user gives a voice message, is told that nothing here opens it, presses the one
    button for that, and the creature hears it without being given it again."""
    voice = sounding(tmp_path / "voice.opus", "libopus")
    media = "/api/settings/media"

    def settled() -> dict:
        wait_until_sync(lambda: client.get(media).json()["status"] != "setting_up")
        return client.get(media).json()

    with fake_model_server() as service, nothing_opens(monkeypatch) as index:
        backend = {"name": "acme", "backend_type": "openai"}
        backend["base_url"] = service.base_url
        _posted(client, "/api/settings/backends", backend)
        _posted(client, "/api/settings/keys", {"provider": "acme", "key": "k"})
        row = {"name": "hears", "model": "hears", "provider": "acme"}
        row |= {"takes": MODELS["hears"], "max_context": 128_000}
        _posted(client, "/api/settings/profiles", row)
        client.put("/api/settings/session-summary", json={"source": "off"})
        path = {"config_path": str(_ear(tmp_path)), "name": "ear"}
        made = _posted(client, "/api/sessions/active/agents", path)
        ear = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"

        def ask(*said: dict) -> dict:
            service.script.append(Answer("Yes."))
            _posted(client, f"{ear}/chat", {"content": list(said)})
            return service.chats[-1]

        def needs() -> list[dict]:
            history = client.get(f"{ear}/history").json()["events"]
            return [one for one in history if one.get("kind") == "needs_converter"]

        def given(path: Path, mime: str) -> dict:
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            file = {"name": path.name, "mime": mime, "data_base64": data}
            return {"type": "file", "file": file}

        # What the service takes as it is needs nothing: it is the very file.
        note = tmp_path / "note.wav"
        note.write_bytes(tone(3))
        listen = {"type": "text", "text": "Listen."}
        plain = ask(listen, given(note, "audio/wav"))
        (part,) = _parts(plain, "input_audio")
        assert "LUFS" in _told(plain)
        assert base64.b64decode(part["input_audio"]["data"]) == note.read_bytes()
        assert not needs()

        # The rest is told: to the model what it lacks, to the user once what to do.
        deaf = ask(listen, given(voice, "audio/ogg"))
        assert len(_parts(deaf, "input_audio")) == 1
        assert "3.00 s" in _told(deaf)
        ask(listen)
        (told,) = needs()
        assert told["names"] == ["voice.opus"] and told["size_mb"] == 28
        # It belongs to that answer: another version of it does not show the note.
        assert (told["turn_index"], told["branch_id"]) == (told["turn"], 1)
        assert client.get(media).json()["status"] == "can_set_up"

        # The line breaks, and the next press gets it. An open page hears of it.
        index.is_up = False
        _posted(client, f"{media}/set-up")
        assert settled()["fault"]
        index.is_up = True
        with client.websocket_connect(f"/ws{ear.removeprefix('/api')}/chat") as page:
            assert page.receive_json()["given"]["converts"] is False
            _posted(client, f"{media}/set-up")
            while (now := page.receive_json()).get("activity_type") != "session_info":
                pass
            assert now["given"]["converts"]
        now = settled()
        assert (now["status"], now["uses"], now["fault"]) == ("ready", "fetched", "")
        heard = ask(listen)
        assert len(_parts(heard, "input_audio")) == 2 and "LUFS" in _told(heard)

        # Deleted again, what was heard once is not taken from the conversation.
        assert client.delete(f"{media}/converter").json()["status"] == "can_set_up"
        assert _parts(ask(listen), "input_audio") == _parts(heard, "input_audio")
        assert len(needs()) == 1
