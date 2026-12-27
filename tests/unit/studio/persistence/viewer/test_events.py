"""The filters of the event list that no page of a journey uses."""

from contextlib import closing

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.events import build_events_payload


def test_the_events_of_some_kinds_between_two_times(tmp_path):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        store.init_meta("sess", "agent", "/p", "/w", ["alice"])
        for number, kind in enumerate("xyzxyzxyz"):
            store.append_event("alice", kind, {"ts": number})
        # What cannot be read is left out, and the page goes on behind it.
        key = list(store.get_all_events())[4][0]
        broken = bytes([0x89, 0x4B, 1, 3, 0, 0, 0, 0, 0x56, 0x4B]) + b"not-json"
        store.events[key] = broken

        def page(**asked):
            every = dict.fromkeys(("turn_index", "types", "from_ts", "to_ts", "cursor"))
            asked = {**every, "agent": None, "limit": 2, "types": " x,, y ", **asked}
            told = build_events_payload(store, "sess", **asked)
            return [event["ts"] for event in told["events"]], told["next_cursor"]

        shown, cursor = page(from_ts=1, to_ts=7)
        assert shown == [1, 3]
        assert page(from_ts=1, to_ts=7, cursor=cursor) == ([6, 7], 8)
        assert page(from_ts=1, to_ts=7, cursor=8) == ([], None)
        assert page(types=",,", limit=20)[0] == [0, 1, 2, 3, 5, 6, 7, 8]
