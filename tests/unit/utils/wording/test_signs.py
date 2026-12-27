"""A sign that nobody sees is shown, by the cases that the web page passes too."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.utils.wording.signs import signs_shown

FIXTURES = Path(__file__).parents[3] / "fixtures"
CASES = json.loads((FIXTURES / "hidden_signs.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("text", "shown"), CASES)
def test_a_hidden_sign_is_shown(text, shown):
    assert signs_shown(text) == shown
