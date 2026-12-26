"""Forking a saved session at one of its events."""

import contextlib

import pytest

from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.fork import (
    fork_session_handler,
    fork_target_path,
    mutation_from_payload,
)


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
