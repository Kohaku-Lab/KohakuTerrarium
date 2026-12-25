"""What the keys of a terminal do in the composer, and how they are decoded."""

import asyncio
from types import SimpleNamespace

import pytest
from prompt_toolkit.application import Application, create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.input.ansi_escape_sequences import ANSI_SEQUENCES
from prompt_toolkit.input.vt100_parser import Vt100Parser
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import Layout
from prompt_toolkit.output import DummyOutput

import kohakuterrarium.builtins.cli_rich.composer as composer
import kohakuterrarium.builtins.cli_rich.pasting as pasting


def _decode(sequence: str) -> list:
    keys = []
    parser = Vt100Parser(keys.append)
    parser.feed(sequence)
    parser.flush()
    return keys


MARKED = "\x1b[200~a\rb\x1b[201~"


@pytest.mark.parametrize(
    "reads, sent, draft",
    [
        (["Tell me a story\r"], ["Tell me a story"], ""),
        (["one\rtwo"], [], "one\ntwo"),
        (["\tone\r"], ["focus", "one"], ""),
        (["if a:\r\tb\tc\r"], [], "if a:\n\tb\tc\n"),
        (["one\rtwo\r"], [], "one\ntwo\n"),
        (["one\rtw", "o\r"], [], "one\ntwo\n"),
        ([("one\r", "two\rthree")], [], "one\ntwo\nthree"),
        (["one\rtwo", 1.0, "\r"], ["one\ntwo"], ""),
        ([("one\r", "\r")], ["one"], ""),
        (["hel", "lo\r"], ["hello"], ""),
        ([MARKED], [], "a\nb"),
        ([MARKED + "\rtwo\rthree\r"], ["a\nb", "two", "three"], ""),
        ([MARKED + "\r", "one\rtwo\r"], ["a\nb", "one", "two"], ""),
    ],
    ids=[
        "typed ahead",
        "unmarked paste",
        "tab typed ahead",
        "tabs in a paste",
        "its last line ends too",
        "it comes in pieces",
        "a piece ends with a line",
        "enter pressed after it",
        "enter held down",
        "the end of a word came late",
        "marked paste",
        "typed behind a marked paste",
        "typed after one",
    ],
)
async def test_enter_sends_unless_it_is_a_line_of_a_paste(
    reads, sent, draft, monkeypatch
):
    """A number is a pause; of a tuple, the second piece arrives while the box waits."""
    said: list[str] = []
    later: list[str] = []
    now = 0.0
    box = composer.Composer(
        on_submit=said.append, on_focus_next=lambda: said.append("focus") or True
    )
    with create_pipe_input() as pipe, create_app_session(pipe, DummyOutput()):
        app = Application(layout=Layout(box.text_area), key_bindings=box.key_bindings)
        keys, taken = app.key_processor, asyncio.Event()

        def wait(_seconds: float) -> None:
            if later:
                pipe.send_text(later.pop())

        clock = SimpleNamespace(monotonic=lambda: now, sleep=wait)
        monkeypatch.setattr(pasting, "time", clock)
        keys.after_key_press += lambda _: keys.input_queue or taken.set()
        running = asyncio.create_task(app.run_async())
        for piece in reads:
            taken.clear()
            if isinstance(piece, float):
                now += piece
                continue
            if isinstance(piece, tuple):
                piece, behind = piece
                later.append(behind)
            pipe.send_text(piece)
            await asyncio.wait_for(taken.wait(), 10)
        app.exit()
        await running
    assert (said, box.text_area.text) == (sent, draft)


@pytest.mark.parametrize(
    "open_box, typed, picked, draft",
    [
        (True, "2", ["2"], ""),
        (True, "a2", [], "a2"),
        (False, "2", [], "2"),
    ],
)
async def test_a_digit_answers_the_question_unless_something_is_written(
    open_box, typed, picked, draft
):
    seen: list[str] = []

    def question(key: str) -> bool:
        if open_box and key.isdigit():
            seen.append(key)
        return open_box and key.isdigit()

    box = composer.Composer(on_submit=seen.append, picker_key_handler=question)
    with create_pipe_input() as pipe, create_app_session(pipe, DummyOutput()):
        app = Application(layout=Layout(box.text_area), key_bindings=box.key_bindings)
        taken = asyncio.Event()
        app.key_processor.after_key_press += lambda keys: (
            keys.input_queue or taken.set()
        )
        running = asyncio.create_task(app.run_async())
        pipe.send_text(typed)
        await asyncio.wait_for(taken.wait(), 10)
        app.exit()
        await running
    assert (seen, box.text_area.text) == (picked, draft)


@pytest.mark.parametrize("captures", [True, False], ids=["dialog open", "no dialog"])
async def test_a_paste_goes_where_the_keys_go(captures):
    """A key pasted into a form of the settings is not left in the message box."""
    dialog: list[str] = []
    box = composer.Composer(
        on_submit=dialog.append,
        picker_captures_input=lambda: captures,
        picker_text_handler=dialog.append,
    )
    with create_pipe_input() as pipe, create_app_session(pipe, DummyOutput()):
        app = Application(layout=Layout(box.text_area), key_bindings=box.key_bindings)
        taken = asyncio.Event()
        app.key_processor.after_key_press += lambda keys: (
            keys.input_queue or taken.set()
        )
        running = asyncio.create_task(app.run_async())
        pipe.send_text(MARKED)
        await asyncio.wait_for(taken.wait(), 10)
        app.exit()
        await running
    expected = (["a\nb"], "") if captures else ([], "a\nb")
    assert (dialog, box.text_area.text) == expected


def test_existing_enhanced_keyboard_families_remain_registered() -> None:
    assert ANSI_SEQUENCES["\x1b[27u"] == Keys.Escape
    assert ANSI_SEQUENCES["\x1b[13u"] == Keys.ControlM
    assert ANSI_SEQUENCES["\x1b[9u"] == Keys.ControlI
    assert ANSI_SEQUENCES["\x1b[127u"] == Keys.ControlH
    assert ANSI_SEQUENCES["\x1b[13;2u"] == composer.SHIFT_ENTER_KEY
    assert ANSI_SEQUENCES["\x1b[13;5u"] == composer.CTRL_ENTER_KEY
    assert ANSI_SEQUENCES["\x1b[13;6u"] == composer.CTRL_SHIFT_ENTER_KEY


def test_kitty_functional_key_press_repeat_and_release_are_consumed() -> None:
    plain = {
        "A": Keys.Up,
        "B": Keys.Down,
        "C": Keys.Right,
        "D": Keys.Left,
        "E": Keys.Ignore,
        "F": Keys.End,
        "H": Keys.Home,
        "P": Keys.F1,
        "Q": Keys.F2,
        "S": Keys.F4,
    }
    for final, expected in plain.items():
        for event in ("", ":1", ":2"):
            decoded = _decode(f"\x1b[1;1{event}{final}")
            assert [key.key for key in decoded] == [expected]
        released = _decode(f"\x1b[1;1:3{final}")
        assert [key.key for key in released] == [Keys.Ignore]


def test_kitty_modified_functional_keys_mirror_prompt_toolkit_mappings() -> None:
    finals = "ABCDEFHPQS"
    for final in finals:
        for modifiers in range(2, 9):
            press = f"\x1b[1;{modifiers}{final}"
            expected = [key.key for key in _decode(press)]
            for event in (":1", ":2"):
                decoded = _decode(f"\x1b[1;{modifiers}{event}{final}")
                assert [key.key for key in decoded] == expected
            released = _decode(f"\x1b[1;{modifiers}:3{final}")
            assert [key.key for key in released] == [Keys.Ignore]


def test_enhanced_keyboard_registration_is_idempotent() -> None:
    before = dict(ANSI_SEQUENCES)
    composer._register_enhanced_keyboard_keys()
    composer._register_enhanced_keyboard_keys()
    assert ANSI_SEQUENCES == before
