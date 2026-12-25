"""``image_gen``: what is sent for a new picture and for a change of one."""

import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.media.grok_image_gen import GrokImageGenTool
from kohakuterrarium.builtins.tools.media.image_gen import ImageGenTool, _client_for
from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    file_data_url,
    recent_image_references,
)
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.llm.message import ImagePart, Message
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from tests.helpers.creatures.pearl_agents import RecordedAgent

PNG = "data:image/png;base64,iVBORw0KGgo="


class _Client:
    base_url = "https://images.example/v1"

    def __init__(self):
        self.calls = []
        self.picture = PNG

    async def generate(self, prompt, told=None, **options):
        self.calls.append((prompt, None, options))
        return [ImagePart(url=self.picture)]

    async def edit(self, prompt, images, told=None, **options):
        self.calls.append((prompt, images, options))
        return [ImagePart(url=self.picture)]


def _image(url, role="user"):
    call = {"tool_call_id": "t"} if role == "tool" else {}
    return Message(role=role, content=[ImagePart(url=url)], **call)


def _context(tmp_path, messages=(), **agent):
    conversation = SimpleNamespace(get_messages=lambda: list(messages))
    controller = SimpleNamespace(conversation=conversation)
    agent = SimpleNamespace(controller=controller, **agent)
    return ToolContext(agent_name="a", session=None, working_dir=tmp_path, agent=agent)


def _png(path, size=(8, 8)):
    Image.new("RGB", size, (200, 30, 30)).save(path)
    return path


async def test_what_is_sent(tmp_path):
    data = base64.b64encode(_png(tmp_path / "a.png").read_bytes()).decode()
    seen = _context(tmp_path, [_image(PNG, "tool"), Message(role="user", content="x")])
    client = _Client()
    tool = ImageGenTool(client=client)

    async def sent(**args):
        result = await tool.execute({"prompt": "frog", **args}, seen)
        assert result.success and result.has_images()
        assert result.metadata["_image_artifact_subdir"] == "generated_images"
        return client.calls[-1]

    options = {"model": tool.model, "transparent_background": True, "gif": None}
    assert await sent(transparent_background=True) == ("frog", None, options)
    _, images, _ = await sent(referenced_image_paths=["a.png"])
    assert images == [f"data:image/png;base64,{data}"]
    assert (await sent(num_last_images_to_include=1))[1] == [PNG]
    assert "gif" not in tool.get_parameters_schema()["properties"]
    tool.refresh_runtime_options({"model": "gpt-image-2.5", "gif": True})
    assert (await sent())[2]["model"] == "gpt-image-2.5"
    assert "gif" in tool.get_parameters_schema()["properties"]


async def test_images_come_from_the_folder_of_the_agents_session(tmp_path, monkeypatch):
    """A user's session is outside the shared folder, which may use its names."""
    own, shared = tmp_path / "users/1/sessions", tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(shared))
    for folder, names, color in (
        (own, ("s",), (200, 0, 0)),
        (shared, ("s", "other"), (0, 0, 200)),
    ):
        for name in names:
            (folder / f"{name}.artifacts").mkdir(parents=True)
            image = Image.new("RGB", (4, 4), color)
            image.save(folder / f"{name}.artifacts" / f"{name}.png")
    client, executor = _Client(), Executor()
    executor.register_tool(ImageGenTool(client=client))
    store = SimpleNamespace(path=str(own / "s.kohakutr"))

    async def edit(name):
        seen = _image(f"/api/sessions/{name}/artifacts/{name}.png")
        executor._agent = _context(tmp_path, [seen], session_store=store).agent
        args = {"prompt": "blue", "num_last_images_to_include": 1}
        job = await executor.submit("image_gen", args, is_direct=True)
        return await executor.wait_for(job)

    assert (await edit("s")).error is None
    mine = (own / "s.artifacts" / "s.png").read_bytes()
    assert base64.b64decode(client.calls[0][1][0].split(",", 1)[1]) == mine
    assert "could not be loaded" in (await edit("other")).error
    assert len(client.calls) == 1


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"num_last_images_to_include": 6}, "from 1 to 5"),
        ({"num_last_images_to_include": 3}, "holds only 1 image(s) (3 requested)"),
        ({"referenced_image_paths": [f"i_{n:016x}" for n in range(6)]}, "at most 5"),
        ({"referenced_image_paths": ["missing.png"]}, "not found"),
        ({"referenced_image_paths": ["words.png"]}, "not a readable image"),
        ({"gif": {}}, "not enabled"),
    ],
)
async def test_bad_arguments_send_nothing(tmp_path, args, message):
    (tmp_path / "words.png").write_text("nope")
    client = _Client()
    context = _context(tmp_path, [_image(PNG)])
    result = await ImageGenTool(client=client).execute({"prompt": "x", **args}, context)
    assert not result.success and message in result.error
    assert client.calls == []


async def test_who_asks_for_an_edit_without_an_image_learns_both_ways(tmp_path):
    client = _Client()
    result = await ImageGenTool(client=client).execute(
        {"prompt": "frog", "num_last_images_to_include": 1}, _context(tmp_path)
    )
    assert "To create a new image" in result.error
    assert "referenced_image_paths" in result.error and client.calls == []
    with pytest.raises(ImageInputError, match="ask the user to attach them"):
        recent_image_references([], 1)


def test_a_large_image_is_made_smaller(tmp_path):
    url = file_data_url(_png(tmp_path / "big.png", size=(4096, 1024)))
    data = base64.b64decode(url.split(",", 1)[1])
    assert max(Image.open(io.BytesIO(data)).size) == 2048


def test_the_newest_image_comes_first():
    old, new = "data:image/png;base64,AA", "data:image/png;base64,BB"
    assert recent_image_references([_image(old), _image(new, "tool")], 2) == [new, old]


@pytest.mark.parametrize(
    ("llm", "address", "key"),
    [
        (
            SimpleNamespace(image_endpoint=("https://corp.example/codex", "sk-1")),
            "https://corp.example/codex",
            "sk-1",
        ),
        (object(), "https://chatgpt.com/backend-api/codex", None),
    ],
)
def test_who_draws_follows_the_model_of_the_creature(tmp_path, llm, address, key):
    client = _client_for(_context(tmp_path, llm=llm))
    assert (client.base_url, client.api_key) == (address, key)


async def test_the_model_of_grok_is_named_in_the_call():
    given = []

    async def generate(args, told=None):
        given.append(args)
        return [ImagePart(url="data:image/jpeg;base64,abc")]

    tool = GrokImageGenTool(client=SimpleNamespace(generate=generate))
    result = await tool.execute({"prompt": "cat"})
    assert given[0]["model"] == "grok-imagine-image-2.0" and result.has_images()
    assert result.metadata["_image_artifact_subdir"] == "generated_images"


async def test_a_picture_is_kept_and_its_edit_is_the_next_version(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        agent = RecordedAgent(store)
        executor = Executor()
        executor._agent = agent
        executor._working_dir = tmp_path
        client = _Client()
        executor.register_tool(ImageGenTool(client=client))

        async def call(**args):
            job = await executor.submit(
                "image_gen", {"prompt": "a fox", **args}, is_direct=True
            )
            result = await executor.wait_for(job)
            assert result.error is None
            assert not [key for key in result.metadata if key.startswith("_made")]
            await agent.recorder.drain()
            return result, list_pearls(store, "alice")

        result, (pearl,) = await call()
        made = result.metadata["artifacts"][0]["relative_path"]
        assert pearl["versions"][0]["artifact"] == made
        assert pearl["title"] == "a fox"
        local = _png(tmp_path / "fox.png")
        context = ToolContext(
            agent_name="a", session=None, working_dir=tmp_path, agent=agent
        )
        edit = {"action": "edit", "pearl": pearl["pearl_id"], "version": 1}
        assert (
            await CanvasTool()._execute({**edit, "path": "fox.png"}, context)
        ).success
        _, pearls = await call(referenced_image_paths=[str(local)])
        assert [len(p["versions"]) for p in pearls] == [3]
        # The logo is put on a version, which it takes by its id.
        client.picture = "data:image/png;base64,iVBORw0KGgoB"
        second = f"{pearl['pearl_id']}@2"
        logo = _png(tmp_path / "logo.png", (4, 4))
        told, pearls = await call(
            pearl=second, referenced_image_paths=[str(logo)], title="Fox with logo"
        )
        assert [len(p["versions"]) for p in pearls] == [4]
        assert len(client.calls[-1][1]) == 2
        assert "version 4" in str(told.output[0].text)
        _, pearls = await call(referenced_image_paths=[second], title="Hare")
        assert [p["title"] for p in pearls] == ["Fox with logo", "Hare"]
        assert pearls[-1]["versions"][0]["artifact"].endswith("/Hare.png")
    finally:
        store.close()
