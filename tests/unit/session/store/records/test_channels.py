"""Append-only channel history across rename generations."""

from contextlib import closing

from kohakuterrarium.session.store import SessionStore


def test_history_chain_reuse_and_cycle(tmp_path):
    with closing(SessionStore(tmp_path / "history.kohakutr")) as store:
        records = []

        def rename(old, new):
            records.append(
                {
                    "old": old,
                    "new": new,
                    "upto": store._channel_seq.get(old, 0),
                    "ts": 1,
                }
            )
            store.meta["channel_renames"] = list(records)

        def contents(name):
            return [row["content"] for row in store.get_channel_messages(name)]

        original_key = store.save_channel_message("A", {"content": "a1"})
        rename("A", "B")
        store.save_channel_message("B", {"content": "b1"})
        rename("B", "C")
        store.save_channel_message("C", {"content": "c1"})
        store.save_channel_message("B", {"content": "reused-b"})
        store.save_channel_message("A", {"content": "reused-a"})
        assert contents("C") == ["a1", "b1", "c1"]
        assert contents("B") == ["reused-b"]
        assert contents("A") == ["reused-a"]
        rename("C", "D")
        assert contents("D") == ["a1", "b1", "c1"]
        assert contents("C") == []
        assert store.channels[original_key]["content"] == "a1"
        store.save_channel_message("X", {"content": "x1"})
        rename("X", "Y")
        store.save_channel_message("Y", {"content": "y1"})
        rename("Y", "X")
        store.save_channel_message("X", {"content": "x2"})
        assert contents("X") == ["x1", "y1", "x2"]
        assert contents("Y") == []
        assert store.get_channel_message_keys("X") == [
            "X:m000000",
            "Y:m000000",
            "X:m000001",
        ]
        assert store.get_channel_message_keys("D") == [
            original_key,
            "B:m000000",
            "C:m000000",
        ]
        assert store.get_channel_message_keys("B") == ["B:m000001"]
