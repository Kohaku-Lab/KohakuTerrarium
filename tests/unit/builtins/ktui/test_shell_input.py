"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.shell_input`."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kohakuterrarium.builtins.ktui.remote_proxies import RemoteAgent
from kohakuterrarium.builtins.ktui.shell_input import ShellInput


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
        _sending={},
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
        focused=entry,
        app=SimpleNamespace(notify=lambda text, tone: said.append(text)),
        composing=SimpleNamespace(replace=typed.append),
        refresh=lambda: None,
    )
    ShellInput._unqueue(shell)
    ShellInput._unqueue(shell)
    assert cancelled == ["p1"] and typed == ["are you there"]
    assert said == ["nothing queued"]
