"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.work.output`: what a terminal
program writes, read as text in pieces, and how a call that did not run ends."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.ktui.pages.work.output import (
    JobDetail,
    Plain,
    command_text,
)
from kohakuterrarium.builtins.ktui.view_state import Job
from kohakuterrarium.builtins.plugins.permgate import refusal

COLOURED = (
    "\x1b[31mred\x1b[0m \x1b]0;a title\x07ok\x1b]8;;http://x\x1b\\link\x1b]8;;\x1b\\\n"
)


def test_escape_sequences_are_dropped_wherever_the_text_is_cut():
    for at in range(len(COLOURED) + 1):
        plain = Plain()
        assert plain(COLOURED[:at]) + plain(COLOURED[at:]) == "red oklink\n", at


def test_line_ends_keep_their_meaning():
    plain = Plain()
    # a Windows line end cut in two is one line end; a bare return rewrites the line
    assert plain("one\r") + plain("\ntwo\r\n") == "one\ntwo\n"
    assert plain("10%\r") + plain("20%\r30%\n") == "10%\r20%\r30%\n"


@pytest.mark.parametrize(
    "args, shown",
    [
        ({"command": "a &&\n  b", "timeout": 9}, "a &&\n  b"),
        ({"path": "x.py", "_hidden": 1}, "read\npath: x.py"),
        (None, "read  x.py"),
    ],
)
def test_a_call_is_shown_with_everything_it_was_given(args, shown):
    job = Job(job_id="j", name="read", kind="tool", detail="x.py", args=args)
    assert command_text(job) == shown


@pytest.mark.parametrize("place", ["text", "error"])
async def test_a_refused_call_ends_in_words_for_the_user(place):
    found = {"start": 0, "cursor": 0, "text": "", "error": "", "running": False}
    found |= {"live": False, place: refusal.blocked("bash", "deny")}
    drawn = []

    def add(part):
        drawn.append(part)
        return SimpleNamespace(remove=lambda: drawn.remove(part))

    shell = SimpleNamespace(
        app=SimpleNamespace(add_document=lambda: SimpleNamespace(add=add))
    )
    job = Job(job_id="j", name="bash", kind="tool", detail="", args={"command": "ls"})
    job.by_user = SimpleNamespace(output=lambda after: found)
    detail = JobDetail(shell, job, "coder", "c")
    await asyncio.sleep(0)
    detail.close()
    assert [part.value for part in drawn] == ["ls", "You said no to bash."]
