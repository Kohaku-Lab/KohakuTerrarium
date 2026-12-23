"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.shell_input`."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kohakuterrarium.builtins.ktui.remote_proxies import RemoteAgent
from kohakuterrarium.builtins.ktui.shell_input import ShellInput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import leave_unsent, left_waiting
from kohakuterrarium.studio.node.attach import kept_inputs


@pytest.mark.parametrize("now, told", [(True, [{"send_now": True}]), (False, [])])
async def test_only_send_now_interrupts_and_says_so(now, told):
    interrupts, sent, queued = [], [], []

    async def inject_input(content, source, pending_id):
        sent.append((content, pending_id))

    target = SimpleNamespace(
        agent=SimpleNamespace(
            interrupt=lambda **kwargs: interrupts.append(kwargs),
            inject_input=inject_input,
        ),
        view=SimpleNamespace(queue=lambda pid, text: queued.append((text, pid))),
        creature=SimpleNamespace(creature_id="c"),
    )
    turns = []

    def spawn(turn):
        turns.append(turn)
        return Mock()

    shell = SimpleNamespace(
        is_busy=lambda entry: True,
        spawn=spawn,
        refresh=lambda: None,
        engine=None,
        _sending={},
        _typed={},
        _turns=set(),
    )
    ShellInput.deliver(shell, target, "B", "B", now)
    await turns[0]
    assert interrupts == told
    assert sent == queued and sent[0][0] == "B"


async def test_an_attached_session_tells_the_server():
    calls = []

    async def post(path, body=None):
        calls.append((path.rsplit("/", 1)[-1], body))

    turns = []
    session = SimpleNamespace(session_id="s1", post=post, spawn=turns.append)
    agent = SimpleNamespace(session=session, _path=lambda tail: f"/api/{tail}")
    RemoteAgent.interrupt(agent)
    RemoteAgent.interrupt(agent, send_now=True)
    for turn in turns:
        await turn
    assert calls == [("interrupt", None), ("interrupt", {"send_now": True})]


def test_ctrl_x_puts_a_message_that_was_not_sent_back_into_the_input():
    unsent = [{"id": "p1", "preview": "are you there"}]
    cancelled, typed, said = [], [], []
    entry = SimpleNamespace(
        view=SimpleNamespace(
            unqueue_last=lambda: None,
            take_unsent=lambda: unsent.pop() if unsent else None,
        ),
        agent=SimpleNamespace(cancel_pending=lambda pid: cancelled.append(pid) or True),
    )
    shell = SimpleNamespace(
        engine=SimpleNamespace(keeps_running=True),
        focused=entry,
        app=SimpleNamespace(notify=lambda text, tone: said.append(text)),
        composing=SimpleNamespace(replace=typed.append),
        refresh=lambda: None,
    )
    ShellInput._unqueue(shell)
    ShellInput._unqueue(shell)
    assert cancelled == ["p1"] and typed == ["are you there"]
    assert said == ["nothing queued"]


@pytest.mark.parametrize(
    "outcome, stays", [(True, False), (False, True), (RuntimeError("no"), True)]
)
async def test_a_kept_message_leaves_the_file_once_a_turn_had_it(outcome, stays):
    settled, sent = [], []

    async def inject_input(content, **options):
        sent.append((content, options["pending_id"]))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def settle():
        settled.append("p1")

    target = SimpleNamespace(
        creature=SimpleNamespace(creature_id="c"),
        agent=SimpleNamespace(inject_input=inject_input),
    )
    shell = SimpleNamespace(
        is_busy=lambda entry: False,
        engine=None,
        _sending={},
        _typed={},
        _turns=set(),
        spawn=asyncio.create_task,
        refresh=lambda: None,
    )
    kept = SimpleNamespace(input_id="p1", settle=settle)
    ShellInput.deliver(shell, target, "hi", "hi", kept=kept)
    await asyncio.wait(shell._turns)
    await asyncio.sleep(0.01)
    assert sent == [("hi", "p1")]
    assert settled == ([] if stays else ["p1"])


async def test_ctrl_x_takes_an_unsent_message_of_this_process_out_of_the_file(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    leave_unsent(store, "c", {"id": "p1", "content": "hi", "boot_id": "", "ts": 0.0})
    agent = SimpleNamespace(session_store=store, cancel_pending=lambda pid: True)
    entry = SimpleNamespace(
        view=SimpleNamespace(
            unqueue_last=lambda: None,
            take_unsent=lambda: {"id": "p1", "preview": "hi"},
        ),
        agent=agent,
        creature=SimpleNamespace(name="c", agent=agent),
    )
    shell = SimpleNamespace(
        engine=SimpleNamespace(),
        focused=entry,
        composing=SimpleNamespace(replace=lambda text: None),
        refresh=lambda: None,
    )
    try:
        ShellInput._unqueue(shell)
        await asyncio.gather(*kept_inputs._running)
        assert left_waiting(store, "c") == []
    finally:
        store.close(update_status=False)
