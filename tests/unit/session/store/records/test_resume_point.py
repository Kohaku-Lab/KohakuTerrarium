"""When a closed session says that it may go on from its last checkpoint as it is."""

from contextlib import closing
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle import handle as handle_module
from kohakuterrarium.session.store.records.resume_point import (
    POINT_KEY,
    stage_point,
    text_messages,
)

MESSAGES = [
    {"role": "user", "content": "question"},
    {"role": "assistant", "content": "answer"},
]
BRANCH = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
COMPACT = {"compact_count": 0, "last_compact_time": 0.0}


@pytest.fixture
def turn(open_store):
    """A store after one whole turn, ready to publish a point when it closes."""
    store = open_store()
    store.init_meta("point", "agent", "/unused", "", ["plain"])
    # A point needs to know the last turn, which is read from here on.
    assert store.max_branch_id("plain", 1) == 0
    for kind, message in zip(("user_message", "assistant_message"), MESSAGES):
        store.append_event("plain", kind, {"content": message["content"]}, **BRANCH)
    store.flush()
    store.save_branch_snapshot(
        "plain",
        MESSAGES,
        branch=BRANCH,
        watermark=store.global_max_event_id,
        compact_state=COMPACT,
    )
    stage_point(store, "plain", MESSAGES, BRANCH, COMPACT)
    return store


def _published(store):
    """The point that the store leaves in the file."""
    store.close(update_status=False)
    with closing(SessionStore.open_readonly(store.path)) as reader:
        return reader.state.get(POINT_KEY)


def _output(store, **agent):
    given = {
        "config": AgentConfig(name="plain"),
        "plugins": PluginManager(),
        "executor": Executor(),
        "has_pending_mid_turn_inputs": False,
        "_turn_index": 1,
        "_branch_id": 1,
        "_parent_branch_path": [],
    }
    return SessionOutput("plain", store, SimpleNamespace(**{**given, **agent}))


def _end_turn(output, messages=MESSAGES, state=None):
    output._persist_turn_snapshot(messages, BRANCH, state or {}, COMPACT)


# ── at the end of a turn ──────────────────────────────────────────


@pytest.mark.parametrize(
    "fails", [None, "save_branch_snapshot", "save_state", "flush_or_hold"]
)
def test_only_a_turn_saved_whole_is_published(turn, monkeypatch, fails):
    def fail(*args, **kwargs):
        raise OSError("snapshot write failed")

    with monkeypatch.context() as failing:
        if fails is not None:
            failing.setattr(turn, fails, fail)
        other = [{"role": "user", "content": "different unsaved context"}]
        _end_turn(_output(turn), other, {"turn_count": 1})
    assert (_published(turn) is not None) == (fails is None)


@pytest.mark.parametrize("runtime", ["plugin", "running", "pending", "undelivered"])
def test_a_turn_with_more_than_text_is_not_published(turn, runtime):
    output = _output(turn, has_pending_mid_turn_inputs=runtime == "undelivered")
    agent = output._agent
    if runtime == "plugin":
        agent.plugins.register(SimpleNamespace(name="custom-runtime", priority=50))
    elif runtime != "undelivered":
        agent.executor.job_store.register(
            JobStatus(
                job_id="unfinished",
                type_name="background",
                job_type=JobType.TOOL,
                state=JobState(runtime),
            )
        )
    _end_turn(output)
    assert _published(turn) is None


@pytest.mark.parametrize("saved_before", [False, True])
@pytest.mark.parametrize("failure", ["processing_error", "interrupt", "not_recorded"])
async def test_a_failed_or_interrupted_turn_is_not_published(
    turn, monkeypatch, failure, saved_before
):
    def fail_append(*args, **kwargs):
        raise OSError("event write failed")

    output = _output(turn)
    if saved_before:
        _end_turn(output)
    with monkeypatch.context() as failing:
        if failure == "not_recorded":
            failing.setattr(turn, "append_event", fail_append)
        output.on_activity(failure, "[plain] stopped")
        await output.drain()
    if not saved_before:
        _end_turn(output)
    assert _published(turn) is None


@pytest.mark.parametrize("unsupported", ["compact", "cutoff", "path", "last_turn"])
def test_a_checkpoint_that_is_not_plain_is_not_published(turn, unsupported):
    branch, compact = dict(BRANCH), dict(COMPACT)
    if unsupported == "compact":
        compact["compact_count"] = 1
    elif unsupported == "cutoff":
        branch["context_cutoff_event_id"] = 1
    elif unsupported == "path":
        branch = {}
    else:
        turn._branch_maxima.clear()
    stage_point(turn, "plain", MESSAGES, branch, compact)
    assert _published(turn) is None


# ── between the turn and the close ────────────────────────────────


@pytest.mark.parametrize(
    ("agent", "data"),
    [("plain", {}), ("plain", {"event_id": 1}), ("other", {})],
    ids=["later", "low-id", "other-agent"],
)
def test_what_is_written_after_the_turn_takes_the_point_back(turn, agent, data):
    tag = {"turn_index": 1, "branch_id": 1}
    turn.append_event(agent, "tool_result", {"output": "late", **data}, **tag)
    assert _published(turn) is None


@pytest.mark.parametrize(("at", "stays"), [(1, True), (2, False)])
def test_the_times_of_hooks_change_no_conversation(turn, at, stays):
    said = turn.global_max_event_id
    tag = {"turn_index": at, "branch_id": 7}
    turn.append_event("plain", "plugin_hook_timing", {"hook": "on_stop"}, **tag)
    timed = turn.global_max_event_id
    assert turn.max_branch_id("plain", at) == 7
    point = _published(turn)
    assert (point is not None) == stays
    if stays:
        assert (point["watermark"], point["closed_event_id"]) == (said, timed)
        assert timed > said


@pytest.mark.parametrize("reset", ["index", "counters"])
def test_a_history_rewritten_in_place_is_not_published(turn, reset):
    turn.events["plain:e000000"] = {
        "type": "user_message",
        "content": "rewritten",
        "event_id": 1,
        "turn_index": 2,
        "branch_id": 7,
    }
    if reset == "index":
        turn._branch_maxima.clear()
    else:
        turn._restore_event_counters()
    assert _published(turn) is None


@pytest.mark.parametrize(
    ("table", "key", "value"),
    [
        ("meta", "agents", ["plain", "other"]),
        ("meta", "config_type", "terrarium"),
        ("state", "plain:open_text", "unfinished"),
        ("state", "plain:triggers", [{"type": "timer"}]),
        ("state", "plain:snapshot_event_id", 0),
    ],
    ids=["two-agents", "graph", "open-text", "triggers", "other-checkpoint"],
)
def test_a_session_that_holds_more_is_not_published(turn, table, key, value):
    getattr(turn, table)[key] = value
    assert _published(turn) is None


@pytest.mark.parametrize("failure", ["flush", "counter"])
def test_a_close_that_failed_publishes_nothing(turn, monkeypatch, failure):
    def fail_close():
        raise OSError("final flush failed")

    if failure == "flush":
        monkeypatch.setattr(turn._flush, "close", fail_close)
    else:
        monkeypatch.setattr(handle_module, "persist_event_counter", lambda *_: False)
    assert _published(turn) is None


def test_a_reader_leaves_the_point_and_a_writer_uses_it_up(turn, open_store):
    point = _published(turn)
    assert point["path"] == [[1, 1]]
    assert _published(turn) == point
    writer = open_store()
    assert writer._resume_point == point
    assert writer.state.get(POINT_KEY) is None
    raw = {"type": "user_message", "content": "raw mutation"}
    writer.events["plain:e000000"] = raw
    assert _published(writer) is None


# ── messages that a point may stand for ───────────────────────────

_CALL = {
    "id": "call-1",
    "type": "function",
    "function": {"name": "echo", "arguments": "{}"},
}
_CALLS = {"role": "assistant", "content": None, "tool_calls": [_CALL]}
_RESULT = {"role": "tool", "content": "saved output", "tool_call_id": "call-1"}


def _assistant(content, **fields):
    return [{"role": "assistant", "content": content, **fields}]


@pytest.mark.parametrize(
    ("messages", "plain"),
    [
        pytest.param([_CALLS, _RESULT], True, id="answered-call"),
        pytest.param([_CALLS], False, id="open-call"),
        pytest.param([_CALLS, _RESULT, _CALLS], False, id="call-twice"),
        pytest.param([_RESULT], False, id="result-without-call"),
        pytest.param([], False, id="empty"),
        pytest.param(None, False, id="none"),
        pytest.param([None], False, id="no-message"),
        pytest.param([{"role": "unknown", "content": "x"}], False, id="role"),
        pytest.param(
            [{"role": "user", "content": "x", "tool_calls": [{"id": "x"}]}],
            False,
            id="call-of-the-user",
        ),
        pytest.param(_assistant("x", reasoning_content="c"), False, id="reasoning"),
        pytest.param(_assistant(None, tool_calls=[1]), False, id="call-no-dict"),
        pytest.param(_assistant(None, tool_calls=[{"id": ""}]), False, id="call-no-id"),
        pytest.param(_assistant("x", tool_calls=1), False, id="calls-no-list"),
        pytest.param(
            _assistant([{"type": "text", "text": "x"}]), False, id="content-parts"
        ),
        pytest.param(
            _assistant("x", metadata={"tool_result_phase": "pending"}),
            False,
            id="pending-result",
        ),
        pytest.param(
            _assistant("[Previous context summary (compact round 1)] summary"),
            False,
            id="summary",
        ),
    ],
)
def test_only_whole_text_messages_are_plain(messages, plain):
    assert text_messages(messages) is plain
