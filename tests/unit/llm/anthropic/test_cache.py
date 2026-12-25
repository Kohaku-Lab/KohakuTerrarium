"""``llm/anthropic/cache.py``: where the four cache marks go on an OpenAI-shaped request."""

from copy import deepcopy

import pytest

from kohakuterrarium.llm.anthropic.cache import (
    apply_anthropic_cache_markers,
    is_anthropic_endpoint,
)

MARK = {"cache_control": {"type": "ephemeral"}}
SYSTEM = {"role": "system", "content": "s"}
IMAGE = {"type": "image_url", "image_url": {}}


def says(role, content):
    return {"role": role, "content": content}


def marked(role, content):
    return says(role, [{"type": "text", "text": content, **MARK}])


@pytest.mark.parametrize(
    ("messages", "sent"),
    [
        ([], []),
        (
            [SYSTEM, says("user", "1"), says("assistant", "2")]
            + [says("user", "3"), says("assistant", "4")],
            [marked("system", "s"), says("user", "1"), marked("assistant", "2")]
            + [marked("user", "3"), marked("assistant", "4")],
        ),
        (
            [says("user", "0"), says("user", "1"), says("assistant", "2")]
            + [says("tool", "result"), says("user", "3"), says("assistant", "4")],
            [says("user", "0"), marked("user", "1"), marked("assistant", "2")]
            + [says("tool", "result"), marked("user", "3"), marked("assistant", "4")],
        ),
        (
            [says("user", [{"type": "text", "text": "a"}, {"type": "text"}, IMAGE])],
            [
                says(
                    "user",
                    [{"type": "text", "text": "a"}, {"type": "text", **MARK}, IMAGE],
                )
            ],
        ),
        (
            [says("user", [IMAGE]), says("user", ""), says("assistant", None)],
            [says("user", [IMAGE]), says("user", ""), says("assistant", None)],
        ),
    ],
)
def test_the_system_text_and_the_last_messages_are_marked(messages, sent):
    before = deepcopy(messages)
    assert apply_anthropic_cache_markers(messages) == sent
    assert messages == before


@pytest.mark.parametrize(
    ("url", "name", "expected"),
    [
        ("https://api.anthropic.com/v1", None, True),
        (None, "Anthropic", True),
        ("https://openrouter.ai/api", "openrouter", False),
        (None, None, False),
    ],
)
def test_which_endpoint_caches_by_marks(url, name, expected):
    assert is_anthropic_endpoint(url, name) is expected
