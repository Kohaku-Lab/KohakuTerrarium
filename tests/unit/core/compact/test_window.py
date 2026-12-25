"""Unit tests for :mod:`kohakuterrarium.core.compact.window` and the fit it drives."""

import asyncio
import types

import pytest

from kohakuterrarium.core.compact import manager as compact_manager
from kohakuterrarium.core.compact import round as compact_round
from kohakuterrarium.core.compact import splice as compact_splice
from kohakuterrarium.core.compact.manager import CompactConfig, CompactManager
from kohakuterrarium.core.compact.window import (
    answer_room,
    note_request,
    record_prompt_usage,
    request_tokens,
    sizes_beside_text,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import estimate_messages_tokens
from kohakuterrarium.core.conversation.pinned import PinnedContext
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.message import FilePart, TextPart

HEARD = {"type": "input_audio", "input_audio": {"url": ""}, "meta": {"seconds": 100}}


class _Summarizer:
    def __init__(self, reply="S", gate=None):
        self.calls = 0
        self.reply = reply
        self.gate = gate

    async def chat(self, messages, **kwargs):
        self.calls += 1
        if self.gate is not None:
            await self.gate.wait()
        yield self.reply


def _host(turns=6, chars=3500):
    conv = Conversation()
    conv.append("system", "sys")
    for index in range(turns):
        conv.append("user", f"u{index} " + "x" * chars)
        conv.append("assistant", f"a{index}")
    host = types.SimpleNamespace(conversation=conv, registry=Registry())

    async def request_messages():
        messages = conv.to_messages(slips=True)
        pinned = getattr(host, "pinned", None)
        return pinned.apply(messages) if pinned else messages

    host.request_messages = request_messages
    return host


def _manager(host, llm, **config):
    config = {"max_tokens": 4000, "target": 0.5, "keep_recent_turns": 2, **config}
    manager = CompactManager(CompactConfig(**config))
    manager._controller = host
    manager._llm = llm
    return manager


def _measure(host, tokens):
    note_request(host)
    reply = host.conversation.get_last_message()
    record_prompt_usage(host, reply, {"prompt_tokens": tokens})


class TestRequestTokens:
    def test_measured_prompt_replaces_the_estimate_and_grows_with_the_tail(self):
        host = _host()
        _measure(host, 700)
        measured = request_tokens(host)
        assert 700 <= measured < 710
        host.conversation.append("user", "y" * 3500)
        assert request_tokens(host) - measured == 1000

    def test_missing_usage_keeps_the_last_measurement(self):
        host = _host()
        _measure(host, 700)
        host.conversation.append("assistant", "later")
        record_prompt_usage(host, host.conversation.get_last_message(), {})
        assert 700 <= request_tokens(host) < 710

    @pytest.mark.parametrize("change", ["head", "reply"])
    def test_a_rewritten_history_is_estimated(self, change):
        host = _host()
        _measure(host, 50)
        conv = host.conversation
        if change == "head":
            conv._messages.pop(1)
        else:
            conv._messages.pop()
        assert request_tokens(host) == estimate_messages_tokens(conv.get_messages())
        assert request_tokens(host) > 4000

    def test_pins_count_towards_an_estimate(self):
        host = _host()
        bare = request_tokens(host)
        host.pinned = PinnedContext()
        host.pinned.pin("k", "user", "p" * 3500)
        assert request_tokens(host) >= bare + 1000

    @pytest.mark.parametrize(
        ("takes", "parts", "takes_away"),
        [
            (["audio"], [HEARD], 3_200),
            (["image"], [HEARD], 0),
            (["image"], [{"type": "text", "text": "w" * 7_000}], 2_000),
        ],
    )
    def test_a_recording_leaves_less_for_results(self, takes, parts, takes_away):
        """Else the results of the first calls push it out before the model heard it."""
        shares = []
        for shown in ([], parts):
            host = _host(turns=0)
            given = FilePart(path="a.wav", shown={"path": "a.wav", "parts": shown})
            host.conversation.append("user", [given, TextPart(text="u" * 25_200)])
            host.llm = types.SimpleNamespace(
                _profile_max_context=16_000, takes=takes, plays=frozenset({"audio"})
            )
            shares.append(answer_room(host).round.share)
        assert shares[0] - shares[1] == takes_away


class TestEnsureFits:
    async def test_oversized_history_is_compacted_and_keeps_the_ends(self):
        host = _host()
        host.conversation.append("user", "newest question")
        llm = _Summarizer()
        await _manager(host, llm).ensure_fits()
        messages = host.conversation.get_messages()
        assert request_tokens(host) <= 4000
        assert messages[0].content == "sys"
        assert messages[-1].content == "newest question"
        assert llm.calls == 1

    async def test_measured_request_within_the_window_is_left_alone(self):
        # The estimate alone reads this history as over the window.
        host = _host()
        _measure(host, 3000)
        before = host.conversation.get_messages()
        llm = _Summarizer()
        await _manager(host, llm).ensure_fits()
        assert host.conversation.get_messages() == before
        assert llm.calls == 0

    async def test_a_long_sound_does_not_stay_in_a_large_context(self):
        """Counted as its few words, it would stay and nothing be won."""
        host = _host()
        host.llm = types.SimpleNamespace(
            _profile_max_context=200_000, takes=["audio"], plays=frozenset({"audio"})
        )
        sound = {**HEARD, "meta": {"seconds": 3_000}}
        shown = {"path": "a.wav", "parts": [sound]}
        given = FilePart(path="a.wav", shown=shown)
        host.conversation.append("user", [given, TextPart(text="Listen.")])
        host.conversation.append("assistant", "I heard it.")
        host.conversation.append("user", "newest question")
        _measure(host, 105_000)
        config = {"max_tokens": 200_000, "target": 0.3}
        manager = _manager(host, _Summarizer(), **config)
        assert manager.trigger_compact()
        await manager.wait_for_current()
        assert host.conversation.get_last_message().content == "newest question"
        assert request_tokens(host) < 10_000

    def test_a_sound_that_no_request_holds_any_more_takes_nothing(self):
        """A request has 20 minutes of sound; the ones before are words in it."""
        host = _host()
        host.llm = types.SimpleNamespace(takes=["audio"], plays=frozenset({"audio"}))
        shown = {"path": "a.wav", "parts": [{**HEARD, "meta": {"seconds": 1_000}}]}
        for _ in range(3):
            host.conversation.append("user", [FilePart(path="a.wav", shown=shown)])
        sizes = sizes_beside_text(host, host.conversation.get_messages())
        assert sizes[-3:] == [0, 0, 32_000]

    async def test_disabled_compaction_is_respected(self):
        host, llm = _host(), _Summarizer()
        await _manager(host, llm, enabled=False).ensure_fits()
        assert llm.calls == 0
        assert len(host.conversation) == 13

    async def test_running_compaction_is_joined(self):
        gate = asyncio.Event()
        host, llm = _host(), _Summarizer(gate=gate)
        manager = _manager(host, llm)
        assert manager.trigger_compact()
        fit = asyncio.create_task(manager.ensure_fits())
        await asyncio.sleep(0.01)
        assert not fit.done()
        gate.set()
        await fit
        assert llm.calls == 1
        assert request_tokens(host) <= 4000

    async def test_message_larger_than_the_window_is_sent_without_summarizing(self):
        host, llm = _host(turns=3), _Summarizer()
        host.conversation.append("user", "z" * 35_000)
        await _manager(host, llm).ensure_fits()
        assert host.conversation.get_last_message().content == "z" * 35_000
        assert llm.calls == 0

    async def test_failed_fit_waits_for_the_cooldown(self):
        host, llm = _host(), _Summarizer(reply="")
        manager = _manager(host, llm, cooldown_seconds=60)
        await manager.ensure_fits()
        await manager.ensure_fits()
        assert len(host.conversation) == 13
        assert llm.calls == 1

    async def test_usage_of_a_replaced_history_does_not_disable_the_target(self):
        host = _host()
        _measure(host, 1_000_000)
        host.conversation._messages.pop(1)
        await _manager(host, _Summarizer(), keep_recent_turns=5).ensure_fits()
        assert request_tokens(host) <= 4000


class TestRefusedForItsLength:
    """What is sent again after the provider refused a request."""

    async def test_the_conversation_compacted_for_it_with_pins_and_slips(self):
        host, llm = _host(), _Summarizer()
        slips = {"slips": [[0, "<note>"]]}
        host.conversation.append("user", "also this", metadata=slips)
        host.pinned = PinnedContext()
        host.pinned.pin("persona", "user", "PIN")
        note_request(host)
        again = await _manager(host, llm).rescue_overflow()
        assert again[1]["content"] == "PIN"
        assert again[-1]["content"] == "<note>also this"
        assert len(again) < 13 and llm.calls == 1

    async def test_a_compaction_that_ended_meanwhile_is_enough(self):
        """Another one, or dropping results from the old request, would undo it."""
        host, llm = _host(), _Summarizer()
        manager = _manager(host, llm)
        note_request(host)
        assert manager.trigger_compact()
        await manager.wait_for_current()
        again = await manager.rescue_overflow()
        assert again == host.conversation.to_messages()
        assert llm.calls == 1
        # Refused once more: that request had the summary already.
        for index in range(6):
            host.conversation.append("user", f"later {index}")
        assert await manager.rescue_overflow() and llm.calls == 2

    async def test_the_refused_summary_itself_does_not_wait_for_itself(self):
        host, answers = _host(), []

        class Refused:
            async def chat(self, messages, **kwargs):
                answers.append(await manager.rescue_overflow())
                yield "S"

        manager = _manager(host, Refused())
        assert manager.trigger_compact()
        await asyncio.wait_for(manager.wait_for_current(), 5)
        assert answers == [None]

    async def test_nothing_is_sent_again_that_did_not_become_smaller(self):
        host = _host(turns=1)
        note_request(host)
        assert await _manager(host, _Summarizer()).rescue_overflow() is None


class _Steps:
    """Records the passes over a whole history, and how often a waiting task ran."""

    def __init__(self, monkeypatch):
        self.taken = []
        self._timer_runs = 0
        self._ticking = asyncio.create_task(self._tick())
        for name in ("request_tokens", "select_compact_boundary"):
            self._watch(monkeypatch, compact_manager, name)
        self._watch(monkeypatch, compact_round, "detached_copies")

    async def _tick(self):
        while True:
            self._timer_runs += 1
            await asyncio.sleep(1e-9)

    def _watch(self, monkeypatch, module, name):
        step = getattr(module, name)

        def watched(*args, **kwargs):
            self.taken.append((name, self._timer_runs))
            return step(*args, **kwargs)

        monkeypatch.setattr(module, name, watched)


class TestFitLeavesTheLoopRoom:
    async def test_each_pass_runs_once_and_the_loop_runs_between_them(
        self, monkeypatch
    ):
        host = _host()
        steps = _Steps(monkeypatch)
        await _manager(host, _Summarizer()).ensure_fits()
        names = [name for name, _ in steps.taken]
        assert names == [
            "request_tokens",
            "select_compact_boundary",
            "detached_copies",
            "request_tokens",
        ]
        runs = [timer_runs for _, timer_runs in steps.taken]
        assert len(set(runs)) == len(runs)

    async def test_a_compaction_started_meanwhile_is_joined(self):
        host, llm = _host(), _Summarizer()
        manager = _manager(host, llm)
        fit = asyncio.create_task(manager.ensure_fits())
        await asyncio.sleep(0)
        assert not manager.is_compacting
        assert manager.trigger_compact()
        await fit
        assert llm.calls == 1
        assert request_tokens(host) <= 4000


class TestCopyInSlices:
    """What a compaction covers is copied a slice at a time, the loop running between."""

    @pytest.fixture
    def on_slice(self, monkeypatch):
        """Call the returned list's functions, one after each copied slice."""
        monkeypatch.setattr(compact_splice, "_COPY_SLICE", 2)
        copy, actions, sizes = compact_splice.deepcopy, [], []

        def copied(messages):
            result = copy(messages)
            sizes.append(len(messages))
            if actions:
                asyncio.get_running_loop().call_soon(actions.pop(0))
            return result

        monkeypatch.setattr(compact_splice, "deepcopy", copied)
        return actions, sizes

    async def test_the_loop_runs_after_every_slice(self, on_slice):
        actions, sizes = on_slice
        ran = []
        actions += [lambda: ran.append(len(sizes))] * 3
        messages = _host(turns=2).conversation.get_messages()
        copies = await compact_splice.detached_copies(messages)
        assert (sizes, ran) == ([2, 2, 1], [1, 2, 3])
        assert copies == messages
        assert all(copy is not live for copy, live in zip(copies, messages))

    @pytest.mark.parametrize(("edited", "applied"), [(1, False), (6, True)])
    async def test_an_edit_while_copying_never_disagrees_with_the_summary(
        self, on_slice, edited, applied
    ):
        actions, _ = on_slice
        host, llm = _host(), _Summarizer()
        message = host.conversation.get_messages()[edited]
        actions.append(lambda: setattr(message, "content", "EDITED"))
        manager = _manager(host, llm)
        assert manager.trigger_compact()
        await manager.wait_for_current()
        assert llm.calls == 1
        messages = host.conversation.get_messages()
        assert ("compact_summary" in messages[1].metadata) is applied
        assert (message in messages) is not applied
