"""What an output module gets of each event, from a module that only writes to a full one."""

import pytest

from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.output.event import OutputEvent


class _WriteOnly(BaseOutputModule):
    def __init__(self):
        super().__init__()
        self.got = []

    async def write(self, content):
        self.got.append(("write", content))


class _Full(_WriteOnly):
    async def write_stream(self, chunk):
        self.got.append(("stream", chunk))

    async def on_processing_start(self):
        self.got.append("start")

    async def on_processing_end(self):
        self.got.append("end")

    async def on_user_input(self, text):
        self.got.append(("input", text))

    async def on_resume(self, events):
        self.got.append(("resume", events))

    def on_activity(self, kind, detail):
        self.got.append((kind, detail))

    def on_activity_with_metadata(self, kind, detail, metadata):
        self.got.append((kind, detail, metadata))

    def on_assistant_image(self, url, **kwargs):
        self.got.append((url, {k: v for k, v in kwargs.items() if v}))


HISTORY = [{"type": "text", "content": "old"}]


@pytest.mark.parametrize(
    "event, full, write_only",
    [
        ({"type": "text", "content": "hi"}, [("stream", "hi")], [("write", "hi")]),
        ({"type": "text", "content": ["no text"]}, [], []),
        ({"type": "processing_start"}, ["start"], []),
        ({"type": "processing_end"}, ["end"], []),
        ({"type": "user_input", "content": "hi"}, [("input", "hi")], []),
        (
            {"type": "resume_batch", "payload": {"events": HISTORY}},
            [("resume", HISTORY)],
            [],
        ),
        (
            {"type": "assistant_image", "payload": {"url": "u", "detail": "high"}},
            [("u", {"detail": "high"})],
            [],
        ),
        ({"type": "tool_error", "content": "boom"}, [("tool_error", "boom")], []),
        (
            {"type": "tool_done", "content": "bash", "payload": {"job_id": "j1"}},
            [("tool_done", "bash", {"job_id": "j1"})],
            [],
        ),
    ],
)
async def test_an_event_reaches_the_method_for_it(event, full, write_only):
    for output, expected in ((_Full(), full), (_WriteOnly(), write_only)):
        await output.emit(OutputEvent(**event))
        assert output.got == expected
