"""Doing a list: where it ends, what it reports, and what it releases."""

import asyncio
import json

import pytest

from kohakuterrarium.computer.errors import ScreenError, ScreenLostError
from kohakuterrarium.computer.places.protocol import Words
from kohakuterrarium.computer.steps import conditions, run
from kohakuterrarium.computer.steps.check import checked_steps
from kohakuterrarium.computer.steps.kinds import GO, STOP
from kohakuterrarium.computer.steps.run import StepRun, StepStopped
from tests.helpers.computer.fake_computer import SIZE, FakeDesktop, FakeScreen
from tests.helpers.models.recordings import desk_sound


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
    monkeypatch.setattr(run, "WINDOW_MOMENT_S", 0)
    monkeypatch.setattr(conditions, "ASK_EVERY_S", 0.01)


@pytest.fixture
def desktop():
    return FakeDesktop()


async def go(desktop, *steps, on_new_window=STOP, gate=lambda: None):
    runner = StepRun(FakeScreen(desktop), on_new_window=on_new_window, gate=gate)
    return await runner.go(checked_steps(list(steps), SIZE))


CLICK = {"do": "click", "x": 5, "y": 5}
KEY = {"do": "key", "keys": "a"}


async def test_all_steps_are_done_in_order(desktop):
    report = await go(desktop, CLICK, KEY, {"do": "wait", "ms": 1})
    assert desktop.kinds() == ["click", "key"]
    assert (report.done, report.stopped, report.stopped_at) == (3, "", "")
    assert desktop.let_go == 0


async def test_a_step_that_fails_ends_the_list_and_lets_everything_go(desktop):
    def broken(*_):
        raise ScreenError("there is no key 'a'")

    desktop.on["key"] = broken
    report = await go(desktop, CLICK, KEY, CLICK)
    assert desktop.kinds() == ["click", "key"]
    assert (report.done, report.stopped_at) == (1, "2")
    assert report.stopped == "there is no key 'a'"
    assert desktop.let_go == 1


async def test_a_lost_screen_is_no_ordinary_stop(desktop):
    desktop.on["click"] = lambda desk, step: setattr(desk, "lost", True)
    with pytest.raises(ScreenLostError):
        await go(desktop, CLICK, KEY)


async def test_an_unexpected_window_ends_the_list(desktop):
    desktop.on["click"] = lambda desk, step: desk.open_window("Save changes?")
    report = await go(desktop, CLICK, KEY)
    assert desktop.kinds() == ["click"]
    assert "a new window opened: Save changes?" in report.stopped
    assert report.opened == ["Save changes?"]


async def test_a_window_the_next_step_asks_for_is_expected(desktop):
    desktop.on["click"] = lambda desk, step: desk.open_window("Save changes?")
    until = {"do": "wait", "until": {"window": "save"}}
    report = await go(desktop, CLICK, until, KEY)
    assert (report.stopped, desktop.kinds()) == ("", ["click", "key"])


async def test_a_window_that_an_open_step_brings_is_expected(desktop):
    desktop.on["open"] = lambda desktop, step: desktop.open_window(step["text"])
    steps = [{"do": "open", "text": "notes"}, {"do": "type", "text": "a"}]
    report = await go(desktop, *steps)
    assert (report.stopped, desktop.kinds()) == ("", ["open", "type"])


async def test_go_passes_new_windows_and_reports_them(desktop):
    desktop.open_window("Old")
    old = desktop.windows[0]

    def swap(desk, step):
        desk.windows.remove(old)
        desk.open_window("New")

    desktop.on["click"] = swap
    report = await go(desktop, CLICK, KEY, on_new_window=GO)
    assert (report.stopped, report.done) == ("", 2)
    assert (report.opened, report.closed) == (["New"], ["Old"])


async def test_a_check_that_does_not_hold_says_what_it_saw(desktop):
    desktop.words = [Words("Not saved", 1, 1, 50, 10)]
    check = {"do": "check", "that": {"text": "all done"}, "timeout": 0.02}
    report = await go(desktop, CLICK, check, KEY)
    assert desktop.kinds() == ["click"]
    assert report.stopped_at == "2" and "Not saved" in report.stopped


async def test_changed_compares_with_the_screen_before_the_last_step(desktop):
    desktop.on["click"] = lambda desk, step: desk.paint((0, 0, 99, 99), "black")
    changed = {"do": "check", "that": {"changed": True}, "timeout": 0.02}
    assert (await go(desktop, CLICK, changed)).stopped == ""
    # painting the same again changes nothing
    report = await go(desktop, CLICK, changed)
    assert "0.00% of the picture differs" in report.stopped
    elsewhere = {"changed": True, "region": [200, 200, 50, 50]}
    desktop.paint((0, 0, 99, 99), "white")
    report = await go(
        desktop, CLICK, {"do": "check", "that": elsewhere, "timeout": 0.02}
    )
    assert report.stopped


@pytest.mark.parametrize(
    ("keys", "row"),
    [
        ("n 7 shift+g", ["n", "7", "shift+g"]),
        ("ctrl + a  delete", ["ctrl+a", "delete"]),
        ("ctrl++ + -", ["ctrl++", "+", "-"]),
        ("+ a +", ["+", "a", "+"]),
        ("ctrl + +", ["ctrl++"]),
        (" ", [" "]),
    ],
)
def test_a_row_of_keys_falls_into_its_combinations(keys, row):
    assert run.combinations(keys) == row


async def test_a_row_of_keys_is_pressed_in_order_until_a_window_opens(desktop):
    row = {"do": "key", "keys": "ctrl+a delete", "count": 2, "ms": 5}
    report = await go(desktop, row)
    assert [step["keys"] for step in desktop.steps] == ["ctrl+a", "delete"] * 2
    assert (report.done, {step["ms"] for step in desktop.steps}) == (1, {5})
    desktop.steps.clear()
    desktop.on["key"] = lambda desk, step: desk.open_window("Sure?")
    report = await go(desktop, row)
    assert desktop.kinds() == ["key"]
    assert report.stopped == "after key 1 of 4, a new window opened: Sure?"


async def test_keys_are_held_around_the_inner_steps_only(desktop):
    hold = {"do": "hold", "keys": "shift", "steps": [CLICK, CLICK]}
    report = await go(desktop, hold, KEY)
    assert desktop.kinds() == ["keys_down", "click", "click", "keys_up", "key"]
    assert report.done == 3


async def test_repeat_ends_once_its_condition_holds(desktop):
    def press(desk, step):
        if desk.kinds().count("key") == 3:
            desk.files.add("/work/out")

    desktop.on["key"] = press
    report = await go(
        desktop, {"do": "repeat", "steps": [KEY], "until": {"file": "/work/out"}}
    )
    assert desktop.kinds() == ["key"] * 3
    assert report.notes == ["1 repeat: held after round 3"]


async def test_a_file_is_waited_for_until_it_has_the_text(desktop):
    desktop.files.add("/tmp/log")
    until = {"file": "/tmp/log", "text": "Finished"}
    wait = {"do": "wait", "until": until, "timeout": 0.02}
    assert "Finished" in (await go(desktop, wait, KEY)).stopped
    desktop.logs["/tmp/log"] = "Started\nFinished\n"
    assert (await go(desktop, wait, KEY)).stopped == ""


async def test_repeat_in_vain_is_a_stop(desktop):
    report = await go(
        desktop,
        {"do": "repeat", "steps": [KEY], "times": 2, "until": {"file": "/none"}},
        CLICK,
    )
    assert desktop.kinds() == ["key", "key"]
    assert report.stopped_at == "1" and "after 2 rounds" in report.stopped


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        ({"exit": 3, "text": "no such file", "cut": False}, "ended with code 3"),
        ({"exit": None, "text": "", "cut": False}, "after 600 s"),
    ],
)
async def test_a_failed_script_ends_the_list(desktop, answer, says):
    desktop.on["run"] = lambda desk, step: answer
    report = await go(desktop, {"do": "run", "code": "x"}, KEY)
    assert says in report.stopped and answer["text"] in report.stopped
    assert desktop.kinds() == ["run"]


async def test_a_script_that_waits_for_its_program_does_not_end_the_list(desktop):
    answer = {"exit": None, "text": "opened", "cut": False, "waits": True}
    desktop.on["run"] = lambda desk, step: answer
    report = await go(desktop, {"do": "run", "code": "x"}, KEY)
    assert not report.stopped and desktop.kinds() == ["run", "key"]
    assert "opened" in report.notes[0]


async def test_the_gate_ends_a_running_wait(desktop):
    asked = 0

    def gate():
        nonlocal asked
        asked += 1
        if asked > 4:
            raise StepStopped("the user took over the screen")

    report = await asyncio.wait_for(
        go(desktop, {"do": "wait", "until": {"file": "/none"}}, KEY, gate=gate), 5
    )
    assert report.stopped == "the user took over the screen"
    assert desktop.kinds() == []


async def test_a_cancelled_list_releases_what_it_holds(desktop):
    held = asyncio.Event()

    async def wait_for_ever(desk, step):
        held.set()
        await asyncio.Event().wait()

    desktop.on["click"] = wait_for_ever
    task = asyncio.create_task(
        go(desktop, {"do": "hold", "keys": "ctrl", "steps": [CLICK]})
    )
    await asyncio.wait_for(held.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert desktop.let_go == 1


@pytest.mark.parametrize("ends", ["cancelled", "lost"])
async def test_a_recording_does_not_outlive_its_list(desktop, ends):
    """The desk would record on for nobody, and keep the sound."""
    desktop.plays = desk_sound
    there = asyncio.Event()

    async def end(desk, step):
        there.set()
        if ends == "lost":
            raise ScreenLostError("the connection to the screen ended")
        await asyncio.Event().wait()

    desktop.on["click"] = end
    listen = {"do": "listen", "seconds": 0.1}
    task = asyncio.create_task(go(desktop, listen, CLICK))
    await asyncio.wait_for(there.wait(), 5)
    if ends == "cancelled":
        task.cancel()
    with pytest.raises((asyncio.CancelledError, ScreenLostError)):
        await task
    assert desktop.unheard == 1


async def test_the_gate_ends_the_wait_for_a_recording(desktop):
    desktop.plays, desktop.plays_on = desk_sound, True
    done = 0

    def gate():
        nonlocal done
        done += 1
        if desktop.steps and done > 4:
            raise StepStopped("the user took over the screen")

    listen = {"do": "listen", "seconds": 3000}
    desktop.plays = lambda seconds: desk_sound(0.1)
    report = await asyncio.wait_for(go(desktop, listen, KEY, gate=gate), 5)
    assert report.stopped == "the user took over the screen"
    ((where, heard),) = report.sounds
    assert where == "1" and heard.seconds == pytest.approx(0.1)


async def test_pictures_in_between_keep_their_step(desktop):
    region = [0, 0, 50, 50]
    report = await go(desktop, CLICK, {"do": "picture", "region": region}, KEY)
    ((where, png, shown),) = report.pictures
    assert (where, shown) == ("2", tuple(region)) and png.startswith(b"\x89PNG")


async def test_a_wait_beside_a_part_that_never_stands_still(desktop):
    class Animated(FakeScreen):
        """A map of which a part always moves."""

        async def picture(self, region=None, *, pointer=True):
            self.odd = not getattr(self, "odd", False)
            desktop.paint((100, 50, 139, 89), "black" if self.odd else "white")
            return await super().picture(region, pointer=pointer)

    async def wait(seconds, **until):
        step = {"do": "wait", "until": until, "timeout": seconds}
        runner = StepRun(Animated(desktop), on_new_window=STOP, gate=lambda: None)
        return (await runner.go(checked_steps([CLICK, step], SIZE))).stopped

    part = [200, 100, 100, 100]
    assert await wait(10, still=1, region=part) == ""
    moves = await wait(0.05, still=1)
    left, top, width, height = json.loads(moves[moves.rindex("[") :])
    assert left <= 100 and top <= 50 and left + width >= 140 and top + height >= 90
    assert left + width <= 200 and top + height <= 120
    assert await wait(0.05, changed=True, region=part) != ""
    desktop.on["click"] = lambda desk, step: desk.paint((210, 110, 230, 130), "red")
    assert await wait(10, changed=True, region=part) == ""


async def test_text_without_an_effect_is_in_the_report_and_ends_nothing(desktop):
    desktop.on["type"] = lambda *_: {"text": "nothing changed"}
    report = await go(desktop, CLICK, {"do": "type", "text": "a"}, KEY)
    assert desktop.kinds() == ["click", "type", "key"]
    assert (report.stopped, report.notes) == ("", ["2 type: nothing changed"])
    # a repeat says it once and not in every round
    desktop.on["key"] = lambda *_: {"text": "nothing changed"}
    report = await go(desktop, {"do": "repeat", "times": 3, "steps": [KEY]})
    assert report.notes == ["1.1.1 key: nothing changed", "1 repeat: 3 rounds"]
