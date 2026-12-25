"""``image_gen``: what is sent for a new picture and for a change of one."""

import base64
import io
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from PIL import Image

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.media.image_gen import ImageGenTool
from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    file_data_url,
    recent_image_references,
)
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.llm.message import ImagePart, Message
from kohakuterrarium.llm.pictures.choice import set_picture_model
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from tests.helpers.creatures.pearl_agents import RecordedAgent
from tests.helpers.network.local_server import serving

PNG = "data:image/png;base64,iVBORw0KGgo="


class _Service:
    """A Codex endpoint of one's own, which writes down what it is asked."""

    def __init__(self):
        self.calls = []
        self.picture = PNG
        self.app = FastAPI()
        self.app.post("/images/{kind}")(self._answer)

    async def _answer(self, kind: str, request: Request):
        assert request.headers["authorization"] == "Bearer sk-1"
        self.calls.append(await request.json())
        return {"data": [{"b64_json": self.picture.partition(",")[2]}]}

    def images(self):
        """The pictures that the last request was to work from."""
        return [one["image_url"] for one in self.calls[-1].get("images", ())]


@pytest.fixture
def service():
    fake = _Service()
    with serving(fake.app) as url:
        fake.llm = SimpleNamespace(image_endpoint=(url, "sk-1"))
        yield fake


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


async def test_what_is_sent(tmp_path, service):
    data = base64.b64encode(_png(tmp_path / "a.png").read_bytes()).decode()
    messages = [_image(PNG, "tool"), Message(role="user", content="x")]
    seen = _context(tmp_path, messages, llm=service.llm)
    tool = ImageGenTool()

    async def sent(**args):
        result = await tool.execute({"prompt": "frog", **args}, seen)
        assert result.success and result.has_images()
        assert result.metadata["_image_artifact_subdir"] == "generated_images"
        return service.calls[-1]

    body = await sent(transparent_background=True)
    assert (body["prompt"], body["background"]) == ("frog", "transparent")
    # This service has no field for the shape: the words say it.
    assert "16:9" in (await sent(aspect_ratio="16:9"))["prompt"]
    await sent(referenced_image_paths=["a.png"])
    assert service.images() == [f"data:image/png;base64,{data}"]
    await sent(num_last_images_to_include=1)
    assert service.images() == [PNG]
    assert "gif" not in tool.get_parameters_schema()["properties"]
    tool.refresh_runtime_options({"model": "gpt-image-2.5", "gif": True})
    assert (await sent())["model"] == "gpt-image-2.5"
    assert "gif" in tool.get_parameters_schema()["properties"]


async def test_the_user_says_how_many_of_the_last_pictures_go_along(tmp_path, service):
    old, new = PNG, "data:image/png;base64,iVBORw0KGgoC"
    gone = "/api/sessions/s/artifacts/deleted.png"
    messages = [_image(old), _image(new, "tool"), _image(gone)]
    seen = _context(tmp_path, messages, llm=service.llm)
    tool = ImageGenTool()

    async def sent(last, **args):
        tool.refresh_runtime_options({"last_pictures": last})
        result = await tool.execute({"prompt": "frog", **args}, seen)
        assert result.success, result.error
        offered = tool.get_parameters_schema()["properties"]
        return service.images(), "num_last_images_to_include" in offered

    asks = {"num_last_images_to_include": 1}
    assert await sent(-1) == ([], True)
    # Fewer than wanted, or one whose file is gone, is no error; the creature has no say.
    assert await sent(8) == ([new, old], False)
    assert await sent(2) == ([new], False)
    assert await sent(0, **asks) == ([], False)


async def test_a_default_of_chatgpt_does_not_go_to_a_private_service(tmp_path, service):
    """The creature talks through a Codex service of its own; Settings name ChatGPT."""
    set_picture_model("codex/gpt-image-2.5-flare")
    service.llm.provider_name = "company"
    context = _context(tmp_path, llm=service.llm)
    tool = ImageGenTool()
    result = await tool.execute({"prompt": "frog"}, context)
    assert not result.success and service.calls == []
    # A model named without a provider is one of its own service.
    tool.refresh_runtime_options({"model": "gpt-image-2.5"})
    result = await tool.execute({"prompt": "frog"}, context)
    assert result.success and service.calls[-1]["model"] == "gpt-image-2.5"


def test_the_former_tool_of_grok_draws_with_groks_model():
    former = get_builtin_tool("grok_image_gen")
    assert former.tool_name == "image_gen"
    assert former.model == "grok-subscription/grok-imagine-image-2.0"
    # Listed beside the tool itself, that one counts.
    former.join(ImageGenTool())
    assert former.model == ""


async def test_images_come_from_the_folder_of_the_agents_session(
    tmp_path, monkeypatch, service
):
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
    executor = Executor()
    executor.register_tool(ImageGenTool())
    store = SimpleNamespace(path=str(own / "s.kohakutr"))

    async def edit(name):
        seen = _image(f"/api/sessions/{name}/artifacts/{name}.png")
        context = _context(tmp_path, [seen], session_store=store, llm=service.llm)
        executor._agent = context.agent
        args = {"prompt": "blue", "num_last_images_to_include": 1}
        job = await executor.submit("image_gen", args, is_direct=True)
        return await executor.wait_for(job)

    assert (await edit("s")).error is None
    mine = (own / "s.artifacts" / "s.png").read_bytes()
    assert base64.b64decode(service.images()[0].split(",", 1)[1]) == mine
    assert "could not be loaded" in (await edit("other")).error
    assert len(service.calls) == 1


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"num_last_images_to_include": 6}, "from 1 to 5"),
        ({"num_last_images_to_include": 3}, "holds only 1 image(s) (3 requested)"),
        ({"referenced_image_paths": [f"i_{n:016x}" for n in range(6)]}, "at most 5"),
        ({"referenced_image_paths": ["missing.png"]}, "not found"),
        ({"referenced_image_paths": ["words.png"]}, "not a readable image"),
        ({"gif": {}}, "not enabled"),
        ({"n": 11}, "from 1 to 10"),
        ({"prompt": " "}, "prompt is required"),
    ],
)
async def test_bad_arguments_send_nothing(tmp_path, args, message, service):
    (tmp_path / "words.png").write_text("nope")
    context = _context(tmp_path, [_image(PNG)], llm=service.llm)
    result = await ImageGenTool().execute({"prompt": "x", **args}, context)
    assert not result.success and message in result.error
    assert service.calls == []


async def test_who_asks_for_an_edit_without_an_image_learns_both_ways(
    tmp_path, service
):
    result = await ImageGenTool().execute(
        {"prompt": "frog", "num_last_images_to_include": 1},
        _context(tmp_path, llm=service.llm),
    )
    assert "To create a new image" in result.error
    assert "referenced_image_paths" in result.error and service.calls == []
    with pytest.raises(ImageInputError, match="ask the user to attach them"):
        recent_image_references([], 1)


def test_a_large_image_is_made_smaller(tmp_path):
    url = file_data_url(_png(tmp_path / "big.png", size=(4096, 1024)))
    data = base64.b64decode(url.split(",", 1)[1])
    assert max(Image.open(io.BytesIO(data)).size) == 2048


def test_the_newest_image_comes_first():
    old, new = "data:image/png;base64,AA", "data:image/png;base64,BB"
    assert recent_image_references([_image(old), _image(new, "tool")], 2) == [new, old]


async def test_a_picture_is_kept_and_its_edit_is_the_next_version(tmp_path, service):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        agent = RecordedAgent(store)
        agent.llm = service.llm
        executor = Executor()
        executor._agent = agent
        executor._working_dir = tmp_path
        executor.register_tool(ImageGenTool())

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
        service.picture = "data:image/png;base64,iVBORw0KGgoB"
        second = f"{pearl['pearl_id']}@2"
        logo = _png(tmp_path / "logo.png", (4, 4))
        told, pearls = await call(
            pearl=second, referenced_image_paths=[str(logo)], title="Fox with logo"
        )
        assert [len(p["versions"]) for p in pearls] == [4]
        assert len(service.images()) == 2
        assert "version 4" in str(told.output[0].text)
        _, pearls = await call(referenced_image_paths=[second], title="Hare")
        assert [p["title"] for p in pearls] == ["Fox with logo", "Hare"]
        assert pearls[-1]["versions"][0]["artifact"].endswith("/Hare.png")
    finally:
        store.close()
