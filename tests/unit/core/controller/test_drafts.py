"""Unit tests for :mod:`kohakuterrarium.core.controller.drafts`."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.controller.controller import Controller, ControllerConfig
from kohakuterrarium.core.controller.drafts import CallReports
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.stream import tool_progress
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


@pytest.fixture
def registry():
    registry = Registry()
    registry.register_tool(CanvasTool())
    return registry


class Page:
    """A client: applies the frames it gets like the web page does."""

    def __init__(self, router: OutputRouter) -> None:
        self.agent = SimpleNamespace(_turn_index=1, _branch_id=1, output_router=router)
        self.queue: asyncio.Queue = asyncio.Queue()
        self.output = StreamOutput("w", self.queue, agent=self.agent)
        router.add_secondary(self.output)
        self.text, self.part, self.parts, self.frames = "", None, 0, []

    def read(self) -> str:
        while not self.queue.empty():
            frame = self.queue.get_nowait()
            if frame["type"] != "tool_args_progress":
                continue
            self.frames.append(frame)
            if (draft := frame.get("draft")) is None:
                continue
            self.parts += 1
            if draft["part"] == 0 or draft.get("whole"):
                self.text = ""
            else:
                assert draft["part"] == self.part + 1
            self.text, self.part = self.text + draft["text"], draft["part"]
        return self.text


def _args(text, **more):
    return json.dumps({"action": "make", "kind": "page", "content": text, **more})


async def test_parts_add_up_and_a_late_viewer_gets_the_whole(registry):
    router = OutputRouter(SimpleNamespace(emit=None))
    router.default_output = StreamOutput("x", asyncio.Queue())
    page, reports = Page(router), CallReports(router, registry)
    assert reports.wants_text("canvas") and not reports.wants_text("nothing")

    async def report(raw, index=0):
        said = {"index": index, "name": "canvas", "chars": len(raw)}
        await reports.report({**said, "arguments": raw})

    whole = _args("<h1>one</h1>\n<p>two</p>", title="Plan")
    await report('{"action": "ma')
    assert page.read() == "" and "draft" not in page.frames[-1]
    for end in range(30, len(whole), 7):
        await report(whole[:end])
    late = Page(router)
    late.output.put_open_draft()
    assert late.read() == page.read() and late.text
    await report(whole)
    assert late.read() == page.read() == "<h1>one</h1>\n<p>two</p>"
    draft = page.frames[-1]["draft"]
    assert (draft["kind"], draft["title"], draft["pearl"]) == ("page", "Plan", "")
    assert page.frames[-1]["turn_index"] == 1 and "arguments" not in page.frames[-1]

    # Another call, and a request that starts again, begin with a new text.
    await report(_args("# other"), index=1)
    assert late.read() == page.read() == "# other"
    await report(_args("again"), index=1)
    assert page.read() == "again"
    reports.finish()
    nobody = Page(router)
    nobody.output.put_open_draft()
    assert nobody.queue.empty()


async def test_a_call_without_text_shows_its_size_only(registry):
    router = OutputRouter(StreamOutput("x", asyncio.Queue()))
    page = Page(router)
    edits = '{"action": "edit", "pearl": "p", "edits": [{"find": "a"'
    for name, raw in (("canvas", edits), ("canvas", '{"path": "a.html"')):
        await CallReports(router, registry).report(
            {"index": 0, "name": name, "chars": len(raw), "arguments": raw}
        )
    page.read()
    assert [("draft" in f, f["chars"]) for f in page.frames] == [
        (False, len(edits)),
        (False, 17),
    ]
    assert BaseTool.draft(CanvasTool(), {"content": "x"}) is None
    silent = CallReports(None, registry)
    assert not silent.wants_text("canvas")
    await silent.report({"index": 0, "name": "canvas", "chars": 1})
    silent.finish()


@pytest.mark.parametrize("tool_format", ["bracket", "xml"])
async def test_a_call_in_the_text_is_shown_while_it_is_written(
    registry, monkeypatch, tool_format
):
    monkeypatch.setattr(tool_progress, "REPORT_TEXT_SECONDS", 0)
    body = "<h1>Plan</h1>\n" + "<p>line</p>\n" * 30
    call = {
        "bracket": f"[/canvas]\n@@kind=page\n@@title=Plan\n{body}[canvas/]",
        "xml": f'<canvas kind="page" title="Plan">{body}</canvas>',
    }[tool_format]
    llm = ScriptedLLM([ScriptEntry(response=f"Here:\n{call}\nthen <b>[/b] text")])
    config = ControllerConfig(tool_format=tool_format)
    controller = Controller(llm, config, registry=registry)
    router = OutputRouter(StreamOutput("x", asyncio.Queue()))
    controller.output_router = router
    page, calls = Page(router), []
    async for event in controller._run_text_completion(
        [{"role": "user", "content": "q"}]
    ):
        if type(event).__name__ == "ToolCallEvent":
            calls.append(event)
            assert router.open_draft is None
    assert page.read() and body.strip().startswith(page.text)
    assert len(page.text) > len(body) - 40 and page.parts > 10
    draft = page.frames[-1]["draft"]
    assert (draft["kind"], draft["title"]) == ("page", "Plan")
    assert [event.args["content"] for event in calls] == [body.strip()]
    # The words after the call are no part of it.
    assert len({frame["index"] for frame in page.frames}) == 1


async def test_a_call_that_writes_a_file_tells_the_file_and_its_lines():
    registry = Registry()
    registry.register_tool(WriteTool())
    router = OutputRouter(StreamOutput("x", asyncio.Queue()))
    page, reports = Page(router), CallReports(router, registry)
    assert reports.wants_text("write")
    raw = json.dumps({"path": "tools/a.py", "content": "one\ntwo\nthree"})
    said = {"index": 0, "name": "write", "chars": len(raw)}
    await reports.report({**said, "arguments": raw[: raw.index("three")]})
    page.read()
    assert (page.frames[-1]["file"], page.frames[-1]["lines"]) == ("tools/a.py", 3)
    assert "arguments" not in page.frames[-1] and "draft" not in page.frames[-1]
