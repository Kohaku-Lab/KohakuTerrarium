"""Unit tests for :mod:`kohakuterrarium.core.output_wiring` (entries +
parser + prompt renderer)."""

import pytest

from kohakuterrarium.core.output_wiring import (
    OutputWiringEntry,
    PROMPT_FORMAT_JINJA,
    parse_wiring_list,
    render_prompt,
)


def test_a_name_and_a_mapping_are_read():
    full = {
        "to": "bob",
        "with_content": False,
        "prompt": "hello {source}",
        "prompt_format": "jinja",
        "allow_self_trigger": True,
    }
    assert parse_wiring_list(["alice", full]) == [
        OutputWiringEntry(to="alice"),
        OutputWiringEntry(**full),
    ]


@pytest.mark.parametrize(
    "written",
    [
        {"to": "bob"},
        [42],
        [{"with_content": True}],
        [{"to": "bob", "prompt_format": "yaml"}],
    ],
)
def test_wrong_wiring_is_refused(written):
    with pytest.raises(ValueError):
        parse_wiring_list(written)


@pytest.mark.parametrize(
    ("settings", "read"),
    [
        # A name that means nothing does not keep the message from its receiver.
        ({"prompt": "x:{missing}:y"}, "x::y"),
        (
            {"prompt": "Hello {{ source }}!", "prompt_format": PROMPT_FORMAT_JINJA},
            "Hello alice!",
        ),
    ],
)
def test_a_prompt_of_the_users_own_is_filled_in(settings, read):
    text = render_prompt(
        OutputWiringEntry(to="bob", **settings),
        source="alice",
        target="bob",
        content="hello",
        turn_index=1,
        source_event_type="user_input",
    )
    assert text == read
