"""``ask_user`` and ``show_card``: who may answer, and what comes of no answer."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.builtins.tools.ask_user import AskUserTool
from kohakuterrarium.builtins.tools.show_card import ShowCardTool
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.output import OutputRecorder

ASK = (AskUserTool, {"question": "Which?"})
GO = {"id": "go", "label": "Go", "style": "primary"}
LINK = {"id": "doc", "label": "Docs", "style": "link", "url": "http://x"}


async def _call(tool, args, router):
    agent = router and SimpleNamespace(output_router=router)
    context = ToolContext(
        agent_name="t", session=None, working_dir=Path("."), agent=agent
    )
    return await asyncio.wait_for(tool().execute(args, context=context), timeout=5)


def _card(*actions, **more):
    return ShowCardTool, {"title": "Ready?", "actions": list(actions), **more}


@pytest.mark.parametrize(
    ("call", "reply", "output"),
    [
        (ASK, {"values": {"text": "the second"}}, "the second"),
        (ASK, {"values": {"text": ""}}, "(no response)"),
        (_card(GO), {"action_id": "go"}, "action: go"),
        (_card(LINK, GO), {"action_id": "go"}, "action: go"),
    ],
)
async def test_the_answer_of_the_user_is_the_result(call, reply, output):
    class Person(OutputRecorder):
        async def emit(self, event):
            answer = UIReply(event.id, **{"action_id": "", "values": {}, **reply})
            asyncio.get_running_loop().call_soon(router.submit_reply, answer)

    router = OutputRouter(Person())
    assert (await _call(*call, router)).output == output


@pytest.mark.parametrize(
    ("call", "output"),
    [
        ((AskUserTool, {**ASK[1], "timeout_s": 0.02}), "(no response within timeout)"),
        (_card(GO, timeout_s=0.02), "card timed out without reply"),
        (_card(), "card displayed"),
        (_card(LINK), "card displayed"),
    ],
)
async def test_no_answer_ends_the_call_too(call, output):
    recorder = OutputRecorder()
    result = await _call(*call, OutputRouter(recorder))
    assert result.output == output and result.success
    assert len(recorder.events) == 1


@pytest.mark.parametrize("call", [ASK, _card(GO)])
async def test_a_session_that_records_is_nobody_to_ask(tmp_path, call):
    router = OutputRouter(NoneOutput())
    store = SessionStore(tmp_path / "run.kohakutr")
    try:
        router.add_secondary(SessionOutput("t", store, None))
        result = await _call(*call, router)
        assert "responder" in result.output and result.success
    finally:
        store.close()


async def test_a_call_without_its_words_or_without_a_window():
    for tool in (AskUserTool, ShowCardTool):
        assert (await _call(tool, {}, OutputRouter(OutputRecorder()))).error
    result = await _call(ShowCardTool, {"title": "Hi", "body": "b"}, None)
    assert "Hi" in result.get_text_output()
