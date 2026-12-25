"""Unit tests for :mod:`kohakuterrarium.builtins.tools.canvas.picture`.

A local image path becomes an ``ImagePart`` plus ``canvas_preview.kind ==
"image"``, the metadata the page's canvas keys on.
"""

from pathlib import Path
from urllib.parse import unquote

import pytest
from PIL import Image

from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.session.pearls.read import (
    find_version,
    list_pearls,
    version_content,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.builtins.tools.canvas import picture as mod
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.modules.tool.base import ToolContext
from tests.helpers.pearl_agents import RecordedAgent

IMAGE = {"action": "make", "kind": "image"}


class _Store:
    def __init__(self, tmp: Path) -> None:
        self.path = tmp / "run.kohakutr"
        self.session_id = "run"
        self.dir = tmp / "run.artifacts"
        self.dir.mkdir()
        self.written: list[tuple[str, bytes]] = []

    def write_artifact(self, filename: str, data: bytes) -> Path:
        self.written.append((filename, data))
        dest = self.dir / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest


class _Agent:
    def __init__(self, store: _Store | None = None) -> None:
        self.session_store = store


class _Guard:
    def __init__(self, message: str) -> None:
        self.message = message

    def check(self, path: str) -> str:
        return self.message


def _ctx(tmp_path: Path, *, agent=None, path_guard=None) -> ToolContext:
    return ToolContext(
        agent_name="test",
        session=None,
        working_dir=tmp_path,
        agent=agent,
        path_guard=path_guard,
    )


def _png(path: Path) -> Path:
    Image.new("RGB", (2, 2), (220, 40, 40)).save(path, "PNG")
    return path


def _image_part(result) -> ImagePart:
    parts = result.output
    assert isinstance(parts, list)
    images = [p for p in parts if isinstance(p, ImagePart)]
    assert images, f"expected an ImagePart, got {parts!r}"
    return images[0]


class TestCanvasImagePromotes:
    @pytest.mark.parametrize("names", [("out.png", "out.png"), ("a b.png", "a_b.png")])
    async def test_publications_preserve_prior_bytes(self, tmp_path, names):
        store = SessionStore(str(tmp_path / "run.kohakutr"))
        try:
            paths = []
            for folder, name, color in zip(("left", "right"), names, ("red", "blue")):
                directory = tmp_path / folder
                directory.mkdir()
                path = directory / name
                Image.new("RGB", (2, 2), color).save(path)
                paths.append(path)
            ctx = _ctx(tmp_path, agent=_Agent(store))
            first = await CanvasTool()._execute({**IMAGE, "path": str(paths[0])}, ctx)
            second = await CanvasTool()._execute({**IMAGE, "path": str(paths[1])}, ctx)
            first_url = _image_part(first).url
            second_url = _image_part(second).url
            assert first_url != second_url
            for url, source in ((first_url, paths[0]), (second_url, paths[1])):
                relative = unquote(url.split("/artifacts/", 1)[1])
                assert (
                    store.artifacts_dir / relative
                ).read_bytes() == source.read_bytes()

            original = paths[0].read_bytes()
            Image.new("RGB", (2, 2), "green").save(paths[0])
            updated = await CanvasTool()._execute({**IMAGE, "path": str(paths[0])}, ctx)
            repeated = await CanvasTool()._execute(
                {**IMAGE, "path": str(paths[0])}, ctx
            )
            assert _image_part(updated).url != first_url
            assert _image_part(repeated).url == _image_part(updated).url
            relative = unquote(first_url.split("/artifacts/", 1)[1])
            assert (store.artifacts_dir / relative).read_bytes() == original
        finally:
            store.close()

    async def test_every_new_content_of_a_path_is_a_version(self, tmp_path):
        store = SessionStore(tmp_path / "run.kohakutr")
        try:
            agent = RecordedAgent(store)
            ctx = _ctx(tmp_path, agent=agent)
            for color in ("red", "red", "blue"):
                Image.new("RGB", (2, 2), color).save(tmp_path / "chart.png")
                result = await CanvasTool()._execute(
                    {**IMAGE, "path": "chart.png"}, ctx
                )
                assert result.error is None
            await agent.recorder.drain()
            (pearl,) = list_pearls(store, "alice")
            assert pearl["kind"] == "image" and pearl["title"] == "chart.png"
            assert [v["number"] for v in pearl["versions"]] == [1, 2]
            _, latest = find_version(
                store,
                "alice",
                pearl["pearl_id"],
                pearl["versions"][-1]["version_id"],
            )
            assert (
                version_content(store, latest) == (tmp_path / "chart.png").read_bytes()
            )
        finally:
            store.close()

    async def test_an_image_keeps_its_name_until_it_gets_another(self, tmp_path):
        store = SessionStore(tmp_path / "run.kohakutr")
        try:
            agent = RecordedAgent(store)
            ctx, tool = _ctx(tmp_path, agent=agent), CanvasTool()

            async def name_after(color, **args):
                Image.new("RGB", (2, 2), color).save(tmp_path / "out.png")
                result = await tool._execute({**args, "path": "out.png"}, ctx)
                assert result.error is None
                await agent.recorder.drain()
                (pearl,) = list_pearls(store, "alice")
                return pearl["pearl_id"], pearl["versions"][-1]["title"]

            pearl, name = await name_after("red", **IMAGE, title="Poster")
            assert name == "Poster"
            edit = {"action": "edit", "pearl": pearl}
            assert await name_after("blue", **edit) == (pearl, "Poster")
            assert await name_after("green", **IMAGE) == (pearl, "Poster")
            assert await name_after("black", **edit, title="Night") == (pearl, "Night")
        finally:
            store.close()

    async def test_rejects_unsupported_decoded_format(self, tmp_path):
        path = tmp_path / "disguised.png"
        Image.new("RGB", (2, 2), "red").save(path, "TIFF")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(path)}, _ctx(tmp_path)
        )
        assert result.error
        assert "unsupported" in result.error
        assert result.metadata.get("canvas_preview") is None

    async def test_missing_path_errors(self, tmp_path):
        result = await CanvasTool()._execute(dict(IMAGE), _ctx(tmp_path))
        assert result.error
        assert result.metadata.get("canvas_preview") is None

    async def test_missing_file_errors(self, tmp_path):
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(tmp_path / "gone.png")}, _ctx(tmp_path)
        )
        assert result.error
        assert "not found" in result.error.lower()
        assert result.metadata.get("canvas_preview") is None

    async def test_directory_errors(self, tmp_path):
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(tmp_path)}, _ctx(tmp_path)
        )
        assert result.error
        assert result.metadata.get("canvas_preview") is None

    async def test_non_image_errors(self, tmp_path):
        txt = tmp_path / "notes.txt"
        txt.write_text("hello")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(txt)}, _ctx(tmp_path)
        )
        assert result.error
        assert result.metadata.get("canvas_preview") is None

    async def test_corrupt_png_errors(self, tmp_path):
        bad = tmp_path / "bad.png"
        bad.write_bytes(b"not an image")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(bad)}, _ctx(tmp_path)
        )
        assert result.error
        assert result.metadata.get("canvas_preview") is None

    async def test_path_guard_blocks(self, tmp_path):
        png = _png(tmp_path / "secret.png")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(png)},
            _ctx(tmp_path, path_guard=_Guard("blocked by policy")),
        )
        assert result.error == "blocked by policy"
        assert result.metadata.get("canvas_preview") is None

    async def test_promotes_without_session_store(self, tmp_path):
        png = _png(tmp_path / "out.png")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(png)}, _ctx(tmp_path)
        )
        assert result.success
        preview = result.metadata["canvas_preview"]
        resolved = png.resolve()
        assert preview["kind"] == "image"
        assert preview["file_path"] == str(resolved)
        assert preview["lang"] == "png"
        assert preview["content"] == resolved.as_uri()
        assert preview["truncated"] is False
        image = _image_part(result)
        assert image.url == resolved.as_uri()
        assert image.source_type == "file"
        assert image.source_name == "out.png"

    async def test_copies_into_session_artifacts(self, tmp_path):
        png = _png(tmp_path / "shot.png")
        store = _Store(tmp_path)
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(png)},
            _ctx(tmp_path, agent=_Agent(store)),
        )
        assert result.success
        assert store.written
        rel, data = store.written[0]
        assert rel.startswith("canvas_images/")
        assert data == png.read_bytes()
        preview = result.metadata["canvas_preview"]
        assert preview["kind"] == "image"
        assert preview["file_path"] == str(png.resolve())
        assert preview["content"].startswith("/api/sessions/")
        assert "artifacts/" in preview["content"]
        image = _image_part(result)
        assert image.url == preview["content"]

    async def test_artifact_write_failure_falls_back_to_file_uri(self, tmp_path):
        class _BadStore:
            def write_artifact(self, filename: str, data: bytes) -> Path:
                raise RuntimeError("disk full")

        png = _png(tmp_path / "x.png")
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(png)},
            _ctx(tmp_path, agent=_Agent(_BadStore())),
        )
        assert result.success
        assert result.metadata["canvas_preview"]["content"] == png.resolve().as_uri()

    async def test_too_large_errors(self, tmp_path, monkeypatch):
        png = _png(tmp_path / "big.png")
        monkeypatch.setattr(mod, "MAX_IMAGE_BYTES", 1)
        result = await CanvasTool()._execute(
            {**IMAGE, "path": str(png)}, _ctx(tmp_path)
        )
        assert result.error
        assert "large" in result.error.lower()
        assert result.metadata.get("canvas_preview") is None


class TestSvg:
    LOGO = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
        '<circle cx="20" cy="20" r="18" fill="#803010"/></svg>'
    )

    async def test_drawn_edited_and_named_as_a_pearl(self, tmp_path):
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = RecordedAgent(store)
            ctx = _ctx(tmp_path, agent=agent)
            tool = CanvasTool()
            made = await tool._execute(
                {**IMAGE, "title": "Hill logo", "content": self.LOGO}, ctx
            )
            assert made.error is None
            # What the model sees is drawn: no provider takes an SVG.
            assert _image_part(made).url.startswith("data:image/png;base64,")
            await agent.recorder.drain()
            [pearl] = list_pearls(store, "alice")
            change = {"find": "#803010", "replace": "#104020"}
            edit = {"action": "edit", "pearl": pearl["pearl_id"], "version": 1}
            assert (await tool._execute({**edit, "edits": [change]}, ctx)).success
            await agent.recorder.drain()
            [pearl] = list_pearls(store, "alice")
            first, second = pearl["versions"]
            assert first["media_type"] == second["media_type"] == "image/svg+xml"
            text = (store.artifacts_dir / second["artifact"]).read_text("utf-8")
            assert text == self.LOGO.replace("#803010", "#104020")
        finally:
            store.close()

    async def test_a_picture_of_the_folder_is_put_inside(self, tmp_path):
        Image.new("RGB", (4, 4), "red").save(tmp_path / "leaf.png")
        svg = self.LOGO.replace("</svg>", '<image href="leaf.png"/></svg>')
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = RecordedAgent(store)
            ctx = _ctx(tmp_path, agent=agent)
            result = await CanvasTool()._execute(
                {**IMAGE, "title": "Logo", "content": svg}, ctx
            )
            assert result.success
            await agent.recorder.drain()
            [pearl] = list_pearls(store, "alice")
            kept = store.artifacts_dir / pearl["versions"][0]["artifact"]
            assert 'href="data:image/png;base64,' in kept.read_text("utf-8")
        finally:
            store.close()

    @pytest.mark.parametrize("content", ["<svg", "<html></html>", "no picture"])
    async def test_what_is_no_svg_is_said_and_not_kept(self, tmp_path, content):
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = RecordedAgent(store)
            ctx = _ctx(tmp_path, agent=agent)
            result = await CanvasTool()._execute(
                {**IMAGE, "title": "Logo", "content": content}, ctx
            )
            assert "SVG" in result.error
            await agent.recorder.drain()
            assert list_pearls(store, "alice") == []
        finally:
            store.close()
