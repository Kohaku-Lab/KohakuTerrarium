"""Conversations in shared segments answer exactly like whole copies do."""

import random
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records import segments as segments_module
from kohakuterrarium.session.store.records.snapshot import load_records
from kohakuterrarium.session.vault.io import key_text, scan_keys

ZERO = {"compact_count": 0, "last_compact_time": 0.0}


def _v3(path: Path) -> SessionStore:
    store = SessionStore(path)
    store.meta["format_version"] = 3
    return store


def _message(rng: random.Random, turn: int, role: str) -> dict:
    size = rng.choice([5, 40, 300, 3000, 90_000 if rng.random() < 0.05 else 50])
    message = {
        "role": role,
        "content": f"{rng.random()} " + "x" * size,
        "metadata": {"turn_index": turn, "nested": {"n": rng.randrange(9)}},
    }
    if rng.random() < 0.02:
        message["odd"] = {"bytes": b"\x00\xff"}
    return message


class _History:
    """A random session: turns, edits, regenerated turns, compactions."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.messages: list[dict] = [{"role": "system", "content": "prompt"}]
        self.path: list[list[int]] = []
        self.branches: dict[int, int] = {}
        self.compact = dict(ZERO)
        self.watermark = 0

    def step(self) -> dict:
        rng, turn = self.rng, len(self.path) + 1
        self.watermark += rng.randrange(1, 9)
        action = rng.random()
        if action < 0.12 and self.path:
            keep = rng.randrange(1, len(self.path) + 1)
            turn = self.path[keep - 1][0]
            self.path = self.path[: keep - 1]
            self.messages = [
                m
                for m in self.messages
                if m.get("metadata", {}).get("turn_index", 0) < turn
            ]
        elif action < 0.16 and len(self.messages) > 6:
            kept = self.messages[-3:]
            self.messages = [
                self.messages[0],
                {"role": "user", "content": "summary"},
                *kept,
            ]
            self.compact = {
                "compact_count": self.compact["compact_count"] + 1,
                "last_compact_time": float(self.watermark),
            }
        elif action < 0.4 and len(self.messages) > 3:
            at = rng.randrange(len(self.messages))
            self.messages = list(self.messages)
            self.messages[at] = {**self.messages[at], "content": f"edit {turn}"}
        if not self.path or self.path[-1][0] < turn:
            branch = self.branches[turn] = self.branches.get(turn, 0) + 1
            self.path = [*self.path, [turn, branch]]
            self.messages = self.messages + [
                _message(rng, turn, role)
                for role in ["user", *["assistant", "tool"] * rng.randrange(1, 9)]
            ]
        last = self.path[-1]
        return {
            "messages": self.messages,
            "branch": {
                "turn_index": last[0],
                "branch_id": last[1],
                "parent_branch_path": self.path[:-1],
            },
            "watermark": self.watermark,
            "compact_state": dict(self.compact),
            "preserve_other_paths": rng.random() < 0.1,
        }


def _assert_exact(store: SessionStore) -> None:
    """The file holds the segments its rows name, and no others."""
    held = {
        key_text(key)[2:]
        for key in scan_keys(store.messages, "c:")
        if store.messages[key] != b""
    }
    named = {
        part
        for agent in store.conversation.segments.agents()
        for row in store.conversation.segments.rows(agent)
        for part in row["parts"]
        if isinstance(part, str)
    }
    assert held == named


@pytest.mark.parametrize("seed", range(6))
def test_segments_answer_like_whole_conversations(tmp_path, seed):
    path = tmp_path / "other.kohakutr"
    whole, other = _v3(tmp_path / "whole.kohakutr"), _v3(path)
    history = {name: _History(seed * 10 + i) for i, name in enumerate(("a", "a:b"))}
    rng = random.Random(seed)
    try:
        for step in range(60):
            if step == 8:
                # The second file becomes v4 in the middle of its life.
                other.close()
                path = ensure_latest_version(path)
                other = SessionStore(path)
            name = rng.choice(list(history))
            save = history[name].step()
            if rng.random() < 0.05:
                for store in (whole, other):
                    store.save_conversation(name, save["messages"])
            else:
                for store in (whole, other):
                    store.save_branch_snapshot(name, **save)
            if rng.random() < 0.15:
                other.close()
                other = SessionStore(path)
            for agent in history:
                assert load_records(other, agent) == load_records(whole, agent)
                assert other.load_conversation(agent) == whole.load_conversation(agent)
            assert list(other.conversation.keys()) == list(whole.conversation.keys())
            assert (other.conversation.segments is None) == (step < 8)
            if step >= 8:
                _assert_exact(other)
        with SessionReadView(path) as view:
            assert view.get("conversation", "a") == whole.load_conversation("a")
    finally:
        whole.close()
        other.close()


def test_a_turn_writes_only_what_changed(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    written = []
    table = store.messages.raw
    put_many = table.put_many

    def record(rows):
        written.append([key for key, _ in rows])
        return put_many(rows)

    try:
        messages = [{"role": "user", "content": f"{i} " * 300} for i in range(1000)]
        tag = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
        save = {"branch": tag, "watermark": 1, "compact_state": ZERO}
        store.save_branch_snapshot("a", messages, **save)
        table.put_many = record
        messages = [*messages, {"role": "user", "content": "more"}]
        store.save_branch_snapshot("a", messages, **save)
        assert written.pop() == ["r:a:000000"]
        messages[5] = {"role": "user", "content": "edited"}
        store.save_branch_snapshot("a", messages, **save)
        assert len(written.pop()) == 3
        assert store.load_conversation("a") == messages
        _assert_exact(store)
    finally:
        store.messages.__dict__.pop("put_many", None)
        store.close()


def test_the_name_of_a_segment_is_fixed():
    """A change of packing or hashing would orphan every stored segment."""
    messages = [{"role": "user", "content": "hé", "metadata": {"turn_index": 1}}]
    name, value = segments_module._pack(messages)
    assert value == (
        b"\x91\x83\xa7content\xa3h\xc3\xa9\xa8metadata\x81\xaaturn_index\x01"
        b"\xa4role\xa4user"
    )
    assert name == "798f700b3f2cf3c67cd50f87a4d97bf3"


class _Dies(Exception):
    pass


def test_a_write_that_never_happens_leaves_a_whole_checkpoint(tmp_path, monkeypatch):
    """Stop a save before each of its commits; a complete older state stays."""
    for stop in range(1, 12):
        path = tmp_path / f"{stop}.kohakutr"
        store = SessionStore(path)
        history = _History(3)
        for _ in range(30):
            store.save_branch_snapshot("a", **history.step())
        before = load_records(store, "a"), store.load_conversation("a")
        writes = 0

        def counted(write):
            def call(*args, **kwargs):
                nonlocal writes
                writes += 1
                if writes == stop:
                    raise _Dies
                return write(*args, **kwargs)

            return call

        tables = [store.meta, store.state, store.messages]
        with monkeypatch.context() as patch:
            for kind in {type(table) for table in tables}:
                for name in ("put_many", "update", "delete", "__setitem__", "pop"):
                    patch.setattr(kind, name, counted(getattr(kind, name)))
            save = history.step()
            try:
                store.save_branch_snapshot("a", **save)
                finished = True
            except _Dies:
                finished = False
        store.close(update_status=False)

        store = SessionStore(path)
        found = load_records(store, "a"), store.load_conversation("a")
        watermarks = [record["watermark"] for record in found[0]]
        assert found == before or save["watermark"] in watermarks
        if save["watermark"] in watermarks:
            assert found[0][-1]["messages"] == save["messages"]
        store.save_branch_snapshot("a", **save)
        assert load_records(store, "a")[-1]["messages"] == save["messages"]
        _assert_exact(store)
        store.close()
        if finished:
            break
    assert finished and stop > 2


def test_a_removal_that_failed_can_be_done_again(tmp_path, monkeypatch):
    messages = [{"role": "user", "content": f"{i}"} for i in range(70)]
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        for agent in "ab":
            store.save_conversation(agent, messages)
        with monkeypatch.context() as patch:
            patch.setattr(type(store.messages), "put_many", _refuse)
            with pytest.raises(_Dies):
                del store.conversation["a"]
        assert store.load_conversation("a") == messages
        del store.conversation["a"]
        assert store.load_conversation("a") is None
        assert store.load_conversation("b") == messages
        _assert_exact(store)


def _refuse(*_):
    raise _Dies


def test_an_unchanged_conversation_is_not_stored_again(tmp_path):
    messages = [{"role": "user", "content": f"{i}", "metadata": {}} for i in range(70)]
    save = {
        "branch": {"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        "compact_state": ZERO,
        "sequence": 5,
    }
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        store.save_branch_snapshot("a", messages, watermark=1, **save)
        rows = dict(store.messages.items())
        store.save_branch_snapshot("a", messages, watermark=2, **save)
        assert dict(store.messages.items()) == rows
        assert store.state["a:snapshot_event_id"] == 2
        # A change made in place is seen, at the end as well as at the start.
        for at in (69, 0):
            messages[at]["metadata"]["changed"] = True
            store.save_branch_snapshot("a", messages, watermark=3, **save)
            assert store.load_conversation("a") == messages
