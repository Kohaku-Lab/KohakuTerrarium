"""Append-only channel history across rename generations."""

from contextlib import closing

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.channels import message_window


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


def test_a_message_is_found_by_its_id_through_a_rename(tmp_path):
    with closing(SessionStore(tmp_path / "find.kohakutr")) as store:
        first = store.save_channel_message("A", {"message_id": "m1", "content": "a"})
        store.save_channel_message("other", {"message_id": "m9", "content": "x"})
        store.meta["channel_renames"] = [{"old": "A", "new": "B", "upto": 1, "ts": 1}]
        for i in range(2, 40):
            store.save_channel_message("B", {"message_id": f"m{i + 8}", "content": ""})
        key, row = store.find_channel_message("B", "m1")
        assert (key, row["content"]) == (first, "a")
        assert store.find_channel_message("B", "m9") is None
        assert store.find_channel_message("A", "m1") is None


def test_the_places_of_a_window():
    assert [*message_window(10, 3)] == [7, 8, 9]
    assert [*message_window(2, 3)] == [0, 1]
    assert [*message_window(10, 3, 2)] == [0, 1]
    assert [*message_window(10, 3, 0)] == []
    assert [*message_window(10, 4, 5, around=True)] == [3, 4, 5, 6]
    assert [*message_window(10, 4, 9, around=True)] == [7, 8, 9]
    assert [*message_window(10, 1, 5, around=True)] == [5]
    assert [*message_window(0, 3)] == []
