"""An image a creature puts on the canvas: its copy, its versions and its name."""

from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.canvas import picture as mod
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.read import (
    find_version,
    list_pearls,
    version_content,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from tests.helpers.pearl_agents import RecordedAgent

IMAGE = {"action": "make", "kind": "image"}


def _context(tmp_path, agent=None, **more):
    return ToolContext(
        agent_name="test", session=None, working_dir=tmp_path, agent=agent, **more
    )


def _draw(path: Path, color: str) -> bytes:
    path.parent.mkdir(exist_ok=True)
    Image.new("RGB", (2, 2), color).save(path)
    return path.read_bytes()


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "run.kohakutr")
    yield store
    store.close()


@pytest.mark.parametrize("names", [("out.png", "out.png"), ("a b.png", "a_b.png")])
async def test_a_copy_in_the_session_is_never_written_over(tmp_path, store, names):
    context = _context(tmp_path, SimpleNamespace(session_store=store))

    async def publish(path, color=None):
        drawn = _draw(path, color) if color else path.read_bytes()
        result = await CanvasTool()._execute({**IMAGE, "path": str(path)}, context)
        (image,) = [p for p in result.output if isinstance(p, ImagePart)]
        preview = result.metadata["canvas_preview"]
        assert (preview["kind"], preview["content"]) == ("image", image.url)
        assert preview["file_path"] == str(path.resolve())
        return image.url, drawn

    left, right = tmp_path / "left" / names[0], tmp_path / "right" / names[1]
    published = [
        await publish(left, "red"),
        await publish(right, "blue"),
        await publish(left, "green"),
    ]
    assert len({url for url, _ in published}) == 3
    assert (await publish(left))[0] == published[-1][0]
    for url, drawn in published:
        copy = store.artifacts_dir / unquote(url.split("/artifacts/", 1)[1])
        assert copy.read_bytes() == drawn


async def test_each_new_picture_of_a_path_is_a_version(tmp_path, store):
    agent = RecordedAgent(store)
    context, tool, path = _context(tmp_path, agent), CanvasTool(), tmp_path / "out.png"

    async def after(color, **args):
        drawn = _draw(path, color)
        result = await tool._execute({**args, "path": "out.png"}, context)
        assert result.error is None
        await agent.recorder.drain()
        (pearl,) = list_pearls(store, "alice")
        newest = pearl["versions"][-1]
        _, found = find_version(store, "alice", pearl["pearl_id"], newest["version_id"])
        assert version_content(store, found) == drawn
        return newest["number"], newest["title"]

    assert await after("red", **IMAGE, title="Poster") == (1, "Poster")
    assert await after("red", **IMAGE) == (1, "Poster")
    (pearl,) = list_pearls(store, "alice")
    edit = {"action": "edit", "pearl": pearl["pearl_id"]}
    assert await after("blue", **edit) == (2, "Poster")
    assert await after("green", **IMAGE) == (3, "Poster")
    assert await after("black", **edit, title="Night") == (4, "Night")


@pytest.mark.parametrize(
    ("path", "says"),
    [
        (None, "path"),
        ("gone.png", "not found"),
        (".", ""),
        ("notes.txt", "Unsupported"),
        ("bad.png", "not a valid image"),
        ("disguised.png", "unsupported"),
        ("big.png", "large"),
        ("../outside.png", "Access denied"),
    ],
)
async def test_what_is_no_image_for_the_canvas(tmp_path, monkeypatch, path, says):
    folder = tmp_path / "work"
    _draw(folder / "big.png", "red")
    _draw(tmp_path / "outside.png", "red")
    (folder / "notes.txt").write_text("hello")
    (folder / "bad.png").write_bytes(b"no image")
    Image.new("RGB", (2, 2), "red").save(folder / "disguised.png", "TIFF")
    if path == "big.png":
        monkeypatch.setattr(mod, "MAX_IMAGE_BYTES", 1)
    guard = PathBoundaryGuard(cwd=folder, mode="block")
    context = _context(folder, path_guard=guard)
    given = {"path": path} if path else {}
    result = await CanvasTool()._execute({**IMAGE, **given}, context)
    assert result.error and says in result.error
    assert result.metadata.get("canvas_preview") is None


class _Full:
    def write_artifact(self, _filename, _data):
        raise RuntimeError("disk full")


@pytest.mark.parametrize("agent", [None, SimpleNamespace(session_store=_Full())])
async def test_without_a_copy_the_file_itself_is_shown(tmp_path, agent):
    path = tmp_path / "x.png"
    _draw(path, "red")
    result = await CanvasTool()._execute(
        {**IMAGE, "path": "x.png"}, _context(tmp_path, agent)
    )
    assert result.metadata["canvas_preview"]["content"] == path.resolve().as_uri()
