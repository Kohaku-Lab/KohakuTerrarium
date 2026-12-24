"""Old pictures of a screen leave a request: which ones, and that the rest stays alike."""

import random

import pytest

from kohakuterrarium.core.conversation.old_pictures import (
    BLOCK,
    LEFT_OUT,
    LOOKS_KEPT,
    without_old_pictures,
)

WHOLE, PART = "screen now", "part of the screen now"


def _picture(name: str, source: str = "computer") -> dict:
    meta = {"source_type": source, "source_name": name}
    return {"type": "image_url", "image_url": {"url": "x"}, "meta": meta}


def _look(*parts: dict) -> list[dict]:
    said = {"type": "text", "text": "1 step done."}
    return [
        {"role": "assistant", "content": ""},
        {"role": "tool", "tool_call_id": "c", "content": [said, *parts]},
    ]


def _names(messages: list[dict]) -> list[str]:
    parts = [part for message in messages for part in message["content"] or ()]
    return [
        part["meta"]["source_name"] if part["type"] == "image_url" else LEFT_OUT
        for part in parts
        if part["type"] == "image_url" or part["text"] == LEFT_OUT
    ]


@pytest.mark.parametrize("seed", range(4))
def test_requests_begin_alike_until_a_block_leaves(seed):
    """A cut that moved with each look would cost the provider's cache every time."""
    draw, messages, before = (
        random.Random(seed),
        [{"role": "user", "content": []}],
        [],
    )
    cuts = shown = 0
    for _ in range(150):
        looks = [
            _picture(draw.choice((WHOLE, PART))) for _ in range(draw.randint(0, 4))
        ]
        shown += len(looks)
        messages += _look(*looks)
        now = without_old_pictures(messages)
        if now[: len(before)] != before:
            cuts += 1
            assert _names(now).count(LEFT_OUT) % BLOCK == 0
        assert now[-2 * LOOKS_KEPT :] == messages[-2 * LOOKS_KEPT :]
        assert WHOLE in _names(now) or WHOLE not in _names(messages)
        before = now
    assert cuts >= (shown - 40) // BLOCK - 1 and cuts > 1


def test_what_later_parts_are_told_against_stays():
    messages = _look(_picture(WHOLE))
    for _ in range(3 * BLOCK):
        messages += _look(_picture(PART))
    assert without_old_pictures(messages) == messages
    messages += _look(_picture(WHOLE))
    assert _names(without_old_pictures(messages)).count(LEFT_OUT) == 2 * BLOCK


def test_pictures_of_the_user_and_of_files_stay():
    messages = []
    for _ in range(3 * BLOCK):
        messages += _look(_picture("a.png", "file"), _picture(WHOLE))
    names = _names(without_old_pictures(messages))
    assert names.count("a.png") == 3 * BLOCK and LEFT_OUT in names
