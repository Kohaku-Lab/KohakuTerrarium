"""What the terminal of ``kt web`` says of the process that runs the creatures."""

import pytest

from kohakuterrarium.cli.entry.server_terminal import ServerTerminal
from kohakuterrarium.machines.node.apart.keeper import NodeStatus
from kohakuterrarium.utils.wording.language import prefer


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    yield
    prefer(None)


@pytest.mark.parametrize(
    ("news", "status", "whose", "lines"),
    [
        ("hangs", NodeStatus(hangs=True), "", ["have not answered", "http://here"]),
        # the page of the server is not the one of that account
        ("hangs", NodeStatus(hangs=True), "mia", ["mia: "]),
        ("restarting", NodeStatus(), "", ["is starting again"]),
        ("stopped", NodeStatus(next_try=0.0), "", ["tries again", "http://here"]),
        ("answers", NodeStatus(), "", ["answer again"]),
    ],
)
def test_what_is_said(capsys, news, status, whose, lines):
    person = ServerTerminal()
    person.listening("http://here", [])
    capsys.readouterr()
    person.creatures(news, status, whose)
    said = capsys.readouterr().out.splitlines()
    assert len(said) == len(lines)
    assert all(part in line for part, line in zip(lines, said))
