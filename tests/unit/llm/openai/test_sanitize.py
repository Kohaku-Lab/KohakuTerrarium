"""``llm/openai/sanitize.py``: fields of KT that strict servers refuse are not sent."""

from copy import deepcopy

import pytest

from kohakuterrarium.llm.openai.sanitize import (
    strip_internal_message_fields,
    strip_kt_extras,
    strip_surrogates,
)

TEXT = {"type": "text", "text": "hi"}
IMAGE = {"type": "image_url", "image_url": {"url": "u", "detail": "low"}}


@pytest.mark.parametrize(
    ("part", "sent"),
    [
        (TEXT, TEXT),
        (IMAGE, IMAGE),
        ("raw", "raw"),
        ({"type": "video", "extra": "kept"}, {"type": "video", "extra": "kept"}),
        ({**TEXT, "ui_hint": "bold"}, TEXT),
        ({**IMAGE, "meta": {"source_name": "a.png"}}, IMAGE),
        ({**IMAGE, "image_url": {**IMAGE["image_url"], "badge": "x"}}, IMAGE),
    ],
)
def test_parts_carry_only_what_the_api_knows(part, sent):
    clean = {"role": "system", "content": [TEXT]}
    messages = [clean, {"role": "user", "content": [part]}]
    before = deepcopy(messages)
    out = strip_kt_extras(messages)
    assert out == [clean, {"role": "user", "content": [sent]}]
    assert messages == before
    assert out[0] is clean
    assert (out is messages) == (part == sent)


def test_state_of_kt_and_of_packages_is_not_sent():
    answer = {"role": "assistant", "content": "hi"}
    held = {**answer, "_kt_assistant_segments": [], "_kt_claude_code_turn": {"x": 1}}
    assert strip_internal_message_fields([held]) == [answer]
    clean = [answer]
    assert strip_internal_message_fields(clean) is clean


def test_only_half_characters_are_dropped():
    assert strip_surrogates("a\ud800b 🎉 漢字") == "ab 🎉 漢字"
