"""Which title of a session takes the place of which."""

import pytest

from kohakuterrarium.studio.sessions.summary import record


@pytest.mark.parametrize(
    "held, source, configured, expected",
    [
        (None, "heuristic", "llm", True),
        ("user", "llm", "llm", False),
        ("llm", "heuristic", "llm", False),
        ("llm", "compaction", "llm", False),
        ("heuristic", "compaction", "llm", True),
        ("heuristic", "heuristic", "llm", True),
        ("llm", "heuristic", "heuristic", True),
        ("compaction", "heuristic", "compaction", False),
    ],
)
def test_should_replace_never_downgrades_except_to_the_configured_source(
    held, source, configured, expected
):
    current = {"text": "t", "source": held} if held else {}
    assert record.should_replace(current, source, configured) is expected
