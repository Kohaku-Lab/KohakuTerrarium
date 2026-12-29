"""Unit tests for :mod:`kohakuterrarium.core.conversation.elide`."""

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import (
    ELISION_MARKER,
    TOOL_FEEDBACK_KIND,
    elide_stale_tool_results,
    estimate_messages_tokens,
    estimate_tokens,
    stale_results,
)
from kohakuterrarium.llm.message import Message

BIG = "R" * 2000


def _feedback(conv: Conversation, text: str):
    return conv.append("user", text, metadata={"kind": TOOL_FEEDBACK_KIND})


def _now(conv: Conversation, message):
    """What became of ``message`` in the conversation."""
    return next(one for one in conv.get_messages() if one.is_same(message))


class Looked(list):
    """A list that counts what is read of it from one end to the other."""

    looked_at = 0

    def _count(self, items):
        for one in items:
            self.looked_at += 1
            yield one

    def __iter__(self):
        return self._count(super().__iter__())

    def __reversed__(self):
        return self._count(super().__reversed__())


class TestElideStaleToolResults:
    def test_older_rounds_stub_latest_round_kept(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "real question " + "q" * 400)
        conv.append("assistant", "calling tools")
        first = _feedback(conv, "[tool result] round1 " + BIG)
        conv.append("assistant", "more tools")
        second = _feedback(conv, "[tool result] round2 " + BIG)

        before = conv.get_context_length()
        assert elide_stale_tool_results(conv) == 1
        after = conv.get_context_length()

        assert ELISION_MARKER in _now(conv, first).content
        assert _now(conv, first).content.startswith("[tool result] round1")
        assert "search_history" in _now(conv, first).content
        assert _now(conv, first).metadata["tool_results_elided"] is True
        assert _now(conv, second).content.endswith(BIG)
        # A genuine user message is never elided, whatever its size.
        assert conv.get_messages()[1].content.endswith("q" * 400)
        assert after < before

    def test_a_result_the_model_has_not_answered_stays_whole(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("assistant", "calling tools")
        result = _feedback(conv, "[tool result] " + BIG)
        conv.append("user", "and this")
        assert elide_stale_tool_results(conv) == 0
        conv.append("assistant", "answer")
        assert elide_stale_tool_results(conv) == 1
        assert ELISION_MARKER in _now(conv, result).content

    def test_a_native_stub_names_its_call_and_still_answers_it(self):
        conv = Conversation()
        conv.append("system", "sys")
        calls = [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "read", "arguments": '{"path": "big.py"}'},
            }
        ]
        conv.append("assistant", "dispatch", tool_calls=calls)
        old = conv.append("tool", "old native " + BIG, tool_call_id="call_1")
        conv.append(
            "assistant",
            "again",
            tool_calls=[{**calls[0], "id": "call_2"}],
        )
        latest = conv.append("tool", "new native " + BIG, tool_call_id="call_2")

        assert elide_stale_tool_results(conv) == 1
        assert ELISION_MARKER in _now(conv, old).content
        assert 'read({"path": "big.py"})' in _now(conv, old).content
        assert _now(conv, old).tool_call_id == "call_1"
        assert _now(conv, old).role == "tool"
        assert _now(conv, latest).content.endswith(BIG)

    def test_the_calls_of_a_long_conversation_are_looked_up_once(self):
        messages = Looked()
        for n in range(300):
            function = {"name": "read", "arguments": f'{{"n": {n}}}'}
            call = {"id": f"c{n}", "type": "function", "function": function}
            messages.append(Message("assistant", "look", tool_calls=[call]))
            messages.append(Message("tool", BIG, tool_call_id=f"c{n}"))
        messages.append(Message("assistant", "done"))
        stubs = stale_results(messages)
        assert [f'read({{"n": {at // 2}}})' in stubs[at].content for at in stubs] == (
            [True] * 300
        )
        assert messages.looked_at < 5 * len(messages)

    def test_a_result_that_a_stub_would_hardly_shorten_stays(self):
        # A long command in the stub takes the room that the output leaves.
        conv = Conversation()
        call = {
            "id": "call_1",
            "type": "function",
            "function": {"name": "bash", "arguments": '{"command": "' + "x" * 99},
        }
        conv.append("assistant", "dispatch", tool_calls=[call])
        result = conv.append("tool", "R" * 420, tool_call_id="call_1")
        conv.append("assistant", "answer")
        assert elide_stale_tool_results(conv) == 0
        assert _now(conv, result).content == "R" * 420

    def test_results_of_the_named_tools_stay_whole(self):
        conv = Conversation()
        native = {}
        for name in ("ask", "grep"):
            call = {"id": name, "function": {"name": name, "arguments": "{}"}}
            conv.append("assistant", "", tool_calls=[call])
            native[name] = conv.append("tool", BIG, tool_call_id=name)
        own = _feedback(conv, f"[Tool batch completed]\n## ask_0123abcd - OK\n{BIG}")
        other = _feedback(conv, f"## grep_0123abcd - OK\nabout ask\n{BIG}")
        conv.append("assistant", "answer")
        assert elide_stale_tool_results(conv, {"ask"}) == 2
        assert _now(conv, native["ask"]).content == BIG and _now(
            conv, own
        ).content.endswith(BIG)
        for shortened in (native["grep"], other):
            assert ELISION_MARKER in _now(conv, shortened).content

    def test_small_results_and_repeat_calls_are_noops(self):
        conv = Conversation()
        conv.append("system", "sys")
        small = _feedback(conv, "tiny result")
        big = _feedback(conv, "big " + BIG)
        conv.append("assistant", "answer")

        assert elide_stale_tool_results(conv) == 1
        stubbed = _now(conv, big).content
        assert _now(conv, small).content == "tiny result"
        # Second pass finds nothing new and rewrites nothing.
        assert elide_stale_tool_results(conv) == 0
        assert _now(conv, big).content == stubbed


class TestEstimateTokens:

    def test_counts_tool_call_arguments(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "c1",
                    "function": {
                        "name": "read",
                        "arguments": '{"path": "' + "y" * 500 + '"}',
                    },
                }
            ],
        )
        assert estimate_tokens(conv) >= 100


def test_token_estimate_weighs_cjk_by_bytes_and_ascii_by_characters():
    conv = Conversation()
    ascii_message = conv.append("user", "a" * 3500)
    cjk_message = conv.append("user", "\u6f22" * 3500)
    assert estimate_messages_tokens([ascii_message]) == 1000
    assert estimate_messages_tokens([cjk_message]) == 3000
