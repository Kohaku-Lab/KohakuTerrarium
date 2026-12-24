"""``llm/codex/format.py``: KT messages as input items of the Responses API."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import MediaReferenceError
from kohakuterrarium.llm.codex.format import (
    fix_tool_call_pairing,
    maybe_capture_stream_rate_limit,
    to_responses_input,
)
from kohakuterrarium.llm.codex.rate_limits import UsageSnapshot, parse_rate_limit_event
from kohakuterrarium.llm.media import artifacts as artifact_resolve

URL = "https://x/i.png"
IMAGE = {"type": "image_url", "image_url": {"url": URL}}
SENT_IMAGE = {"type": "input_image", "image_url": URL}


def text(words):
    return {"type": "text", "text": words}


def asked(*parts):
    parts = [
        {"type": "input_text", "text": part} if isinstance(part, str) else part
        for part in parts
    ]
    return {"role": "user", "content": parts}


def said(words):
    return {"role": "assistant", "content": [{"type": "output_text", "text": words}]}


def thought(words):
    content = [{"type": "reasoning_text", "text": words}]
    return {"type": "reasoning", "summary": [], "content": content}


def call(name):
    return {
        "type": "function_call",
        "call_id": name,
        "name": f"tool-{name}",
        "arguments": '{"a": 1}',
    }


def output(name, result="ok"):
    return {"type": "function_call_output", "call_id": name, "output": result}


def user(content):
    return {"role": "user", "content": content}


def tool(content):
    return {"role": "tool", "tool_call_id": "c1", "content": content}


def assistant(content, *names, **fields):
    calls = [
        {"id": name, "function": {"name": f"tool-{name}", "arguments": '{"a": 1}'}}
        for name in names
    ]
    message = {"role": "assistant", "content": content, **fields}
    return {**message, "tool_calls": calls} if calls else message


@pytest.mark.parametrize(
    ("message", "items"),
    [
        (user("hello"), [asked("hello")]),
        (user([]), []),
        (user(42), []),
        (user([text("look"), IMAGE]), [asked("look", SENT_IMAGE)]),
        (
            user(["raw", {"type": "image_url", "image_url": URL}, text("t")]),
            [asked(SENT_IMAGE, "t")],
        ),
        (user([text("t"), {"type": "image_url", "image_url": {}}]), [asked("t")]),
        (assistant("answer"), [said("answer")]),
        (assistant("", "c1"), [call("c1")]),
        (assistant("I look", "c1", "c2"), [said("I look"), call("c1"), call("c2")]),
        (assistant([IMAGE]), [said("[assistant multimodal content: 1 image(s)]")]),
        (tool("result"), [output("c1", "result")]),
        (tool([text("just text")]), [output("c1", "just text")]),
        (
            tool([text("see"), IMAGE]),
            [output("c1", [{"type": "input_text", "text": "see"}, SENT_IMAGE])],
        ),
    ],
)
def test_a_message_becomes_these_items(message, items):
    before = deepcopy(message)
    assert to_responses_input([message]) == items
    assert message == before


@pytest.mark.parametrize(
    ("words", "takes", "sent"),
    [
        ("On it.\n\nDone.", True, [("commentary", "On it."), ("final", "Done.")]),
        ("On it.\n\nDone.", False, [(None, "On it.\n\nDone.")]),
        # Changed since: the lengths no longer say where a message ends.
        ("On it.\n\nDone, all.", True, [("final", "On it.\n\nDone, all.")]),
        ("Done.", True, [("final", "Done.")]),
        ("On it now. Done.", True, [("final", "On it now. Done.")]),
    ],
)
def test_an_answer_is_parted_only_where_its_messages_end(words, takes, sent):
    marks = [{"phase": "commentary", "chars": 6}, {"phase": "final", "chars": 5}]
    message = assistant(words, _kt_message_phases=marks)
    items = to_responses_input([message], phases=takes)
    assert [(i.get("phase"), i["content"][0]["text"]) for i in items] == sent


THINKING = {"reasoning_content": "Think", "reasoning_summary": "Summary"}


@pytest.mark.parametrize(
    ("model", "replay", "message", "items"),
    [
        ("", None, assistant("Done", **THINKING), [said("Done")]),
        ("gpt-6-astra", None, assistant("Done", **THINKING), [said("Done")]),
        ("not-deepseek-flash", None, assistant("Done", **THINKING), [said("Done")]),
        ("deepseek-flash", False, assistant("Done", **THINKING), [said("Done")]),
        ("alias", True, assistant("", **THINKING), [thought("Think")]),
        ("deepseek/flash", None, assistant("", **THINKING), [thought("Think")]),
        (
            "deepseek-flash",
            None,
            assistant("I look", "c1", **THINKING),
            [thought("Think"), said("I look"), call("c1")],
        ),
        (
            "alias",
            True,
            assistant("Done", reasoning_summary="S", encrypted_content="opaque"),
            [said("Done")],
        ),
        *[
            ("alias", True, assistant("Done", reasoning_content=empty), [said("Done")])
            for empty in (None, "", [], {})
        ],
    ],
)
def test_reasoning_goes_only_to_models_that_take_it_back(model, replay, message, items):
    before = deepcopy(message)
    sent = to_responses_input([message], model=model, replay_reasoning=replay)
    assert sent == items
    assert message == before


@pytest.mark.parametrize("flag", ["false", "true", 0, 1, [], {}])
def test_an_unclear_replay_setting_is_refused(flag):
    with pytest.raises(ValueError, match="responses_reasoning_replay"):
        to_responses_input([], replay_reasoning=flag)


@pytest.mark.parametrize("role", ["user", "tool"])
@pytest.mark.parametrize("bare", [False, True])
@pytest.mark.parametrize("kind", ["file", "artifact"])
def test_a_missing_picture_is_an_error_and_not_left_out(
    tmp_path, monkeypatch, role, bare, kind
):
    monkeypatch.setattr(artifact_resolve, "saved_sessions_dir", lambda: tmp_path)
    url = "/api/sessions/sid/artifacts/missing.png"
    if kind == "file":
        url = (tmp_path / "missing 頁.png").as_uri()
    image = {"type": "image_url", "image_url": url if bare else {"url": url}}
    messages = [{"role": role, "tool_call_id": "c1", "content": [text("keep"), image]}]
    before = deepcopy(messages)
    with pytest.raises(MediaReferenceError):
        to_responses_input(messages)
    assert messages == before


def lost(name):
    return output(
        name, f"[tool-{name}] Result unavailable (removed by context compaction)."
    )


@pytest.mark.parametrize(
    ("items", "sent"),
    [
        (
            [thought("t"), call("a"), call("b"), output("b"), output("a")],
            [thought("t"), call("a"), call("b"), output("a"), output("b")],
        ),
        (
            [call("a"), output("a"), call("b"), output("b")],
            [call("a"), output("a"), call("b"), output("b")],
        ),
        ([call("a")], [call("a"), lost("a")]),
        ([call("a"), asked("hi")], [call("a"), lost("a"), asked("hi")]),
        ([output("ghost"), asked("hi")], [asked("hi")]),
        ([call("a"), asked("hi"), output("a")], [call("a"), output("a"), asked("hi")]),
    ],
)
def test_every_call_has_its_result_behind_it(items, sent):
    assert fix_tool_call_pairing(items) == sent
    assert fix_tool_call_pairing(sent) == sent


LIMITS = {
    "type": "codex.rate_limits",
    "rate_limits": {"primary": {"used_percent": 33.0, "window_minutes": 300}},
}


@pytest.mark.parametrize(
    ("payload", "used"),
    [
        (LIMITS, [33.0]),
        (SimpleNamespace(model_dump=lambda: LIMITS), [33.0]),
        ({"type": "response.delta"}, []),
        (None, []),
    ],
)
def test_limits_that_come_with_the_answer_are_kept(payload, used):
    kept = []
    maybe_capture_stream_rate_limit(
        SimpleNamespace(data=payload),
        parse_rate_limit_event,
        UsageSnapshot,
        kept.append,
    )
    assert [one.snapshots[0].primary.used_percent for one in kept] == used
