"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.common`."""

from types import SimpleNamespace
from kohakuterrarium.terrarium.tools.common import ok, serialize_channel_history


class TestOk:

    def test_default_handles_non_serializable(self):
        class _Obj:
            def __repr__(self):
                return "_Obj()"

        r = ok({"x": _Obj()})
        # ``default=str`` falls back to repr/str.
        assert "_Obj" in r.output


class TestSerializeChannelHistory:

    def test_history(self):
        msg = SimpleNamespace(
            message_id="m1",
            sender="alice",
            content="hi",
            reply_to=None,
        )
        ch = SimpleNamespace(history=[msg])
        out = serialize_channel_history(ch, 5)
        assert out == [
            {"message_id": "m1", "sender": "alice", "content": "hi", "reply_to": None}
        ]

    def test_limit_applied(self):
        msgs = [
            SimpleNamespace(
                message_id=f"m{i}",
                sender="alice",
                content=str(i),
                reply_to=None,
            )
            for i in range(5)
        ]
        ch = SimpleNamespace(history=msgs)
        out = serialize_channel_history(ch, 2)
        # Last 2 only.
        assert [m["message_id"] for m in out] == ["m3", "m4"]
