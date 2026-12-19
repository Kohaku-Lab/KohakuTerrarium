"""Unit tests for where copies of the to-do list go in outgoing requests."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.todo import reminders
from kohakuterrarium.builtins.plugins.todo.reminders import (
    HEADER,
    ReminderTrail,
    attach,
    estimate_tokens,
    list_digest,
    reminder_text,
)
from kohakuterrarium.llm.anthropic.format import prepare_messages
from kohakuterrarium.llm.codex.format import (
    extract_instructions,
    fix_tool_call_pairing,
    to_responses_input,
)
from kohakuterrarium.llm.openai.sanitize import strip_kt_extras
from kohakuterrarium.llm.responses.ws import ResponsesWSSession

OPEN = [
    {"content": "first", "status": "completed"},
    {"content": "second", "status": "in_progress"},
]
DONE = [{"content": "first", "status": "completed"}]
PNG = "data:image/png;base64,iVBORw0KGgo="


def _user(text):
    return {"role": "user", "content": text}


def _assistant(text, *call_ids):
    message = {"role": "assistant", "content": text}
    if call_ids:
        message["tool_calls"] = [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": "read", "arguments": "{}"},
            }
            for call_id in call_ids
        ]
    return message


def _tool(call_id, content):
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _apply(
    trail,
    messages,
    items=OPEN,
    interval=100,
    max_items=20,
    listed=False,
    source=None,
    path=None,
):
    """The request the model would get, with ``messages`` itself left untouched."""
    before = json.dumps(messages)
    out = trail.apply(
        messages,
        items,
        interval_tokens=interval,
        max_items=max_items,
        just_listed=listed,
        source=source,
        path=path,
    )
    assert json.dumps(messages) == before
    return messages if out is None else out


def _copies(messages):
    return [i for i, m in enumerate(messages) if HEADER in json.dumps(m)]


class TestWhenACopyIsDue:
    @pytest.mark.parametrize("items", [[], DONE])
    def test_nothing_is_added_without_open_items(self, items):
        trail = ReminderTrail()
        messages = [_user("x" * 10_000)]
        assert trail.apply(messages, items, interval_tokens=0, max_items=20) is None

    def test_a_list_out_of_sight_is_repeated_at_once(self):
        out = _apply(ReminderTrail(), [_user("hello")])
        assert out[-1]["content"].startswith("hello\n\n" + HEADER)
        assert out[-1]["content"].endswith("- [x] first\n- [~] second")

    def test_a_copy_returns_only_after_the_interval(self):
        trail = ReminderTrail()
        history = [_user("start")]
        seen = []
        for turn in range(12):
            seen.append(_copies(_apply(trail, history)))
            history += [_assistant(f"a{turn}"), _user("w" * 120)]
        # 120 characters a turn is about 30 tokens; 100 tokens pass every 4 turns.
        assert seen[-1] == [0, 8, 16]
        assert seen[3] == [0] and seen[4] == [0, 8]

    def test_the_call_that_sent_the_list_counts_as_an_appearance(self):
        trail = ReminderTrail()
        history = [_user("go"), _assistant("", "c1"), _tool("c1", "saved")]
        assert _copies(_apply(trail, history, listed=True)) == []
        history += [_assistant("ok"), _user("next")]
        assert _copies(_apply(trail, history)) == []
        history += [_assistant("ok"), _user("w" * 500)]
        assert _copies(_apply(trail, history)) == [6]

    def test_a_list_the_history_does_not_show_is_due_at_once(self):
        trail = ReminderTrail()
        history = [_user("go"), _assistant("", "c1"), _tool("c1", "saved")]
        _apply(trail, history, listed=True)
        history += [_assistant("ok"), _user("next")]
        other = [{"content": "other", "status": "pending"}]
        assert "other" in _apply(trail, history, other)[-1]["content"]

    def test_interval_zero_marks_every_new_message_once(self):
        trail = ReminderTrail()
        history = [_user("one")]
        _apply(trail, history, interval=0)
        history += [_assistant("a"), _user("two")]
        for _ in range(2):
            out = _apply(trail, history, interval=0)
            assert _copies(out) == [0, 2]
            assert out[-1]["content"].count(HEADER) == 1

    def test_a_completed_list_leaves_earlier_copies_and_posts_one_final_copy(self):
        trail = ReminderTrail()
        history = [_user("one")]
        first = _apply(trail, history)
        history += [_assistant("a"), _user("w" * 5_000)]
        later = _apply(trail, history, DONE)
        assert later[0] == first[0] and _copies(later) == [0, 2]
        assert "All items are completed." in later[2]["content"]
        again = _apply(trail, history + [_assistant("b"), _user("next")], DONE)
        assert _copies(again) == [0, 2]
        assert HEADER not in again[-1]["content"]

    def test_a_cleared_list_gets_one_final_copy_then_stops(self):
        trail = ReminderTrail()
        history = [_user("go")]
        _apply(trail, history)
        history += [_assistant("a"), _user("cleared")]
        final = _apply(trail, history, [])
        assert _copies(final) == [0, 2]
        assert "The to-do list is empty." in final[2]["content"]
        assert _copies(_apply(trail, history, [])) == [0, 2]

    def test_a_tool_call_that_completes_the_list_posts_a_final_copy(self):
        trail = ReminderTrail()
        history = [_user("go")]
        _apply(trail, history)
        history += [_assistant("", "c1"), _tool("c1", "saved")]
        final = _apply(trail, history, DONE, listed=True)
        assert _copies(final) == [0, 2]
        assert "All items are completed." in final[2]["content"]
        history += [_assistant("ok"), _user("next")]
        assert _copies(_apply(trail, history, DONE)) == [0, 2]


class TestRequestsExtendEachOther:
    async def test_the_websocket_session_keeps_sending_only_the_new_part(self):
        sent = []

        class Wire:
            async def enter(self):
                return self

            async def send(self, event):
                sent.append(event)

            async def close(self):
                return None

            def __aiter__(self):
                async def events():
                    response = SimpleNamespace(
                        id=f"r{len(sent)}", output=[], usage=None
                    )
                    yield SimpleNamespace(type="response.completed", response=response)

                return events()

        session = ResponsesWSSession(Wire)
        trail = ReminderTrail()
        history = [_user("go")]
        for n in range(8):
            request = to_responses_input(_apply(trail, history))
            async for _ in session.stream_turn({}, request, fix_tool_call_pairing):
                pass
            reply = _assistant(f"step {n}", f"c{n}")
            session.record_assistant_echo(to_responses_input([reply]))
            history += [reply, _tool(f"c{n}", "w" * 300)]
        assert "previous_response_id" not in sent[0]
        assert [e["previous_response_id"] for e in sent[1:]] == [
            f"r{n}" for n in range(1, 8)
        ]
        assert all(len(e["input"]) == 1 for e in sent[1:])
        carried = [HEADER in json.dumps(e["input"]) for e in sent]
        assert carried == [True, False, True, False, True, False, True, False]

    def test_one_off_messages_do_not_move_or_drop_copies(self):
        trail = ReminderTrail()
        history = [_user("start")]
        first = _apply(trail, history)
        assert _copies(first) == [0]
        history += [_assistant("a"), _user("w" * 5_000)]
        normal = _apply(trail, history)
        assert _copies(normal) == [0, 2]
        injected = [_user("TRANSIENT"), *history]
        with_injection = _apply(trail, injected)
        assert _copies(with_injection) == [1, 3]
        assert with_injection[1] == normal[0]
        assert with_injection[3] == normal[2]
        extended = history + [_assistant("b"), _user("after")]
        later = _apply(trail, extended)
        assert later[: len(normal)] == normal
        assert _copies(later) == [0, 2]

    def test_fingerprints_are_stable_for_equal_messages(self):
        message = _user([{"type": "text", "text": "look"}])
        message["extra"] = {"path": Path("/tmp/a")}
        first = reminders._fingerprint(message)
        round_tripped = json.loads(json.dumps(message, default=str))
        assert first == reminders._fingerprint(round_tripped)
        assert first == reminders._fingerprint(dict(reversed(list(message.items()))))

    def test_changed_history_drops_the_copies_that_followed_it(self):
        trail = ReminderTrail()
        history = [_user("one"), _assistant("a"), _user("w" * 500)]
        _apply(trail, history[:1])
        assert _copies(_apply(trail, history)) == [0, 2]
        compacted = [_user("[summary]"), _user("w" * 500)]
        assert _copies(_apply(trail, compacted)) == [1]
        # The untouched history still gets exactly what it had.
        assert _copies(_apply(trail, history)) == [0, 2]

    def test_a_copy_rendered_on_another_branch_is_replaced(self):
        trail = ReminderTrail()
        other = [{"content": "other", "status": "pending"}]
        history = [_user("same")]
        _apply(trail, history, OPEN, interval=0, source=(1, 1), path={1: 1})
        out = _apply(trail, history, other, interval=0, source=(1, 2), path={1: 2})
        assert _copies(out) == [0]
        assert "- [ ] other" in out[0]["content"]
        assert "- [ ] first" not in out[0]["content"]

    def test_a_stale_listed_marker_does_not_hide_the_next_copy(self):
        trail = ReminderTrail()
        history = [_user("go"), _assistant("", "c1"), _tool("c1", "saved")]
        _apply(
            trail,
            history,
            interval=1000,
            listed=True,
            source=(1, 1),
            path={1: 1},
        )
        extended = [*history, _assistant("ok"), _user("next")]
        out = _apply(trail, extended, interval=1000, source=(1, 2), path={1: 2})
        assert _copies(out) == [4]

    def test_copies_on_the_live_path_stay_unchanged(self):
        trail = ReminderTrail()
        history = [_user("go")]
        first = _apply(trail, history, interval=0, source=(1, 1), path={1: 1})
        extended = history + [_assistant("a"), _user("w" * 5000)]
        second = _apply(trail, extended, interval=0, source=(2, 1), path={1: 1, 2: 1})
        assert _copies(second) == [0, 2] and second[0] == first[0]
        extended += [_assistant("b"), _user("after")]
        third = _apply(
            trail, extended, interval=100, source=(3, 1), path={1: 1, 2: 1, 3: 1}
        )
        assert third[: len(second)] == second
        assert _copies(third) == [0, 2]

    def test_a_repeated_message_is_not_mistaken_for_the_marked_one(self):
        trail = ReminderTrail()
        history = [_user("continue"), _assistant("ok"), _user("continue")]
        _apply(trail, history, [], interval=10**6)
        marked = _apply(trail, history)
        assert _copies(marked) == [2]
        history += [_assistant("ok"), _user("continue")]
        assert _copies(_apply(trail, history)) == [2]

    def test_system_messages_do_not_move_copies(self):
        trail = ReminderTrail()
        history = [_user("one")]
        _apply(trail, [{"role": "system", "content": "v1"}, *history])
        history += [_assistant("a"), _user("two")]
        out = _apply(trail, [{"role": "system", "content": "v2"}, *history])
        assert _copies(out) == [1]

    def test_clear_forgets_every_copy(self):
        trail = ReminderTrail()
        history = [_user("one"), _assistant("a"), _user("two")]
        _apply(trail, history[:1])
        trail.clear()
        assert _copies(_apply(trail, history)) == [2]

    def test_the_number_of_remembered_messages_is_bounded(self, monkeypatch):
        monkeypatch.setattr(reminders, "MAX_SPOTS", 3)
        trail = ReminderTrail()
        for n in range(10):
            _apply(trail, [_user(f"chat {n}")])
        assert len(trail._spots) == 3


class TestPairing:
    """The last message of a request in every shape the controller produces."""

    def test_nothing_is_put_into_the_models_own_message(self):
        trail = ReminderTrail()
        for tail in (_assistant("partial"), _assistant("", "c1")):
            messages = [_user("w" * 5_000), tail]
            assert trail.apply(messages, OPEN, interval_tokens=0, max_items=9) is None
        assert trail.apply([], OPEN, interval_tokens=0, max_items=9) is None
        only_system = [{"role": "system", "content": "s"}]
        assert trail.apply(only_system, OPEN, interval_tokens=0, max_items=9) is None

    def test_parallel_tool_results_stay_paired_in_every_format(self):
        messages = [
            {"role": "system", "content": "s"},
            _user("go"),
            _assistant("", "c1", "c2"),
            _tool("c1", "one"),
            _tool("c2", "two"),
        ]
        out = _apply(ReminderTrail(), messages)
        assert [m["role"] for m in out] == [m["role"] for m in messages]
        assert out[:-1] == messages[:-1]
        assert out[-1]["tool_call_id"] == "c2"

        _, anthropic = prepare_messages(out)
        assert [m["role"] for m in anthropic] == ["user", "assistant", "user"]
        results = anthropic[-1]["content"]
        assert [r["tool_use_id"] for r in results] == ["c1", "c2"]
        assert results[0]["content"] == "one"
        assert results[1]["content"].startswith("two\n\n" + HEADER)

        _, rest = extract_instructions(out)
        items = to_responses_input(rest)
        assert fix_tool_call_pairing(items) == items
        assert [i.get("call_id") for i in items] == [None, "c1", "c2", "c1", "c2"]
        assert HEADER in items[-1]["output"] and "two" in items[-1]["output"]

    @pytest.mark.parametrize("role", ["user", "tool"])
    def test_multimodal_content_keeps_its_parts(self, role):
        parts = [
            {"type": "text", "text": "look"},
            {"type": "image_url", "image_url": {"url": PNG}},
        ]
        messages = [_user("go"), _assistant("", "c1")]
        tail = _tool("c1", parts) if role == "tool" else _user(parts)
        messages = [*messages, tail] if role == "tool" else [tail]
        out = _apply(ReminderTrail(), messages)
        assert out[-1]["content"][:2] == parts and len(parts) == 2
        assert out[-1]["content"][2]["text"].startswith(HEADER)
        assert strip_kt_extras(out) == out

        _, anthropic = prepare_messages(out)
        blocks = anthropic[-1]["content"]
        blocks = blocks[0]["content"] if role == "tool" else blocks
        assert [b["type"] for b in blocks] == ["text", "image", "text"]
        assert HEADER in json.dumps(to_responses_input(out)[-1])

    @pytest.mark.parametrize("content", ["", None])
    def test_empty_content_becomes_just_the_copy(self, content):
        out = attach({"role": "tool", "tool_call_id": "c", "content": content}, "T")
        assert out == {"role": "tool", "tool_call_id": "c", "content": "T"}


class TestText:
    def test_a_long_list_says_what_it_leaves_out(self):
        items = (
            [{"content": f"done {i}", "status": "completed"} for i in range(4)]
            + [{"content": f"todo {i}", "status": "pending"} for i in range(4)]
            + [{"content": "now", "status": "in_progress"}]
        )
        text = reminder_text(items, 3)
        assert text.splitlines()[1:4] == ["- [ ] todo 0", "- [ ] todo 1", "- [~] now"]
        assert "(6 more not shown: 2 pending, 4 completed." in text
        assert "without `items` to read the whole list" in text
        shown = reminder_text(items, 6).splitlines()[1:-1]
        assert shown[0] == "- [x] done 0" and len(shown) == 6

    def test_a_list_at_the_limit_is_complete(self):
        assert "not shown" not in reminder_text(OPEN, 2)

    def test_size_counts_text_and_arguments_but_not_images(self):
        assert estimate_tokens(_user("a" * 400)) == 100
        # A CJK character is three bytes, close to its real token cost.
        assert estimate_tokens(_user("清单" * 100)) == 150
        image = {"type": "image_url", "image_url": {"url": PNG * 1000}}
        assert estimate_tokens(_user([{"type": "text", "text": "abcd"}, image])) == 1
        call = _assistant("", "c1")
        call["tool_calls"][0]["function"]["arguments"] = "x" * 40
        assert estimate_tokens(call) == 10
        assert estimate_tokens({"role": "user", "content": None}) == 0

    def test_digest_tells_lists_apart(self):
        assert list_digest(OPEN) == list_digest([dict(i) for i in OPEN])
        assert list_digest(OPEN) != list_digest(OPEN[::-1])
