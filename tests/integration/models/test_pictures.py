"""Which model draws: chosen in Settings, in a chat or by a creature's config.

Driven through the HTTP and WebSocket API as the page does it. The services that draw are
stand-ins written from their documentation, the model of the conversation is scripted.
"""

import base64
import io
import re
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.llm.pictures import choice, gemini, images_api
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.picture_server import (
    GEMINI,
    OPENAI,
    OPENROUTER,
    PictureServer,
    picture_server,
)

pytestmark = [pytest.mark.timeout(90), pytest.mark.real_llm_provider]

SETTINGS = "/api/settings"
CREATURE = """\
name: painter
system_prompt: "You draw what is asked."
llm: house/talker
input: {{type: none}}
output: {{type: stdout}}
tools:
  - {tool}
"""


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    set_service(LocalTerrariumService(Terrarium(session_dir=str(folder))))
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


@pytest.fixture
def talker(client: TestClient) -> Iterator:
    """The model of the conversation, at a provider of the user's own."""
    with fake_model_server() as fake:
        backend = {"name": "house", "backend_type": "openai"}
        backend["base_url"] = f"http://127.0.0.1:{fake.port}/v1"
        assert client.post(f"{SETTINGS}/backends", json=backend).status_code == 200
        preset = {"name": "talker", "model": "talker-1", "provider": "house"}
        assert client.post(f"{SETTINGS}/profiles", json=preset).status_code == 200
        yield fake


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> Iterator[PictureServer]:
    with picture_server(monkeypatch) as fake:
        yield fake


def _key(client: TestClient, provider: str) -> None:
    body = {"provider": provider, "key": f"key-of-{provider}"}
    assert client.post(f"{SETTINGS}/keys", json=body).status_code == 200


def _open(client: TestClient, tmp_path: Path, tool: str, name: str = "painter"):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE.format(tool=tool), encoding="utf-8")
    started = client.post(
        "/api/sessions/active/agents", json={"config_path": str(folder)}
    )
    assert started.status_code == 200, started.text
    ids = started.json()
    return f"sessions/{ids['session_id']}/creatures/{ids['agent_id']}"


def _turn(ws, talker, message: str, **call) -> None:
    """One turn in which the creature draws as ``call`` says."""
    talker.script.extend([Answer(call=("image_gen", call)), Answer("Here it is.")])
    ws.send_json({"type": "input", "content": message})
    while True:
        frame = ws.receive_json()
        if frame.get("type") == "processing_end" and not frame.get(
            "awaiting_background"
        ):
            return


def _color(data: bytes) -> tuple[int, ...]:
    with Image.open(io.BytesIO(data)) as drawn:
        return drawn.convert("RGB").getpixel((4, 4))


def _shown(client: TestClient, where: str) -> list[str]:
    """The addresses of the pictures in the conversation, the newest last."""
    text = client.get(f"/api/{where}/history").text
    found = re.findall(r"/api/sessions/[^\"\\]+?\.(?:png|webp)", text)
    return list(dict.fromkeys(found))


def test_the_model_that_draws_is_chosen_like_the_one_that_talks(
    client: TestClient, talker, services: PictureServer, tmp_path: Path
):
    # Without any service that draws no model is named, here as in Settings.
    where = _open(client, tmp_path, "image_gen")
    now = client.get(f"/api/{where}/pictures").json()
    settings = client.get(f"{SETTINGS}/pictures").json()
    assert (now["model"], now["name"], now["works"]) == ("", "", False)
    assert settings["usual"] == ""
    listed = {"command": "model", "args": "pictures"}
    told = client.post(f"/api/{where}/command", json=listed).json()["output"]
    assert "Pictures: none yet" in told and "you are signed in to" not in told

    # Nobody chose one: the service that has a key draws, OpenAI with its own fields.
    _key(client, "openai")
    now = client.get(f"/api/{where}/pictures").json()
    assert (now["model"], now["whose"]) == ("openai/gpt-image-2.6-sunburst", "nobody")
    services.colors = iter(["red", "blue", "lime", "yellow", "black", "white"])
    with client.websocket_connect(f"/ws/{where}/chat") as ws:
        _turn(ws, talker, "draw", prompt="a fox", aspect_ratio="16:9", n=2)
        assert (services.last.host, services.last.key) == (OPENAI, "key-of-openai")
        assert services.last.body["size"] == "1536x864"
        red, blue = _shown(client, where)
        assert _color(client.get(red).content) == (255, 0, 0)

        # Settings say Gemini: its own address and key, one more picture to work from.
        _key(client, "gemini")
        chosen = {"model": "gemini/gemini-nano-banana-3"}
        answer = client.put(f"{SETTINGS}/pictures", json=chosen)
        assert answer.status_code == 200, answer.text
        assert client.get(f"/api/{where}/pictures").json()["whose"] == "settings"
        _turn(ws, talker, "again", prompt="as a stamp", num_last_images_to_include=1)
        asked = services.last
        assert (asked.host, asked.path, asked.key) == (
            GEMINI,
            "gemini-nano-banana-3",
            "key-of-gemini",
        )
        assert [_color(one) for one in asked.pictures] == [(0, 0, 255)]
        # Without the draft that it made while it thought.
        assert _color(client.get(_shown(client, where)[-1]).content) == (0, 255, 0)
        assert len(_shown(client, where)) == 3

        # This chat takes another, and the user says how many pictures go along.
        _key(client, "openrouter")
        here = {"model": "openrouter/google/gemini-nano-banana-3", "last_pictures": 2}
        now = client.put(f"/api/{where}/pictures", json=here).json()
        assert (now["whose"], now["last_whose"], now["last_pictures"]) == (
            "here",
            "here",
            2,
        )
        _turn(ws, talker, "more", prompt="both", resolution="2K", aspect_ratio="1:1")
        asked = services.last
        assert (asked.host, asked.body["model"]) == (
            OPENROUTER,
            "google/gemini-nano-banana-3",
        )
        urls = [one["image_url"]["url"] for one in asked.body["input_references"]]
        sent = [_color(base64.b64decode(url.partition(",")[2])) for url in urls]
        assert sent == [(0, 255, 0), (0, 0, 255)]
        yellow = client.get(_shown(client, where)[-1]).content
        assert max(map(abs, map(int.__sub__, _color(yellow), (255, 255, 0)))) < 12

        # Nothing is asked for what the model cannot draw; the creature reads why.
        before = len(services.asked)
        _turn(ws, talker, "odd", prompt="long", aspect_ratio="7:3")
        assert len(services.asked) == before
        assert "aspect ratios: 1:1" in str(talker.requests[-1][2]["messages"][-1])

        # The command says the same, and changes it: the setting holds again.
        def command(args: str) -> dict:
            body = {"command": "model", "args": f"pictures {args}".strip()}
            return client.post(f"/api/{where}/command", json=body).json()

        assert here["model"] in str(command(""))
        assert "openrouter" not in str(command("default"))
        assert "/model pictures last" in str(command("last many"))
        command("last default")
        now = client.get(f"/api/{where}/pictures").json()
        assert (now["model"], now["last_pictures"]) == (chosen["model"], -1)

        # What Gemini refuses is said with its reason.
        _turn(ws, talker, "bad", prompt="something forbidden")
        assert "IMAGE_SAFETY" in str(talker.requests[-1][2]["messages"][-1])

    # Two of OpenAI, one of Gemini by their lists, one with the dollars it was told.
    session = where.split("/")[1]
    told = client.get(f"/api/sessions/{session}/summary", params={"only": "subagents"})
    made = told.json()["totals"]["subagents"]
    by_openai = (600 * 5 + 400 * 8 + 4000 * 30) / 1e6
    by_gemini = (1000 * 1.5 + 2000 * 30 + 1000 * 7.5) / 1e6
    assert made["pictures"] == 4 and not made["unpriced_media"]
    assert made["cost_usd"] == pytest.approx(by_openai + by_gemini + 0.04)


def test_a_stop_ends_the_wait_for_a_picture(
    client: TestClient, talker, services: PictureServer, tmp_path: Path
):
    _key(client, "gemini")
    where = _open(client, tmp_path, "image_gen")
    services.hold = threading.Event()
    talker.script.append(Answer(call=("image_gen", {"prompt": "slow"})))
    with client.websocket_connect(f"/ws/{where}/chat") as ws:
        ws.send_json({"type": "input", "content": "draw"})
        assert services.arrived.wait(30)
        [job] = client.get(f"/api/{where}/jobs").json()
        stopped = client.post(f"/api/{where}/tasks/{job['job_id']}/stop")
        assert stopped.status_code == 200, stopped.text
        assert services.gone.wait(30)


def test_what_a_config_says_and_models_of_ones_own(
    client: TestClient, talker, services: PictureServer, tmp_path: Path
):
    # The old tool of Grok is the same tool with Grok's model.
    where = _open(client, tmp_path, "grok_image_gen")
    now = client.get(f"/api/{where}/pictures").json()
    assert (now["model"], now["whose"], now["works"]) == (
        "grok-subscription/grok-imagine-image-2.0",
        "creature",
        False,
    )

    # A creature without the tool shows no row.
    other = _open(client, tmp_path, "read", "reader")
    assert client.get(f"/api/{other}/pictures").json() == {"has": False}
    refused = client.put(f"/api/{other}/pictures", json={"model": None})
    assert refused.status_code == 400

    # A service of one's own that speaks Gemini's format, at its own address.
    backend = {"name": "mine", "backend_type": "openai"}
    backend["base_url"] = f"https://{GEMINI}/v1"
    client.post(f"{SETTINGS}/backends", json=backend)
    _key(client, "mine")
    model = {"provider": "house", "model": "painter-x", "format": "gemini"}
    row = client.post(f"{SETTINGS}/pictures/models", json=model).json()
    assert (row["selector"], row["format"], row["own"]) == (
        "house/painter-x",
        "gemini",
        True,
    )
    chosen = client.put(f"{SETTINGS}/pictures", json={"model": "house/painter-x"})
    assert chosen.json()["model"] == "house/painter-x"
    wrong = client.put(f"{SETTINGS}/pictures", json={"model": "nobody/x"})
    assert wrong.status_code == 400
    # A Codex service of one's own takes each format, one address and key for all.
    backend = {"name": "gate", "backend_type": "codex"}
    backend["base_url"] = f"https://{GEMINI}/v1"
    assert client.post(f"{SETTINGS}/backends", json=backend).status_code == 200
    _key(client, "gate")
    listed = client.get(f"{SETTINGS}/pictures").json()["providers"]
    formats = {one["name"]: one["formats"] for one in listed}
    assert formats["gate"] == ["codex", "openai", "gemini"]
    assert formats["house"] == ["openai", "gemini"] and "codex" not in formats
    for name, form in {"gemini-nano-banana-3": "gemini", "pen-1": ""}.items():
        model = {"provider": "gate", "model": name, "format": form}
        row = client.post(f"{SETTINGS}/pictures/models", json=model).json()
        assert (row["format"], row["own"]) == (form or "codex", True)
    painter = _open(client, tmp_path, "image_gen", "gatekeeper")
    here = {"model": "gate/gemini-nano-banana-3"}
    assert client.put(f"/api/{painter}/pictures", json=here).status_code == 200
    with client.websocket_connect(f"/ws/{painter}/chat") as ws:
        _turn(ws, talker, "draw", prompt="a gate")
    asked = services.last
    assert (asked.host, asked.path, asked.key) == (
        GEMINI,
        "gemini-nano-banana-3",
        "key-of-gate",
    )
    # A model KT knows there is asked in the other format, and as before again.
    known = {"provider": "gate", "model": "gpt-image-2.6-flare"}
    for form in ("openai", "codex"):
        client.post(f"{SETTINGS}/pictures/models", json={**known, "format": form})
        rows = client.get(f"{SETTINGS}/pictures").json()["models"]
        [row] = [one for one in rows if one["selector"] == "gate/gpt-image-2.6-flare"]
        assert (row["format"], row["own"]) == (form, False)

    # With its provider it goes, from the default too.
    gone = client.delete(f"{SETTINGS}/backends/house")
    assert gone.status_code == 200, gone.text
    told = client.get(f"{SETTINGS}/pictures").json()
    assert told["model"] == "" and "house" not in str(told["models"])


@pytest.mark.parametrize(
    ("base", "address"),
    [
        ("https://a.example/v1beta/openai/", "https://a.example/v1beta"),
        ("https://a.example/v1", "https://a.example/v1beta"),
        ("https://a.example/google/", "https://a.example/google/v1beta"),
    ],
)
def test_the_address_of_gemini(base: str, address: str):
    assert gemini.address(base, "m-1") == f"{address}/models/m-1:generateContent"


@pytest.mark.parametrize(
    ("ratio", "size", "pixels"),
    [
        ("", "", "1024x1024"),
        ("3:2", "", "1536x1024"),
        ("2:3", "1K", "1024x1536"),
        ("16:9", "4K", "3840x2160"),
        ("1:1", "4K", "2880x2880"),
        ("3:1", "1K", "1536x512"),
    ],
)
def test_the_pixels_openai_takes(ratio: str, size: str, pixels: str):
    assert images_api.pixels(ratio, size) == pixels


async def test_a_worker_draws_with_what_its_host_chose():
    """It has no key and no choice of its own; what it is told is enough."""
    asked = []

    async def host(selector: str, own_provider: str):
        asked.append((selector, own_provider))
        return {
            "last_pictures": 3,
            "selector": "far/painter-x",
            "format": "gemini",
            "backend": {
                "name": "far",
                "backend_type": "openai",
                "base_url": "https://far.example/v1",
            },
        }

    choice.follow_host(host)
    try:
        found = await choice.choice_for("", "house")
        assert (found.selector, found.form) == ("far/painter-x", "gemini")
        assert asked == [("", "house")] and choice.get_last_pictures() == 3
    finally:
        choice.follow_host(None)
    assert choice.get_last_pictures() == choice.CREATURE_DECIDES


async def test_a_worker_of_an_older_host_draws_with_what_it_has_itself():
    async def host(_selector: str, _own_provider: str):
        raise RuntimeError("unknown request get_pictures")

    save_api_key("gemini", "k")
    choice.follow_host(host)
    try:
        found = await choice.choice_for("")
        assert (found.provider, found.available) == ("gemini", True)
        named = await choice.choice_for("gemini/gemini-nano-banana-2.1")
        assert named.model == "gemini-nano-banana-2.1"
        assert choice.get_last_pictures() == choice.CREATURE_DECIDES
    finally:
        choice.follow_host(None)
