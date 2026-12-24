"""Talking to a program over its stdin and stdout, against a real small program."""

import asyncio
import sys

import pytest

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.linux.screen import LinuxScreen

# Answers like the hand: ``slow`` runs until ``cancel`` arrives.
PROGRAM = """
import json, os, queue, sys, threading
asked, stop = queue.Queue(), threading.Event()
def read():
    for line in sys.stdin:
        request = json.loads(line)
        if request["op"] == "aside":
            print(json.dumps({"id": request["id"], "said": request["text"]}), flush=True)
        elif request["op"] == "end":
            os._exit(3)
        elif request["op"] in ("cancel", "hurry"):
            stop.set()
        else:
            asked.put(request)
    asked.put(None)
threading.Thread(target=read, daemon=True).start()
while (request := asked.get()) is not None:
    answer = {"id": request["id"]}
    match request["op"]:
        case "ready": stop.clear()
        case "size": answer |= {"width": 64, "height": 48}
        case "slow": answer["ended"] = stop.wait(20); stop.clear()
        case "bad": answer["error"] = "there is no key 'x'"
        case "die": sys.exit("Xlib.error: display is gone")
        case "warn": print("Schema error: registered twice", file=sys.stderr, flush=True)
        case "leave": sys.exit()
        case "echo": answer["said"] = request["text"]
    print(json.dumps(answer), flush=True)
"""
COMMAND = [sys.executable, "-c", PROGRAM]


@pytest.fixture
async def hand():
    connection = await HandConnection.start(COMMAND)
    yield connection
    await connection.close()
    assert not connection.alive


async def test_answers_come_to_the_one_who_asked(hand):
    texts = ["琥珀", "b\nc", "d"]
    answers = await asyncio.gather(*(hand.ask("echo", text=text) for text in texts))
    assert [answer["said"] for answer in answers] == texts


async def test_an_error_is_raised_and_the_connection_goes_on(hand):
    with pytest.raises(ScreenError, match="no key 'x'"):
        await hand.ask("bad")
    assert (await hand.ask("echo", text="on"))["said"] == "on"


async def test_a_cancelled_request_is_stopped_over_there(hand):
    slow = asyncio.create_task(hand.ask("slow"))
    await asyncio.sleep(0.1)
    slow.cancel()
    with pytest.raises(asyncio.CancelledError):
        await slow
    # the next request gets its own answer, and long before the slow one would end
    answer = await asyncio.wait_for(hand.ask("echo", text="next"), 10)
    assert answer["said"] == "next"


async def test_a_request_that_gives_way_ends_for_the_next_one(hand):
    waiting = asyncio.create_task(hand.ask("slow", gives_way=True))
    await asyncio.sleep(0.1)
    asked = [hand.ask("echo", text="step"), hand.ask("slow", gives_way=True)]
    asked = [asyncio.create_task(one) for one in (*asked, hand.ask("echo", text="on"))]
    async with asyncio.timeout(10):
        assert (await waiting)["ended"]
        step, again, last = await asyncio.gather(*asked)
    assert (step["said"], again["ended"], last["said"]) == ("step", True, "on")


async def test_a_question_aside_does_not_wait_for_the_running_request(hand):
    slow = asyncio.create_task(hand.ask("slow"))
    await asyncio.sleep(0.1)
    async with asyncio.timeout(10):
        answers = await asyncio.gather(*(hand.aside("aside", text=n) for n in range(3)))
    assert [answer["said"] for answer in answers] == [0, 1, 2] and not slow.done()
    slow.cancel()
    await asyncio.gather(slow, return_exceptions=True)
    assert (await hand.ask("echo", text="on"))["said"] == "on"


async def test_every_question_that_waits_hears_that_the_program_ended(hand):
    slow = asyncio.create_task(hand.ask("slow"))
    await asyncio.sleep(0.1)
    async with asyncio.timeout(10):
        said = await asyncio.gather(slow, hand.aside("end"), return_exceptions=True)
    assert [type(one) for one in said] == [ScreenLostError] * 2
    with pytest.raises(ScreenLostError):
        await hand.aside("aside", text="on")


async def test_the_end_of_the_program_is_a_lost_screen_with_its_last_words(hand):
    with pytest.raises(ScreenLostError, match="display is gone"):
        await hand.ask("die")
    with pytest.raises(ScreenLostError):
        await hand.ask("echo", text="x")


async def test_a_warning_from_long_before_is_not_why_it_ended(hand):
    await hand.ask("warn")
    for text in "abc":
        await hand.ask("echo", text=text)
    with pytest.raises(ScreenLostError) as lost:
        await hand.ask("leave")
    assert "Schema" not in str(lost.value)


async def test_a_program_that_cannot_start_says_why():
    with pytest.raises(ScreenLostError, match="no such container"):
        await HandConnection.start(
            [sys.executable, "-c", "import sys; sys.exit('no such container')"]
        )


async def test_a_screen_knows_its_size_from_the_start():
    screen = await LinuxScreen.connect(COMMAND)
    try:
        assert screen.size == (64, 48)
    finally:
        await screen.close()


class AnsweringHand:
    def __init__(self, **answers) -> None:
        self.answers = answers

    async def ask(self, op, **values):
        return {op: self.answers[op]}


async def test_the_words_of_a_line_come_with_their_own_boxes():
    box = {"y": 5, "width": 20, "height": 10}
    line = {"text": "File Edit", "x": 10, "y": 5, "width": 60, "height": 10}
    parts = [{"text": "File", "x": 10, **box}, {"text": "Edit", "x": 50, **box}]
    # a desktop made by an older version names only the line
    hand = AnsweringHand(words=[{**line, "parts": parts}, line])
    new, old = await LinuxScreen(hand, (100, 100)).words()
    assert [part.center for part in new.parts] == [(20, 10), (60, 10)]
    assert (new.text, new.center, old.parts) == ("File Edit", old.center, ())
