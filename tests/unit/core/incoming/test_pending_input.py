"""Unit tests for :mod:`kohakuterrarium.core.incoming.pending`."""

from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.incoming.pending import (
    PENDING_ID_KEY,
    stamp_pending_id,
)


class TestStamp:

    def test_stamp_is_idempotent(self):
        # A caller-minted id survives a later stamp so a shell can target
        # the message by an id it chose up front.
        evt = create_user_input_event("hi")
        evt.context[PENDING_ID_KEY] = "chosen"
        assert stamp_pending_id(evt) == "chosen"
