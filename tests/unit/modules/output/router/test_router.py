"""Which outputs get what: blocks, named outputs, observers and a router that is cut off."""

import pytest

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    BlockEndEvent,
    BlockStartEvent,
    OutputCallEvent,
    TextEvent,
)
from kohakuterrarium.testing.output import OutputRecorder


class _Spy(OutputRecorder):
    def __init__(self):
        super().__init__()
        self.images, self.resumed, self.inputs, self.typed = [], [], [], []

    async def emit(self, event):
        self.typed.append(event)
        await super().emit(event)

    def on_assistant_image(self, url, **kwargs):
        self.images.append((url, kwargs["detail"]))

    async def on_resume(self, events):
        self.resumed.append(events)

    async def on_user_input(self, text):
        self.inputs.append(text)


def _router(**kwargs):
    default, observer = _Spy(), _Spy()
    router = OutputRouter(default, **kwargs)
    router.add_secondary(observer)
    return router, default, observer


@pytest.mark.parametrize(
    "block, options, shown",
    [
        ("tool", {"suppress_tool_blocks": True}, ""),
        ("tool", {"suppress_tool_blocks": False}, "inside"),
        ("subagent", {}, ""),
        ("subagent", {"suppress_subagent_blocks": False}, "inside"),
        ("command", {}, ""),
        ("output_discord", {}, ""),
    ],
)
async def test_the_inside_of_a_block_is_hidden_from_the_user_only(
    block, options, shown
):
    router, default, observer = _router(**options)
    for event in (
        TextEvent(text="a"),
        BlockStartEvent(block_type=block),
        TextEvent(text="inside"),
        BlockEndEvent(block_type=block),
        TextEvent(text="b"),
    ):
        await router.route(event)
    assert default.stream_text == f"a{shown}b"
    assert observer.stream_text.startswith("a") and observer.stream_text.endswith("b")


async def test_a_named_output_gets_its_text_and_the_model_hears_how_it_went():
    class Failing(OutputRecorder):
        async def write(self, content):
            raise RuntimeError("send failed")

    discord = OutputRecorder()
    router, default, _ = _router(named_outputs={"discord": discord, "bad": Failing()})
    for target in ("discord", "bad", "nowhere"):
        await router.route(OutputCallEvent(target=target, content=f"to {target}"))
    assert discord.writes == ["to discord"]
    assert default.writes == ["[output_nowhere] to nowhere"]
    done = [(o.target, o.success) for o in router.completed_outputs]
    assert done == [("discord", True), ("bad", False), ("nowhere(default)", True)]
    told = router.get_output_feedback()
    assert "[discord]" in told and "send failed" in told
    assert router.get_output_feedback() is None


async def test_the_history_and_the_users_words_go_to_the_default_output():
    router, default, observer = _router()
    history = [{"type": "text", "content": "old turn"}]
    await router.emit(OutputEvent(type="resume_batch", payload={"events": history}))
    assert (default.resumed, observer.resumed) == ([history], [])
    content = [{"type": "text", "text": ""}, {"type": "image_url", "image_url": {}}]
    said = OutputEvent(
        type="user_input", content=content, payload={"request_id": "edit-1"}
    )
    await router.emit(said)
    [seen] = [e for e in observer.typed if e.type == "user_input"]
    assert (seen.content, seen.payload) == (content, {"request_id": "edit-1"})


async def test_the_state_of_the_turn_reaches_every_output():
    named = _Spy()
    router, default, observer = _router(named_outputs={"x": named})
    everyone = (default, observer, named)
    await router.start()
    await router.emit(OutputEvent(type="processing_start"))
    await router.emit(OutputEvent(type="processing_end"))
    await router.flush()
    assert [(o.processing_starts, o.processing_ends) for o in everyone] == [(1, 1)] * 3
    assert default.is_running and named.is_running
    assert default._flushed == named._flushed == 1
    await router.stop()
    assert not default.is_running and not named.is_running


async def test_an_output_that_fails_on_a_picture_does_not_keep_it_from_the_others():
    router, default, observer = _router()
    default.on_assistant_image = lambda url, **kwargs: 1 / 0
    await router.route(AssistantImageEvent(url="http://x/y.png", detail="high"))
    assert observer.images == [("http://x/y.png", "high")]


async def test_a_first_observer_hears_before_the_others_and_a_removed_one_nothing():
    router = OutputRouter(OutputRecorder())
    seen, outputs = [], {}
    for name in ("late", "gone", "early"):
        output = outputs[name] = OutputRecorder()
        output.on_activity = lambda *_, name=name: seen.append(name)
        output.on_activity_with_metadata = output.on_activity
        router.add_secondary(output, first=name == "early")
    router.remove_secondary(outputs["gone"])
    router.notify_activity("tool_start", "[bash] ls")
    assert seen == ["early", "late"]


async def test_a_revoked_router_says_nothing_until_it_is_restored():
    router, default, observer = _router()
    router.revoke()
    router.notify_activity("tool_done", "late", {"job_id": "j1"})
    await router.emit(OutputEvent(type="text", content="late text"))
    await router.emit(OutputEvent(type="trigger_fired", content="timer"))
    for output in (default, observer):
        assert output.activity_types() == [] and output.all_text == ""
    router.restore()
    router.notify_activity("tool_done", "kept")
    assert [a.detail for a in default.activities] == ["kept"]


def test_an_output_with_fixed_attributes_can_be_the_default():
    class Strict:
        __slots__ = ("a",)

    output = Strict()
    assert OutputRouter(output).default_output is output
