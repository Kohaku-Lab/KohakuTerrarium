"""What a user says becomes text: the models, the names that go along, the characters.

Driven over HTTP as the page does it. The services are stand-ins written from their
documentation, the program that hears on this computer is one of the test.
"""

import json
import subprocess
import sys
from collections.abc import Iterator
from functools import partial
from pathlib import Path

import psutil
import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.llm.voice.local import process
from kohakuterrarium.llm.voice.local.catalog import BY_ID
from kohakuterrarium.llm.voice.local.place import PLACE
from kohakuterrarium.cli import main
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.studio.identity.llm.voice import change_words
from kohakuterrarium.studio.voice.heard import write_down
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.models.voice_server import (
    GROQ,
    MISTRAL,
    OPENAI,
    OPENROUTER,
    VoiceServer,
    speech,
    voice_server,
)
from tests.helpers.waiting import wait_until_sync

pytestmark = [pytest.mark.timeout(90), pytest.mark.real_llm_provider]

SETTINGS = "/api/settings"
VOICE = f"{SETTINGS}/voice"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    for name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    set_service(LocalTerrariumService(Terrarium(session_dir=str(folder))))
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> Iterator[VoiceServer]:
    with voice_server(monkeypatch) as fake:
        yield fake


def _say(client: TestClient, sound: bytes, status: int = 200, **along) -> dict:
    body = json.dumps(along).encode() + b"\n" + sound
    answer = client.post("/api/voice/hear", content=body)
    assert answer.status_code == status, answer.text
    return answer.json() if status == 200 else answer.json()["detail"]


def _provider(client: TestClient, name: str, url: str, *models: str) -> None:
    backend = {"name": name, "backend_type": "openai", "base_url": url}
    assert client.post(f"{SETTINGS}/backends", json=backend).status_code == 200
    key = {"provider": name, "key": f"key-of-{name}"}
    assert client.post(f"{SETTINGS}/keys", json=key).status_code == 200
    for model in models:
        body = {"provider": name, "model": model}
        assert client.post(f"{VOICE}/models", json=body).status_code == 200


def test_a_user_finds_a_model_and_speaks(
    client: TestClient, services: VoiceServer, tmp_path: Path
):
    # Nothing hears yet; the page can say so and lead to the choice.
    assert _say(client, speech(), 409)["code"] == "no_model"

    # A service that KT offers needs only a key, and hears from then on.
    told = client.get(VOICE).json()
    assert [one["name"] for one in told["offered"]] == ["groq"]
    key = {"service": "groq", "key": " gsk_1 "}
    told = client.post(f"{VOICE}/services", json=key).json()
    assert told["offered"] == [] and told["usual"] == "groq/whisper-large-v3-turbo"

    words = {"words": ["Karyo", " karyo ", "琥珀\n瀏覽器", "x" * 90]}
    assert client.put(f"{VOICE}/words", json=words).json() == {
        "words": ["Karyo", "琥珀 瀏覽器"]
    }
    client.post(f"{SETTINGS}/ui-prefs", json={"values": {"kt-locale": "zh-TW"}})
    project = tmp_path / "shop"
    (project / ".git").mkdir(parents=True)
    (project / ".git" / "HEAD").write_text("ref: refs/heads/fix/till\n")
    (project / ".git" / "objects").mkdir()
    (project / ".git" / "refs").mkdir()

    services.texts = ["把Karyo的软件更新一下,然后看fix/till"]
    here = {"names": ["store.py"], "folder": str(project), "language": "zh-TW"}
    heard = _say(client, speech(), **here)
    # In the characters of the page, with the gaps a person would leave.
    assert heard["text"] == "把 Karyo 的軟件更新一下，然後看 fix/till"
    assert heard["model"] == "groq/whisper-large-v3-turbo"
    [asked] = services.asked
    assert (asked.host, asked.key, asked.said["language"]) == (GROQ, "gsk_1", ["zh"])
    [prompt] = asked.said["prompt"]
    for name in ("Karyo", "琥珀 瀏覽器", "store.py", "fix/till", "Gems"):
        assert name in prompt

    # What cannot be heard is no text, and a refusal says what to do.
    silence = speech(1.0, pause_at=(0.0, 0.5))
    assert _say(client, silence, 422)["code"] == "silent"
    assert len(services.asked) == 1
    for status, code, answered in (
        (401, "bad_key", 409),
        (429, "too_many", 429),
        (413, "too_long", 413),
        (500, "failed", 409),
    ):
        services.refusal = (status, {"error": {"message": "no, gsk_1"}})
        refused = _say(client, speech(), answered)
        assert refused["code"] == code
    # The limit of a minute is waited for; that of a day is told with its end.
    services.texts = ["收到了"]
    services.refusal = (429, {}, {"retry-after": "0.05"})
    assert _say(client, speech())["text"] == "收到了"
    services.refusal = (429, {}, {"retry-after": "864"})
    assert _say(client, speech(), 429)["wait"] == 864
    assert _say(client, b"no sound", 400).startswith("The recording")
    # A model that only repeats the names it was told has heard nothing.
    services.texts = [prompt]
    assert _say(client, speech(), 422, **here)["code"] == "silent"
    # One that writes them into the middle of a sentence is asked again without them.
    names = prompt.partition("：")[2]
    services.texts = [f"請 Gems 看一下{names}", "請 Gems 看一下。"]
    assert _say(client, speech(), **here)["text"] == "請 Gems 看一下。"
    assert "prompt" not in services.asked[-1].said

    # It is a provider like the others that KT knows; one of the user's own by the same
    # name stays theirs, and once it is deleted KT's is there again.
    def is_of_kt() -> bool:
        rows = client.get(f"{SETTINGS}/backends").json()["backends"]
        return next(row["built_in"] for row in rows if row["name"] == "groq")

    assert is_of_kt()
    own = {"backend_type": "openai", "base_url": "http://127.0.0.1:9/v1"}
    client.post(f"{SETTINGS}/backends", json=own | {"name": "groq"})
    assert not is_of_kt()
    client.delete(f"{SETTINGS}/backends/groq")
    assert is_of_kt()

    # The provider goes, and the choice with it.
    client.post(f"{SETTINGS}/backends", json=own | {"name": "house"})
    client.post(f"{VOICE}/models", json={"provider": "house", "model": "ear"})
    client.put(VOICE, json={"model": "house/ear"})
    gone = client.delete(f"{SETTINGS}/backends/house").json()
    assert [use["kind"] for use in gone["without_model"]] == ["voice"]
    assert client.get(VOICE).json()["model"] == ""


@pytest.mark.parametrize(
    ("host", "path", "model", "names", "language"),
    [
        (OPENAI, "/v1", "gpt-transcribe", "keywords[]", ("languages[]", "zh-tw")),
        (GROQ, "/openai/v1", "whisper-large-v3", "prompt", ("language", "zh")),
        (
            MISTRAL,
            "/v1",
            "voxtral-mini-transcribe-3",
            "context_bias",
            ("languages", "zh"),
        ),
        (
            OPENROUTER,
            "/api/v1",
            "openai/gpt-transcribe",
            "keyterms[]",
            ("language", "zh"),
        ),
        (OPENROUTER, "/api/v1", "openai/whisper-1", "prompt", ("language", "zh")),
        ("house", "/v1", "whisper-1", "prompt", ("language", "zh")),
    ],
)
def test_every_service_gets_the_names_as_it_takes_them(
    client: TestClient, services: VoiceServer, host, path, model, names, language
):
    url = f"{services.url}{path}" if host == "house" else f"https://{host}{path}"
    _provider(client, "mine", url, model)
    client.put(VOICE, json={"model": f"mine/{model}"})
    _say(client, speech(), names=["Karyo"], language="zh-TW")
    [asked] = services.asked
    assert "Karyo" in "\n".join(asked.said[names])
    field, value = language
    assert asked.said[field][0] == value
    assert asked.said["model"] == [model]


HEARS = """
from kohakuterrarium.llm.voice.service import VoiceError, VoiceModel, VoiceService

class Parrot(VoiceService):
    longest_s = 6.0

    def models(self, caller):
        return [VoiceModel("p1", "Parrot one"), VoiceModel("p2", ready=False)]

    async def hear(self, heard):
        if "fall" in heard.words:
            raise RuntimeError("it fell")
        return f"{heard.model} {heard.sound.seconds:.0f}"

    def voices(self, caller):
        return [VoiceModel("low", "Low voice", language="de")]

    async def say(self, text, voice, language, caller):
        return b"OggS" + f"{voice} {language} {text}".encode()
"""


def test_a_package_hears_and_speaks(client: TestClient, tmp_path: Path):
    source = tmp_path / "parrot"
    source.mkdir()
    service = {"name": "parrot", "module": "kt_parrot_voice", "class": "Parrot"}
    manifest = {"name": "parrot", "version": "0.1.0", "voice_services": [service]}
    (source / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    (source / "kt_parrot_voice.py").write_text(HEARS, encoding="utf-8")
    install_package(str(source))

    told = client.get(VOICE).json()
    assert told["usual"] == "parrot/p1"
    # A long recording is cut where nobody speaks, and read in its order.
    heard = _say(client, speech(14.0, pause_at=(5.0, 10.0)))
    assert heard["text"] == "p1 5 p1 5 p1 4"
    refused = _say(client, speech(), 409, names=["fall"])
    assert refused["code"] == "failed" and "it fell" in refused["message"]

    [voice] = client.get("/api/voice/voices").json()["voices"]
    assert (voice["selector"], voice["language"]) == ("parrot/low", "de")
    body = {"text": "Guten Tag", "voice": voice["selector"], "language": "de"}
    said = client.post("/api/voice/say", json=body)
    assert said.headers["content-type"] == "audio/ogg"
    assert said.content == b"OggSlow de Guten Tag"


ENGINE = """
import os, time
from pathlib import Path

class TranscribeError(Exception): pass
class UnsupportedRequest(TranscribeError): pass
class NotImplementedByModel(TranscribeError): pass

class Model:
    def __init__(self, path, backend):
        print("the engine talks")
        if backend != "cpu":
            raise TranscribeError("no graphics card")
        self.path = Path(path)
    def session(self, n_threads):
        return self
    def run(self, samples, language=None, vocabulary=None):
        if vocabulary and "die" in vocabulary:
            os._exit(3)
        if vocabulary and "sleep" in vocabulary:
            time.sleep(60)
        if language == "xx":
            raise UnsupportedRequest("xx")
        self.text = f"{self.path.stem} {language} {len(samples)} {len(vocabulary or ())} {os.getpid()}"
        return self
"""


def test_a_model_of_this_computer(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    if not PLACE.runs_here:
        pytest.skip("no engine for this kind of computer")
    ears = process.Ears()
    monkeypatch.setattr("kohakuterrarium.llm.voice.local.service.EARS", ears)
    [name, other, *_] = [one["id"] for one in client.get(VOICE).json()["local"]]
    refused = _say(client, speech(), 409, model=f"this-computer/{name}")
    assert refused["code"] == "no_model"

    # Both have been downloaded.
    engine = PLACE.engine / "transcribe_cpp"
    engine.mkdir(parents=True)
    (engine / "__init__.py").write_text(ENGINE, encoding="utf-8")
    for one in (name, other):
        PLACE.file(BY_ID[one]).parent.mkdir(exist_ok=True)
        PLACE.file(BY_ID[one]).write_bytes(b"model")
    told = client.get(VOICE).json()
    assert told["usual"] == f"this-computer/{name}"
    assert [one["status"] for one in told["local"]][:3] == ["ready", "ready", "absent"]

    def pid(**along) -> str:
        text = _say(client, speech(1.0), **along)["text"]
        assert "16000" in text
        return text.split()[-1]

    first = pid(language="zh-TW")
    assert pid(language="xx") == first
    assert pid(model=f"this-computer/{other}") == first
    # The memory is given back when nobody speaks, and the next recording is heard.
    with monkeypatch.context() as soon:
        soon.setattr(ears, "_idle_s", 0.01)
        assert pid() == first
    wait_until_sync(lambda: not psutil.pid_exists(int(first)), what="its end")
    second = pid()
    assert second != first
    refused = _say(client, speech(), 409, names=["die"])
    assert "ended by itself" in refused["message"]
    assert pid() != second

    # Two accounts share the process and nothing of what they say.
    change_words(["Zebra", "Quagga"], user_id=7)
    ear = f"this-computer/{name}"
    of = {
        user: client.portal.call(
            partial(write_down, speech(1.0), user_id=user, model=ear)
        )["text"].split()
        for user in (7, 8)
    }
    assert int(of[7][-2]) == int(of[8][-2]) + 2 and of[7][-1] == of[8][-1]

    client.put(VOICE, json={"model": f"this-computer/{name}"})
    ears.end()
    left = client.delete(f"{VOICE}/local/{name}").json()["local"]
    assert left[0]["status"] == "absent"
    assert client.get(VOICE).json()["model"] == ""
    assert client.get(VOICE).json()["usual"] == f"this-computer/{other}"


SPEAKS_AND_DIES = """
import asyncio, os, sys, threading
from pathlib import Path
import numpy as np
from kohakuterrarium.llm.voice.local.process import Ears

def hear(words):
    sound = np.zeros(1600, dtype="<f4")
    return asyncio.run(ears.hear(Path(sys.argv[1]), Path("m"), sound, words, ""))

ears = Ears()
print(hear([]).split()[-1], flush=True)
threading.Thread(target=hear, args=(["sleep"],), daemon=True).start()
threading.Event().wait(0.5)
os._exit(1)
"""


def test_the_process_ends_with_kt_however_that_ends(tmp_path: Path):
    engine = tmp_path / "engine" / "transcribe_cpp"
    engine.mkdir(parents=True)
    (engine / "__init__.py").write_text(ENGINE, encoding="utf-8")
    # It dies while a recording is being written down.
    kt = subprocess.run(
        [sys.executable, "-c", SPEAKS_AND_DIES, str(engine.parent)],
        stdout=subprocess.PIPE,
        text=True,
        timeout=60,
    )
    pid = int(kt.stdout)
    wait_until_sync(lambda: not psutil.pid_exists(pid), what="the model to end")


def test_a_download_that_is_wrong_is_told_and_not_used(
    client: TestClient, services: VoiceServer, monkeypatch: pytest.MonkeyPatch
):
    if not PLACE.runs_here:
        pytest.skip("no engine for this kind of computer")
    monkeypatch.setenv("HF_ENDPOINT", services.url)
    (PLACE.engine / "transcribe_cpp").mkdir(parents=True)
    [name, *_] = [one["id"] for one in client.get(VOICE).json()["local"]]
    assert client.post(f"{VOICE}/local/{name}").status_code == 200

    def row() -> dict:
        return client.get(f"{VOICE}/local").json()["local"][0]

    wait_until_sync(lambda: row()["fault"], what="the download to fail")
    assert row()["status"] == "absent"
    assert client.get(VOICE).json()["usual"] == ""


def test_the_command_says_and_changes_the_same(
    client: TestClient, capsys, monkeypatch: pytest.MonkeyPatch
):
    _provider(client, "mine", "https://a.example/v1", "ear-1")

    def kt(*words: str) -> str:
        monkeypatch.setattr("sys.argv", ["kt", "config", "voice", *words])
        assert main() == 0
        return capsys.readouterr().out

    assert "mine/ear-1" in kt("list")
    assert "mine/ear-1" in kt("set", "mine/ear-1")
    kt("words", "Karyo", "Gems")
    kt("words", "--remove", "gems")
    told = client.get(VOICE).json()
    assert (told["model"], told["words"]) == ("mine/ear-1", ["Karyo"])
    assert "mine/ear-2" in kt("add", "mine", "ear-2")
    kt("delete", "mine/ear-1")
    assert "mine/ear-2" in kt("list") and "ear-1" not in kt("list")
    kt("set", "default")
    assert client.get(VOICE).json()["model"] == ""
