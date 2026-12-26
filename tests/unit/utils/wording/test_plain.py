"""What a text written in Markdown says, by the cases that the web page passes too."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.utils.wording.plain import plain_text

FIXTURES = Path(__file__).parents[3] / "fixtures"
CASES = json.loads((FIXTURES / "plain_text.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("text", "plain"), CASES["one_line"])
def test_on_one_line(text, plain):
    assert " ".join(plain_text(text).split()) == plain


@pytest.mark.parametrize(
    ("text", "plain"), CASES["lines"] + [[text, text] for text in CASES["alone"]]
)
def test_line_by_line(text, plain):
    assert plain_text(text) == plain
