"""``video_gen``: the picture it starts from."""

import base64
import io
import tempfile
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.files.read import MAX_IMAGE_BYTES
from kohakuterrarium.builtins.tools.media.video_gen import VideoGenTool
from kohakuterrarium.llm.grok.video import GrokVideoResult
from kohakuterrarium.modules.tool.base import ToolContext


class _Client:
    def __init__(self):
        self.calls = []

    async def generate(self, args, told=None):
        self.calls.append(args)
        return GrokVideoResult(
            content=b"mp4",
            mime="video/mp4",
            model=args["model"],
            request_id="req-1",
            duration=3,
        )


def _context(tmp_path, *content):
    said = [{"role": "user", "content": list(content)}] if content else []
    agent = SimpleNamespace(session_store=None, conversation_history=said)
    return ToolContext(agent_name="a", session=None, working_dir=tmp_path, agent=agent)


def _seen(kind, path, encoded):
    """The picture as a part of what the user wrote."""
    match kind:
        case "address":
            return {"type": "image_url", "image_url": {"url": path.as_uri()}}
        case "file":
            file = {"mime": "image/png", "data_base64": encoded}
            return {"type": "file", "file": file}


@pytest.mark.parametrize(
    ("asked", "seen"),
    [
        ("{path}", None),
        ("{uri}", None),
        ("latest", "address"),
        ("latest", "file"),
        ("{temp}/deleted-upload.png", "file"),
    ],
)
async def test_a_picture_is_sent_inline_wherever_it_is(tmp_path, asked, seen):
    path = tmp_path / "reference.png"
    drawn = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(drawn, format="PNG")
    path.write_bytes(drawn.getvalue())
    encoded = base64.b64encode(drawn.getvalue()).decode("ascii")
    temp = tempfile.gettempdir()
    asked = asked.format(path=path, uri=path.as_uri(), temp=temp)
    client = _Client()
    args = {"prompt": "dance", "input_image": asked}
    content = [_seen(seen, path, encoded)] if seen else []
    context = _context(tmp_path, *content)
    result = await VideoGenTool(client=client).execute(args, context=context)
    assert result.success, result.error
    assert client.calls[0]["input_image"] == f"data:image/png;base64,{encoded}"
    assert encoded not in result.get_text_output()
    assert args["input_image"] == asked


@pytest.mark.parametrize(
    ("asked", "says"),
    [
        ("latest", "No attached image"),
        ("gone.png", "not found"),
        ("large.png", "Max: 20MB"),
    ],
)
async def test_without_a_usable_picture_nothing_is_sent(tmp_path, asked, says):
    with (tmp_path / "large.png").open("wb") as handle:
        handle.seek(MAX_IMAGE_BYTES)
        handle.write(b"x")
    client = _Client()
    result = await VideoGenTool(client=client).execute(
        {"prompt": "dance", "input_image": asked}, context=_context(tmp_path)
    )
    assert says in result.error and client.calls == []
