"""``llm/stream/replay.py``: an answer that starts again is not shown twice."""

import pytest

from kohakuterrarium.llm.stream.replay import ReplayFilter


@pytest.mark.parametrize(
    ("attempts", "shown"),
    [
        ([["Hel", "lo"]], "Hello"),
        ([["Hel"], ["Hel", "lo", " world"]], "Hello world"),
        ([["Hello "], ["He", "llo wor", "ld"]], "Hello world"),
        ([["Hel"], ["Hello"]], "Hello"),
        ([["Hello world"], ["Hello"]], "Hello world"),
        ([["He"], ["Hello"], ["Hello wor", "ld"]], "Hello world"),
        ([["Hel", ""], ["", "Hel", "lo"]], "Hello"),
        # Another answer is passed on from where it differs.
        (
            [["The answer is 4"], ["The result equals 4"]],
            "The answer is 4The result equals 4",
        ),
        ([["Hello world"], ["Hello ", "there"]], "Hello worldthere"),
    ],
)
def test_only_what_is_new_of_an_attempt_is_shown(attempts, shown):
    replay, out = ReplayFilter(), ""
    for chunks in attempts:
        replay.begin_attempt()
        out += "".join(replay.feed(chunk) for chunk in chunks)
    assert out == shown
