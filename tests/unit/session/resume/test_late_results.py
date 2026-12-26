"""Results of background tools that arrived in another branch than their call."""

import pytest

from tests.helpers.sessions.older_conversations import save_checkpoint, save_whole
from tests.helpers.sessions.saved_lines import save_on
from kohakuterrarium.core.compact.manager import CompactConfig, CompactManager
from kohakuterrarium.core.controller.context import format_events_for_context
from kohakuterrarium.core.conversation.elide import ELISION_MARKER, TOOL_FEEDBACK_KIND
from kohakuterrarium.core.events import create_tool_complete_event
from kohakuterrarium.session.conversation.chosen import persist_branch_view
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
)
from kohakuterrarium.session.conversation.older.tagging import (
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.resume.resume import inject_saved_state

# The answer of older versions to a call that goes on in the background.
_BG_PLACEHOLDER = (
    "Running in background — task delegated. Its result comes to you by itself: go "
    "on with other work or end your response."
)

VIEW = {1: 1, 2: 2}


def add(store, kind, turn, branch, **data):
    above = [(t, VIEW.get(t, 1)) for t in range(1, turn)]
    _, number = store.append_event(
        "alice", kind, data, turn_index=turn, branch_id=branch, parent_branch_path=above
    )
    return number


def start_and_leave(store, *outputs):
    """Call ``slowbg`` in turn 1, go on in 2/2; its results arrive in 2/1."""
    calls = [
        {
            "id": f"b{index}",
            "type": "function",
            "function": {"name": "slowbg", "arguments": "{}"},
        }
        for index in range(1, len(outputs) + 1)
    ]
    add(store, "user_message", 1, 1, content="start bg")
    add(store, "assistant_tool_calls", 1, 1, tool_calls=calls)
    for index in range(1, len(outputs) + 1):
        ids = {"call_id": f"slowbg_{index}", "tool_call_id": f"b{index}"}
        add(store, "tool_call", 1, 1, name="slowbg", **ids)
    add(store, "user_message", 2, 2, content="second")
    add(store, "text_chunk", 2, 2, content="t2-sibling", chunk_seq=0)
    for index, output in enumerate(outputs, 1):
        job = f"slowbg_{index}"
        last = add(
            store, "tool_result", 2, 1, name="slowbg", call_id=job, output=output
        )
    persist_branch_view(store, "alice", VIEW)
    store.state["alice:snapshot_event_id"] = last
    return calls


@pytest.mark.parametrize(
    "content, metadata, final",
    [
        ("RESULT", {}, True),
        ("", {}, True),
        (f"head\n… {ELISION_MARKER} — 400 chars", {"tool_results_elided": True}, True),
        (_BG_PLACEHOLDER, {}, False),
        (f"[slowbg] {_BG_PLACEHOLDER}", {}, False),
        (
            "[slowbg] Promoted to background. Result arrives in a later turn.",
            {},
            False,
        ),
        (
            f"[slowbg] {_BG_PLACEHOLDER}\n… {ELISION_MARKER} — 400 chars",
            {"tool_results_elided": True},
            False,
        ),
        (
            "dispatch accepted",
            {"job_id": "slowbg_1", "tool_result_phase": "pending"},
            False,
        ),
        (
            f"[slowbg] {_BG_PLACEHOLDER}",
            {"job_id": "slowbg_1", "tool_result_phase": "final"},
            True,
        ),
    ],
    ids=[
        "final",
        "empty",
        "elided",
        "bare-ack",
        "native-ack",
        "promoted-ack",
        "elided-ack",
        "typed-ack",
        "final-that-reads-like-an-ack",
    ],
)
def test_a_snapshot_is_replayed_only_when_it_lacks_the_result(
    store, bare_creature, content, metadata, final
):
    elided = metadata.get("tool_results_elided")
    output = content if final and not elided else "RESULT"
    calls = start_and_leave(store, output)
    result = {"role": "tool", "tool_call_id": "b1", "name": "slowbg"}
    save_whole(
        store,
        "alice",
        [
            {"role": "user", "content": "start bg"},
            {"role": "assistant", "content": "", "tool_calls": calls},
            {**result, "content": content, "metadata": metadata},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": "t2-sibling"},
            {"role": "assistant", "content": "ONLY IN THE SNAPSHOT"},
        ],
    )
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    said = ["start bg", "", content if final else output, "second", "t2-sibling"]
    assert creature.shown == said + ["ONLY IN THE SNAPSHOT"] * final
    (tool,) = [m for m in creature.messages if m["role"] == "tool"]
    assert (tool["tool_call_id"], tool["name"]) == ("b1", "slowbg")


@pytest.mark.parametrize("batched", [False, True])
@pytest.mark.parametrize("kind", ["legacy", "typed", "elided", "typed-by-the-user"])
def test_results_given_as_a_user_message_count_when_marked(
    store, bare_creature, batched, kind
):
    start_and_leave(store, "RESULT 1", "RESULT 2")
    events = [
        create_tool_complete_event(
            job_id=f"slowbg_{n}", content=f"RESULT {n}", exit_code=0
        )
        for n in (1, 2)
    ]
    snapshot = []
    for group in [events] if batched else [[event] for event in events]:
        content, metadata = format_events_for_context(group), {}
        if kind != "typed-by-the-user":
            metadata["kind"] = TOOL_FEEDBACK_KIND
        if kind in ("typed", "elided"):
            metadata["tool_result_phase"] = "final"
            metadata["job_ids"] = [event.job_id for event in group]
        if kind == "elided":
            metadata["tool_results_elided"] = True
            content = f"head\n… {ELISION_MARKER} — 400 chars dropped"
        snapshot.append({"role": "user", "content": content, "metadata": metadata})
    snapshot.append({"role": "assistant", "content": "ONLY IN THE SNAPSHOT"})
    save_whole(store, "alice", snapshot)
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    if kind == "typed-by-the-user":
        assert creature.shown[2:4] == ["RESULT 1", "RESULT 2"]
    else:
        assert creature.shown == [message["content"] for message in snapshot]


def _told(how: str, output: str) -> list[dict]:
    line, metadata = f"[Tool slowbg_1 completed]\n{output}", {"origin_known": False}
    if how == "by name":
        line = output
        metadata |= {"kind": TOOL_FEEDBACK_KIND, "job_ids": ["slowbg_1"]}
    message = {"role": "user", "content": line, "metadata": metadata}
    return [] if how == "never" else [message]


@pytest.mark.parametrize("native", [True, False], ids=["native", "in text"])
@pytest.mark.parametrize("has_ended", [True, False])
@pytest.mark.parametrize("how", ["never", "by name", "in words"])
def test_a_result_that_an_earlier_version_did_not_tell_is_told_once(
    store, bare_creature, native, has_ended, how
):
    """Those took the word that a call goes on for its end, and a kill lost the end."""
    word = (
        "[slowbg running in background as job slowbg_1. The result will arrive as a "
        "separate message.]"
    )
    call = {"id": "b1", "type": "function"}
    call["function"] = {"name": "slowbg", "arguments": "{}"}
    asked = {"role": "assistant", "content": "Now."}
    said = {"role": "user", "content": f"{word}\n\n[Tool other completed]\nx"}
    said["metadata"] = {"kind": TOOL_FEEDBACK_KIND, "job_ids": ["other"]}
    ids = {"call_id": "slowbg_1"}
    if native:
        ids["tool_call_id"] = "b1"
        asked["tool_calls"] = [call]
        said = {"role": "tool", "tool_call_id": "b1", "name": "slowbg", "content": word}
        said["metadata"] = {"job_id": "slowbg_1", "tool_result_phase": "final"}
    add(store, "user_message", 1, 1, content="start bg")
    add(store, "tool_call", 1, 1, name="slowbg", **ids)
    if has_ended:
        add(store, "tool_result", 1, 1, name="slowbg", call_id="slowbg_1", output="END")
    add(store, "text_chunk", 1, 1, content="later", chunk_seq=0)
    answer = {"role": "assistant", "content": "later"}
    start = {"role": "user", "content": "start bg"}
    messages = [start, asked, said, *_told(how, "END" * has_ended), answer]
    save_on(store, "alice", messages, [(1, 1)])
    for _ in range(2):
        creature = bare_creature()
        inject_saved_state(creature, store, "alice")
        assert str(creature.shown).count("END") == has_ended
        assert len(creature.shown) == len(messages) + (
            how == "never" and has_ended and not native
        )
        save_on(store, "alice", creature.messages, [(1, 1)])


def test_a_sub_agent_whose_call_only_the_answer_names_takes_no_other_result_along(
    store, bare_creature
):
    """2.2 wrote the id of such a call only into the answer that made it."""
    calls = [
        {
            "id": number,
            "type": "function",
            "function": {"name": name, "arguments": "{}"},
        }
        for number, name in (("c1", "explore"), ("c2", "slowbg"))
    ]
    message = {"role": "assistant", "content": "Now.", "tool_calls": calls}
    ids = {"call_id": "slowbg_1"}
    add(store, "user_message", 1, 1, content="start")
    add(store, "assistant_round_start", 1, 1)
    add(store, "text_chunk", 1, 1, content="Now.", chunk_seq=0)
    add(store, "subagent_call", 1, 1, name="explore", job_id="agent_1", task="look")
    add(store, "tool_call", 1, 1, name="slowbg", tool_call_id="c2", **ids)
    add(store, "assistant_message", 1, 1, message=message)
    add(store, "tool_result", 1, 1, name="slowbg", output="SEEN", **ids)
    add(store, "assistant_round_start", 1, 1)
    add(store, "text_chunk", 1, 1, content="half", chunk_seq=0)
    add(store, "subagent_result", 1, 1, name="explore", job_id="agent_1", output="END")
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    assert creature.shown == ["start", "Now.", "END", "SEEN", "half"]


def summarize(store, up_to, branch, path=None, results=None):
    summary = {"replaced_from_event_id": 1, "replaced_to_event_id": up_to}
    if path is not None:
        summary["compact_path"] = path
    if results is not None:
        summary["compact_result_event_ids"] = results
    add(store, "compact_complete", 2, branch, summary="SUMMARY", **summary)


CALL, RESULT = 3, 6


@pytest.mark.parametrize(
    "summary, view, missing, summarized",
    [
        ((RESULT, 1, [[1, 1], [2, 1]]), {1: 1, 2: 1}, False, True),
        ((CALL - 1, 1, [[1, 1], [2, 1]]), {1: 1, 2: 1}, True, True),
        ((CALL, 1, [[1, 1], [2, 1]]), {1: 1, 2: 1}, True, True),
        ((RESULT, 1, [[1, 1], [2, 2]]), {1: 1, 2: 1}, True, False),
        ((RESULT, 1), {1: 1, 2: 1}, False, True),
        ((RESULT, 2, [[1, 1], [2, 2]], [RESULT]), VIEW, False, True),
        ((RESULT, 2, [[1, 1], [2, 2]], []), VIEW, True, True),
    ],
    ids=[
        "both",
        "neither",
        "the-call-only",
        "of-a-sibling",
        "without-a-path",
        "result-of-the-sibling",
        "result-came-later",
    ],
)
def test_a_summary_stands_for_the_results_it_covers(
    store, summary, view, missing, summarized
):
    start_and_leave(store, "RESULT")
    summarize(store, *summary)
    events = store.get_events("alice")
    assert [events[CALL - 1]["type"], events[RESULT - 1]["type"]] == [
        "tool_call",
        "tool_result",
    ]
    snapshot = [{"role": "assistant", "content": "SNAPSHOT_SUMMARY"}]
    assert snapshot_needs_settled_tool_replay(events, view, snapshot) is missing
    replayed = replay_with_settled_tools(events, branch_view=view, resumable=True)
    paired = [
        (call["id"], after["tool_call_id"], after["content"])
        for message, after in zip(replayed, replayed[1:])
        for call in message.get("tool_calls", [])
    ]
    assert paired == ([("b1", "b1", "RESULT")] if missing else [])
    assert sum(m["role"] == "tool" for m in replayed) == len(paired)
    assert any(m.get("content") == "SUMMARY" for m in replayed) is summarized


def test_a_summary_covers_a_repeated_result_and_no_different_one(store):
    start_and_leave(store, "RESULT")
    job = {"name": "slowbg", "call_id": "slowbg_1"}
    add(store, "tool_result", 2, 1, output="RESULT", **job)
    summarize(store, RESULT, 2, [[1, 1], [2, 2]], [RESULT])
    snapshot = [{"role": "assistant", "content": "SNAPSHOT_SUMMARY"}]
    for new, shown in ((None, []), ("DIFFERENT", ["DIFFERENT"])):
        if new is not None:
            add(store, "tool_result", 2, 1, output=new, **job)
        events = store.get_events("alice")
        needed = snapshot_needs_settled_tool_replay(events, VIEW, snapshot)
        assert needed is bool(shown)
        replayed = replay_with_settled_tools(events, branch_view=VIEW, resumable=True)
        assert [m["content"] for m in replayed if m["role"] == "tool"] == shown


@pytest.mark.parametrize("named", [False, True])
def test_one_result_cannot_stand_for_two_calls_with_the_same_id(store, named):
    start_and_leave(store, "RESULT 1")
    second = {"name": "slowbg", "call_id": "slowbg_2"}
    add(store, "tool_call", 2, 2, tool_call_id="b1", **second)
    add(store, "user_message", 3, 1, content="third")
    add(store, "tool_result", 3, 1, output="RESULT 2", **second)

    def result(number):
        message = {"role": "tool", "tool_call_id": "b1", "content": f"RESULT {number}"}
        return message | ({"metadata": {"job_id": f"slowbg_{number}"}} if named else {})

    events, view = store.get_events("alice"), {**VIEW, 3: 1}
    assert snapshot_needs_settled_tool_replay(events, view, [result(1)])
    both = snapshot_needs_settled_tool_replay(events, view, [result(1), result(2)])
    assert both is not named


def test_a_replayed_result_is_shortened_when_the_context_is_crowded(
    store, bare_creature
):
    start_and_leave(store, "payload " * 3000)
    save_whole(store, "alice", [{"role": "user", "content": "stale"}])
    store.state["alice:snapshot_branch"] = {
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": [(1, 1)],
    }
    events = store.get_events("alice")
    compact = CompactManager(CompactConfig(max_tokens=100, threshold=0.8))
    creature = bare_creature(compact, elide=True)
    inject_saved_state(creature, store, "alice")
    (tool,) = [m for m in creature.messages if m["role"] == "tool"]
    assert ELISION_MARKER in tool["content"]
    assert tool["metadata"]["tool_results_elided"] is True
    assert creature.at == (2, 2, [(1, 1)])
    assert creature._pending_resume_events == store.get_resumable_events("alice")
    assert store.get_events("alice") == events


def _call(turn: int, job: str, call_id: str = "c") -> tuple:
    ids = {"tool_call_id": call_id} if call_id else {}
    return "tool_call", turn, {"name": "slowbg", "call_id": job, **ids}


def _end(turn: int, job: str, output: str = "END") -> tuple:
    return "tool_result", turn, {"name": "slowbg", "call_id": job, "output": output}


def _said(kind: str, turn: int, content: str) -> tuple:
    return kind, turn, {"content": content}


_GONE = "Interrupted: Interrupted by session resume"


@pytest.mark.parametrize(
    ("events", "saved_at", "shown"),
    [
        (
            [
                _said("user_message", 1, "start"),
                _call(1, "one"),
                _said("text", 1, "it runs"),
                _said("user_input_injected", 1, "more"),
                _end(1, "one"),
                _said("text", 1, "busy"),
            ],
            None,
            ["start", "", "END", "it runs", "more", "busy"],
        ),
        (
            [
                _said("user_message", 1, "start"),
                _call(1, "one"),
                _said("user_message", 2, "more"),
            ],
            None,
            ["start", "", _GONE, "more"],
        ),
        (
            [
                _said("user_message", 1, "start"),
                _call(1, "one"),
                _said("user_message", 2, "again"),
                _call(2, "two"),
                _said("user_input_injected", 2, "more"),
                _end(2, "two"),
            ],
            None,
            ["start", "", _GONE, "again", "", "END", "more"],
        ),
        (
            [
                _said("user_message", 1, "start"),
                _said("text", 1, "[/slowbg][slowbg/]"),
                _call(1, "one", ""),
                _end(1, "one"),
                _said("user_message", 2, "more"),
            ],
            3,
            ["start", "[/slowbg][slowbg/]", "[Tool one completed]\nEND", "more"],
        ),
    ],
    ids=[
        "behind a message of its turn",
        "never ended",
        "two calls with one id",
        "in text, after the checkpoint",
    ],
)
def test_a_session_cut_off_anywhere_has_each_call_with_its_result(
    store, bare_creature, events, saved_at, shown
):
    for kind, turn, data in events:
        above = [(before, 1) for before in range(1, turn)]
        store.append_event(
            "alice", kind, data, turn_index=turn, branch_id=1, parent_branch_path=above
        )
    if saved_at is not None:
        asked, answered = events[0][2]["content"], events[1][2]["content"]
        metadata = {"turn_index": 1, "branch_id": 1}
        save_checkpoint(
            store,
            "alice",
            [
                {"role": "user", "content": asked, "metadata": metadata},
                {"role": "assistant", "content": answered},
            ],
            branch={**metadata, "parent_branch_path": []},
            watermark=saved_at,
        )
    creature = bare_creature()
    inject_saved_state(creature, store, "alice")
    assert creature.shown == shown
