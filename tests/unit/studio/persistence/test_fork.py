"""Forking a saved session at one of its events."""

import asyncio
import contextlib
import threading

import pytest

from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.occupancy.gate import try_fast
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.fork import (
    fork_session_handler,
    fork_target_path,
    mutation_from_payload,
)
from tests.helpers.waiting import wait_until


@pytest.fixture
def parent(tmp_path):
    """A session with one message of the user, which is its event 1."""
    path = tmp_path / "parent.kohakutr"
    with contextlib.closing(SessionStore(str(path))) as store:
        store.init_meta("p", "agent", "/p", "/w", ["alice"])
        store.append_event("alice", "user_message", {"content": "hi"})
    return path


async def _fork(path, name=None, kind=None, args=None, at=1):
    return await fork_session_handler(
        path, at_event_id=at, mutate_kind=kind, mutate_args=args, name=name
    )


def _said(path, kind) -> list[str]:
    with contextlib.closing(SessionStore(path)) as store:
        events = [event for _, event in store.get_all_events()]
    return [event["content"] for event in events if event["type"] == kind]


async def test_a_place_that_is_not_there_is_refused(parent):
    """Not the whole session is copied instead."""
    with pytest.raises(InvalidRequestError, match="999"):
        await _fork(parent, "f", at=999)
    assert not fork_target_path(parent, "f").exists()


async def test_who_does_not_wait_for_a_fork_leaves_no_file_open(parent, monkeypatch):
    """Else the session cannot be deleted until KT ends."""
    begun, goes_on, opened = threading.Event(), threading.Event(), []
    real = SessionStore.open_to_read

    def slowly(path):
        begun.set()
        assert goes_on.wait(30)
        opened.append(real(path))
        return opened[0]

    monkeypatch.setattr(SessionStore, "open_to_read", slowly)
    forking = asyncio.create_task(_fork(parent, "f"))
    assert await asyncio.to_thread(begun.wait, 5)
    forking.cancel()
    asyncio.get_running_loop().call_later(0.05, goes_on.set)
    with pytest.raises(asyncio.CancelledError):
        await forking
    await wait_until(lambda: opened, what="the file to be opened")
    reader = try_fast(parent, eligible=True).lease
    assert reader is not None
    reader.finish(source_released=True)
    assert not fork_target_path(parent, "f").exists()


@pytest.mark.parametrize("name", ["/../../b/x", "\\..\\x", "x:stream"])
async def test_a_name_with_a_folder_part_is_refused(parent, name):
    before = sorted(parent.parent.rglob("*.kohakutr*"))
    with pytest.raises(InvalidRequestError, match="Invalid fork name"):
        await _fork(parent, name)
    assert {*parent.parent.rglob("*.kohakutr*")} <= {*before}


async def test_a_file_that_is_there_is_not_written_over(parent):
    existing = fork_target_path(parent, "existing")
    existing.write_text("x")
    with pytest.raises(ConflictError):
        await _fork(parent, "existing")
    assert existing.read_text() == "x"


@pytest.mark.parametrize(
    "kind, args, kept",
    [
        (None, None, ["hi"]),
        ("drop_trailing", None, []),
        ("edit_user_message", {"content": "new"}, ["new"]),
    ],
)
async def test_the_fork_says_what_was_asked_of_it(parent, kind, args, kept):
    await _fork(parent, "f", kind, args)
    assert _said(fork_target_path(parent, "f"), "user_message") == kept
    assert _said(parent, "user_message") == ["hi"]


@pytest.mark.parametrize(
    "kind, args, event",
    [
        ("edit_user_message", {"content": "x"}, "assistant_tool_calls"),
        ("edit_user_message", {}, "user_message"),
        ("inject_user_message", {}, "user_message"),
        ("inject_tool_result", {"tool_call_id": "x", "output": "y"}, "user_message"),
        ("inject_tool_result", {}, "assistant_tool_calls"),
        ("ghost_op", None, "user_message"),
    ],
)
def test_a_change_that_does_not_fit_is_refused(kind, args, event):
    with pytest.raises(InvalidRequestError):
        mutation_from_payload(kind, args, {"type": event})


@pytest.mark.parametrize(
    "asked, kept",
    [
        ({"at_turn": 1, "branch": 1}, ["one"]),
        ({"at_turn": 1, "branch": 2}, ["one", "two"]),
        ({"at_turn": 1}, ["one", "two"]),
        ({"at_turn": 2, "agent": "alice"}, ["one", "two", "three"]),
    ],
)
async def test_a_fork_behind_a_turn_ends_with_the_version_shown(tmp_path, asked, kept):
    path = tmp_path / "parent.kohakutr"
    with contextlib.closing(SessionStore(str(path))) as store:
        store.init_meta("p", "agent", "/p", "/w", ["alice"])
        for said, turn, branch in (("one", 1, 1), ("two", 1, 2), ("three", 2, 1)):
            at = {"turn_index": turn, "branch_id": branch}
            store.append_event("alice", "text", {"content": said}, **at)
    made = await fork_session_handler(path, **asked)
    assert _said(made["path"], "text") == kept
