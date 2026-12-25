"""When a conversation is compacted, and the life of one compaction to its end."""

import asyncio
import threading
import time
import types

import pytest

from kohakuterrarium.core.compact import manager as manager_module
from kohakuterrarium.core.compact import round as round_module
from kohakuterrarium.core.compact import splice as splice_module
from kohakuterrarium.core.compact.carry import CARRIED
from kohakuterrarium.core.compact.config import CompactConfig, compact_config
from kohakuterrarium.core.compact.manager import CompactManager
from kohakuterrarium.core.compact.window import note_request, record_prompt_usage
from kohakuterrarium.core.compact.words import without_words, words_in
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import ELISION_MARKER
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.token_ledger import ledger_for
from kohakuterrarium.session.store import SessionStore

from tests.helpers.protocols.compact_protocol import (
    CompactState,
    compact_successors,
    exercise_compact_trace,
)
from tests.helpers.protocols.edge_cover import edge_cover


class _Router:
    """What the user's displays are told."""

    def __init__(self):
        self.told = []

    def notify_activity(self, kind, text, metadata=None):
        self.told.append((kind, metadata))

    @property
    def kinds(self):
        return [kind for kind, _ in self.told]

    @property
    def ends(self):
        return [(kind, m.get("reason")) for kind, m in self.told if kind in _ENDS]


_ENDS = ("compact_complete", "compact_skipped")
_DONE = [("compact_complete", None)]


class _Writer:
    """Writes ``text`` as the summary after ``meanwhile`` happened."""

    def __init__(self, text="SUMMARY", meanwhile=None):
        self.text = text
        self.meanwhile = meanwhile
        self.asked = []

    async def chat(self, messages, **kwargs):
        self.asked.append(messages[-1]["content"])
        if self.meanwhile is not None and (going_on := self.meanwhile()):
            await going_on
        yield self.text


class _Plugins:
    def __init__(self, proceed=True):
        self.proceed = proceed
        self.ended = 0

    async def should_proceed(self, hook, **kwargs):
        return self.proceed

    async def notify(self, hook, **kwargs):
        self.ended += 1


def _conversation(turns=10, tool_results=False):
    conv = Conversation()
    conv.append("system", "sys")
    _more(conv, range(turns), tool_results)
    return conv


def _more(conv, numbers, tool_results=False):
    for number in numbers:
        turn = {"turn_index": number + 1, "branch_id": 1}
        conv.append("user", f"u{number}", metadata=turn)
        calls = [_call(f"c{number}")] if tool_results else None
        conv.append("assistant", f"a{number}", tool_calls=calls)
        if tool_results:
            text = f"result {number} " + "Z" * 1000
            conv.append("tool", text, tool_call_id=f"c{number}")


def _call(name):
    function = {"name": "bash", "arguments": "{}"}
    return {"id": name, "type": "function", "function": function}


def _manager(conv, llm=None, *, store=None, plugins=None, agent=None, **config):
    manager = CompactManager(CompactConfig(**config))
    manager._controller = types.SimpleNamespace(conversation=conv)
    manager._llm = llm or _Writer()
    manager._output_router = _Router()
    manager._session_store = store
    manager._plugins = plugins
    manager._agent_name = "alice"
    manager._agent = agent
    return manager


async def _compact(manager):
    assert manager.trigger_compact()
    await manager.wait_for_current()
    return manager._output_router


def _answered(manager, tokens):
    """The model answered a request of ``tokens`` with an empty message."""
    host = manager._controller
    note_request(host)
    reply = host.conversation.append("assistant", "")
    record_prompt_usage(host, reply, {"prompt_tokens": tokens})


def _texts(conv, role="user"):
    return [m.content for m in conv.get_messages() if m.role == role]


@pytest.fixture
def store(tmp_path):
    """The log of ten turns, an answer each."""
    store = SessionStore(tmp_path / "s.kohakutr")
    for turn in range(1, 11):
        _record_turn(store, turn)
    yield store
    store.close()


def _record_turn(store, turn, kinds=("user_message", "text_chunk")):
    path = [(before, 1) for before in range(1, turn)]
    for kind in kinds:
        store.append_event(
            "alice", kind, {}, turn_index=turn, branch_id=1, parent_branch_path=path
        )


def _agent(turn=10):
    path = [(before, 1) for before in range(1, turn)]
    return types.SimpleNamespace(
        _turn_index=turn, _branch_id=1, _parent_branch_path=path
    )


@pytest.mark.parametrize(
    "trace",
    [
        pytest.param(trace, id="-".join(trace))
        for trace in edge_cover(CompactState(), compact_successors)
    ],
)
async def test_compact_model_conformance(tmp_path, monkeypatch, trace):
    await exercise_compact_trace(tmp_path, monkeypatch, trace)


class TestWhen:
    @pytest.mark.parametrize(
        "window,at_most,starts,aims",
        [
            (1_000_000, None, 800_000, 500_000),
            (1_000_000, 100_000, 100_000, 50_000),
            (100_000, 400_000, 80_000, 50_000),
        ],
    )
    def test_the_smaller_of_share_and_number_counts(
        self, window, at_most, starts, aims
    ):
        manager = _manager(_conversation(), max_tokens=window, at_most=at_most)
        _answered(manager, starts - 100)
        assert not manager.should_compact()
        _answered(manager, starts)
        assert manager.should_compact()
        assert manager.config.aims_at == aims

    async def test_what_no_compaction_removes_is_not_compacted_every_turn(self):
        # The tools and the system prompt alone are larger than ``at_most``.
        manager = _manager(_conversation(), at_most=1000, cooldown_seconds=0)
        _answered(manager, 6000)
        assert (await _compact(manager)).ends == _DONE
        for tokens, due in ((5000, False), (7000, False), (7500, True)):
            _answered(manager, tokens)
            assert manager.should_compact() is due

    async def test_the_size_of_a_request_from_before_it_starts_no_other(self):
        """The answer to it comes when the summary is already in place."""
        conv = _conversation()
        manager = _manager(conv, max_tokens=10_000, cooldown_seconds=0)
        note_request(manager._controller)
        await _compact(manager)
        reply = conv.append("assistant", "late")
        record_prompt_usage(manager._controller, reply, {"prompt_tokens": 9_000})
        assert not manager.should_compact()

    async def test_what_no_message_shows_belongs_to_the_history(self):
        """The thinking of a model is sent again with its answers. Counted as something
        that stays, a session of few and long turns is never compacted."""
        conv = _conversation(turns=0)
        for number in range(8):
            _more(conv, [number])
            conv.append("assistant", "x" * 12_000)
        manager = _manager(conv, max_tokens=80_000)
        _answered(manager, 69_000)
        assert manager.should_compact()
        assert (await _compact(manager)).ends == _DONE

    @pytest.mark.parametrize("ago,due", [(0, False), (3600, True), (-86_400, True)])
    def test_the_cooldown_ends_also_when_the_clock_was_set_back(self, ago, due):
        manager = _manager(_conversation(), max_tokens=1000)
        manager._last_compact_time = time.time() - ago
        _answered(manager, 900)
        assert manager.should_compact() is due

    async def test_the_user_may_compact_what_does_not_compact_itself(self):
        manager = _manager(_conversation(), enabled=False, max_tokens=1000)
        _answered(manager, 900)
        manager.compact_if_due()
        assert not manager.is_compacting
        assert (await _compact(manager)).ends == _DONE

    async def test_a_failed_summary_is_not_asked_for_again_at_every_round(self):
        writer = _Writer(text="")
        manager = _manager(_conversation(), writer, max_tokens=1000)
        _answered(manager, 900)
        for _ in range(3):
            manager.compact_if_due()
            await manager.wait_for_current()
        assert len(writer.asked) == 1
        await _compact(manager)
        assert len(writer.asked) == 2

    def test_a_conversation_too_short_to_cut_tells_nothing_at_every_round(self):
        manager = _manager(_conversation(turns=1), max_tokens=1000)
        _answered(manager, 900)
        for _ in range(3):
            manager.compact_if_due()
        assert not manager.trigger_compact()
        assert manager.skip_reason == "too_short"
        assert manager._output_router.told == []


@pytest.mark.parametrize(
    "stated,window,then,counts",
    [
        ({}, 200_000, 100_000, 100_000),
        ({"max_tokens": None}, 200_000, 400_000, 400_000),
        ({"max_tokens": 50_000}, 200_000, 100_000, 50_000),
        ({"max_tokens": 50_000}, 200_000, 30_000, 30_000),
    ],
)
def test_a_stated_window_holds_for_the_next_model_too(stated, window, then, counts):
    manager = CompactManager(compact_config(stated, window))
    manager.use_model(object(), then)
    assert manager.config.max_tokens == counts


class TestSummary:
    async def test_the_writer_is_told_how_the_conversation_goes_on(self):
        conv = _conversation(tool_results=True)
        for _ in range(4):
            conv.append("assistant", "more")
        # Half of the messages stay: a cut that would fall on a tool result.
        manager = _manager(conv, keep_recent_turns=99)
        await _compact(manager)
        summarized, after = manager._llm.asked[0].split("the conversation goes on")
        assert "a5" in after and "a5" not in summarized
        assert _texts(conv, "assistant").count("a5") == 1

    async def test_a_fact_the_next_summary_leaves_out_is_carried_over(self):
        conv = _conversation()
        writer = _Writer("### Key Facts\n- Serial K12179\n- Valve 4002 EUR")
        manager = _manager(conv, writer)
        await _compact(manager)
        assert CARRIED not in conv.get_messages()[1].content
        _more(conv, range(10, 20))
        writer.text = "### Key Facts\n- Valve 4002 EUR"
        router = await _compact(manager)
        second = conv.get_messages()[1].content
        assert "K12179" in second.split(CARRIED)[1]
        assert second.count("4002 EUR") == 1
        assert router.told[-1][1]["summary"] in second

    async def test_a_carried_list_keeps_to_a_part_of_the_summary_room(self):
        conv = _conversation()
        facts = "\n".join(f"- Part {n} serial K{n}" for n in range(10_000, 12_000))
        writer = _Writer("### Key Facts\n" + facts)
        manager = _manager(conv, writer, max_tokens=32_000)
        await _compact(manager)
        _more(conv, range(10, 20))
        writer.text = "Nothing."
        await _compact(manager)
        text = conv.get_messages()[1].content
        assert "K10000" in text and "K11999" not in text
        assert text_tokens(without_words(text).split("Nothing.")[1]) <= 500
        assert words_in(conv.get_messages()[1:2])[-1].startswith("u")

    async def test_a_cut_behind_the_newest_words_of_the_user_puts_them_back(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "the only request")
        for index in range(30):
            conv.append("assistant", f"step {index}")
        assert (await _compact(_manager(conv))).ends == _DONE
        assert _texts(conv) == ["the only request"]
        assert conv.get_messages()[-1].content == "step 29"

    @pytest.mark.parametrize("elide", [True, False])
    async def test_old_tool_results_that_stay_are_shortened(self, elide):
        conv = _conversation(tool_results=True)
        manager = _manager(conv)
        config = types.SimpleNamespace(elide_tool_results=elide)
        manager._controller.config = config
        await _compact(manager)
        kept = _texts(conv, "tool")
        assert any(ELISION_MARKER in text for text in kept) is elide
        assert kept[-1] == "result 9 " + "Z" * 1000

    async def test_the_context_counts_as_empty_until_the_next_request(self):
        agent = _agent()
        ledger_for(agent).add({"prompt_tokens": 90_000, "completion_tokens": 10})
        router = await _compact(_manager(_conversation(), agent=agent))
        assert ledger_for(agent).context_tokens == 0
        assert ledger_for(agent).totals()["prompt"] == 90_000
        assert router.told[-1][1]["context_tokens"] == 0


def _swap(manager, conv):
    manager._controller.conversation = _conversation(turns=2)


def _edit(manager, conv):
    conv.get_messages()[1].content = "EDITED"


def _rename_call(manager, conv):
    conv.get_messages()[3].tool_call_id = "another"


def _rewind(manager, conv):
    conv.truncate_from(3)


def _break(manager, conv):
    raise RuntimeError("API down")


class TestEnds:
    @pytest.mark.parametrize(
        "meanwhile,config,reason",
        [
            (None, {"proceed": False}, "plugin_veto"),
            (None, {"text": ""}, "summary_failed"),
            (_break, {}, "summary_failed"),
            (_swap, {}, "conversation_changed"),
            (_edit, {}, "conversation_changed"),
            (_rename_call, {}, "conversation_changed"),
            (_rewind, {}, "conversation_changed"),
        ],
    )
    async def test_one_that_comes_to_nothing_leaves_everything_as_it_is(
        self, store, meanwhile, config, reason
    ):
        conv = _conversation(tool_results=True)
        plugins = _Plugins(config.get("proceed", True))
        writer = _Writer(config.get("text", "SUMMARY"))
        manager = _manager(conv, writer, store=store, plugins=plugins)
        manager._agent = _agent()
        if meanwhile is not None:
            manager._llm.meanwhile = lambda: meanwhile(manager, conv)
        left = conv.get_messages()
        router = await _compact(manager)
        assert router.ends == [("compact_skipped", reason)]
        assert conv.get_messages() == left[: len(conv.get_messages())]
        assert store.load_conversation("alice") is None
        assert manager._compact_count == plugins.ended == 0
        assert not manager.is_compacting
        assert ("processing_error" in router.kinds) is (reason == "summary_failed")

    async def test_a_fault_after_the_change_does_not_call_it_failed(self, monkeypatch):
        def broken(*_):
            raise RuntimeError("a prompt section broke")

        monkeypatch.setattr(round_module, "after_compact", broken)
        conv = _conversation()
        manager = _manager(conv)
        assert (await _compact(manager)).ends == _DONE
        assert manager._compact_count == 1
        assert conv.get_messages()[1].metadata["compact_summary"]

    async def test_metadata_that_a_turn_updates_is_no_change(self):
        conv = _conversation()
        writer = _Writer(
            meanwhile=lambda: conv.get_messages()[1].metadata.update(event_id=7)
        )
        assert (await _compact(_manager(conv, writer))).ends == _DONE

    async def test_an_edit_while_the_input_is_built_is_not_summarized(
        self, monkeypatch
    ):
        conv = _conversation()
        manager = _manager(conv)
        loop, loop_thread = asyncio.get_running_loop(), threading.get_ident()
        build = round_module.summary_input

        async def edit():
            _edit(manager, conv)
            conv.append("user", "sent meanwhile")

        def build_during_an_edit(messages):
            assert threading.get_ident() != loop_thread
            asyncio.run_coroutine_threadsafe(edit(), loop).result(10)
            return build(messages)

        monkeypatch.setattr(round_module, "summary_input", build_during_an_edit)
        router = await _compact(manager)
        [asked] = manager._llm.asked
        assert "[user]: u0" in asked
        assert "EDITED" not in asked and "sent meanwhile" not in asked
        assert router.ends == [("compact_skipped", "conversation_changed")]


class TestStored:
    @pytest.mark.parametrize("begins", ["before", "while copying", "after"])
    async def test_a_turn_begun_meanwhile_is_not_covered(
        self, monkeypatch, store, begins
    ):
        """A turn is in the log before its message is in the conversation."""
        conv, agent, begun = _conversation(), _agent(), []

        def begin_turn(when):
            if when == begins and not begun:
                begun.append(when)
                _record_turn(store, 11, ["user_message"])
                agent._parent_branch_path.append((10, 1))
                agent._turn_index = 11

        copy = splice_module.deepcopy

        def copying(messages):
            begin_turn("while copying")
            return copy(messages)

        def writing():
            begin_turn("after")
            _more(conv, [10])

        monkeypatch.setattr(splice_module, "deepcopy", copying)
        writer = _Writer(meanwhile=writing)
        manager = _manager(conv, writer, store=store, agent=agent, keep_recent_turns=2)
        begin_turn("before")
        router = await _compact(manager)
        _, metadata = router.told[-1]
        assert metadata["replaced_from_event_id"] == 1
        assert metadata["replaced_to_event_id"] == 16
        assert metadata["compact_source_path"] == [[t, 1] for t in range(1, 9)]
        assert _texts(conv) == ["u8", "u9", "u10"]
        assert "u10" not in writer.asked[0]

    async def test_a_tighter_cut_covers_the_turns_before_the_newest_words(self, store):
        conv = _conversation()
        for _ in range(100):
            conv.append("assistant", "x" * 350)
        manager = _manager(conv, store=store, agent=_agent(), max_tokens=10_000)
        router = await _compact(manager)
        assert _texts(conv) == ["u9"]
        assert router.told[-1][1]["replaced_to_event_id"] == 18
        assert "u9" in manager._llm.asked[0]

    @pytest.mark.parametrize("moves", ["while copying", "while reading", "and breaks"])
    async def test_a_store_replaced_meanwhile_is_read_with_its_own_numbers(
        self, monkeypatch, tmp_path, store, moves
    ):
        conv, read = _conversation(), []
        new = SessionStore(tmp_path / "new.kohakutr")
        manager = _manager(conv, store=store, agent=_agent())
        capture, copy = round_module.capture_compact_metadata, splice_module.deepcopy

        def number(name):
            for message in conv.get_messages():
                message.metadata["event_id"] = name

        def copying(messages):
            copies = copy(messages)
            if moves == "while copying":
                number("new")
                manager._session_store = new
            return copies

        async def reading(store, name, agent, messages, *rest):
            read.append((store, {m.metadata["event_id"] for m in messages}))
            if manager._session_store is not new:
                number("new")
                manager._session_store = new
                if moves == "and breaks":
                    raise RuntimeError("the old store closed")
            return await capture(store, name, agent, messages, *rest)

        number("old")
        monkeypatch.setattr(splice_module, "_COPY_SLICE", 2)
        monkeypatch.setattr(splice_module, "deepcopy", copying)
        monkeypatch.setattr(round_module, "capture_compact_metadata", reading)
        try:
            assert (await _compact(manager)).ends == _DONE
        finally:
            new.close()
        assert read[-1] == (new, {"new"})

    async def test_a_call_that_still_runs_is_in_the_checkpoint(self, store):
        conv = _conversation()
        conv.append("assistant", "", tool_calls=[_call("running")])
        await _compact(_manager(conv, store=store, agent=_agent()))
        saved = store.load_conversation("alice")
        assert saved[-1]["tool_calls"][0]["id"] == "running"

    @pytest.mark.parametrize("then", ["cancelled", "failed", "sealed", "saved"])
    async def test_it_is_told_complete_before_its_checkpoint_is_written(
        self, monkeypatch, store, then
    ):
        conv, plugins = _conversation(), _Plugins()
        manager = _manager(conv, store=store, agent=_agent(), plugins=plugins)
        writing, release, run = asyncio.Event(), asyncio.Event(), store.run

        async def held(function, *args, **kwargs):
            if "compact_complete" in manager._output_router.kinds:
                writing.set()
                await release.wait()
                if then == "failed":
                    raise OSError("disk full")
            return await run(function, *args, **kwargs)

        monkeypatch.setattr(store, "run", held)
        assert manager.trigger_compact()
        await asyncio.wait_for(writing.wait(), 3)
        assert manager._output_router.ends == _DONE and manager.is_compacting
        # Its change is made: an edit waits for it, only a stop breaks it off.
        assert await manager.cancel_compaction() is False
        if then == "cancelled":
            await manager.cancel()
        if then == "sealed":
            conv.seal()
        release.set()
        await manager.wait_for_current()
        assert manager._output_router.ends == _DONE
        assert "SUMMARY" in conv.get_messages()[1].content
        assert (store.load_conversation("alice") is not None) is (then == "saved")
        assert not manager.is_compacting


async def test_a_summary_that_outlives_the_shutdown_changes_nothing(store):
    """The writer swallows the stop, and ends when the conversation is sealed."""
    writing, release = asyncio.Event(), asyncio.Event()

    async def stubborn():
        writing.set()
        while not release.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                continue

    conv = _conversation()
    before = conv.snapshot_messages()
    manager = _manager(conv, _Writer(meanwhile=stubborn), store=store, agent=_agent())
    assert manager.trigger_compact()
    await asyncio.wait_for(writing.wait(), 3)
    stopping = asyncio.create_task(manager.cancel())
    await asyncio.sleep(0)
    conv.seal()
    release.set()
    await asyncio.wait_for(stopping, 3)
    assert conv.snapshot_messages() == before
    assert store.load_conversation("alice") is None
    assert manager._output_router.ends == [("compact_skipped", "sealed")]

    conv.unseal()
    manager._llm = _Writer("FRESH")
    await _compact(manager)
    assert "FRESH" in conv.get_messages()[1].content
    assert store.load_conversation("alice") is not None


async def test_who_waits_for_one_is_stopped_alone_and_let_go_at_its_end():
    never = asyncio.Event()
    manager = _manager(_conversation(), _Writer(meanwhile=never.wait))
    assert manager.trigger_compact()
    given_up, waiting = (
        asyncio.create_task(manager.wait_for_current()) for _ in range(2)
    )
    await asyncio.sleep(0)
    given_up.cancel()
    with pytest.raises(asyncio.CancelledError):
        await given_up
    assert manager.is_compacting
    assert await manager.cancel_compaction() is True
    await asyncio.wait_for(waiting, 3)
    assert manager._output_router.ends == [("compact_skipped", "cancelled")]


def test_pauses_after_failures_grow_to_an_end(monkeypatch):
    now = [100.0]
    clock = types.SimpleNamespace(monotonic=lambda: now[0], time=time.time)
    monkeypatch.setattr(manager_module, "time", clock)
    manager = _manager(_conversation(), max_tokens=1000, cooldown_seconds=30)
    _answered(manager, 900)
    pauses = []
    for _ in range(7):
        manager.rest()
        pause = 0
        while not manager.should_compact():
            now[0] += 10
            pause += 10
        pauses.append(pause)
    assert pauses == [30, 60, 120, 240, 480, 600, 600]
