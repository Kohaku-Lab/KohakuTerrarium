"""The page shows the user's answer, and none of what its creature is told with it."""

import re
from pathlib import Path

import pytest

from kohakuterrarium.modules.output.questions import model

PAGE = Path(__file__).parents[4] / "src/kohakuterrarium-frontend/src"
PRESSED = re.search(
    r"const PRESSED =\s*/(.*)/$",
    (PAGE / "state/message/pressed.js").read_text(encoding="utf-8"),
    re.M,
)[1]


@pytest.mark.parametrize("order", model._ORDERS)
def test_the_page_knows_every_order_that_follows_a_yes(order):
    """One it does not know stands in the chat as if the user had written it."""
    said = f"{model.YES}{order}\nand my own words"
    assert model.without_orders(said) == "yes\nand my own words"
    assert said[re.match(PRESSED, said).end() :] == "\nand my own words"


@pytest.mark.parametrize(
    ("tool", "yes", "is_read"),
    [
        ("browser_act", "I press “Confirm”.", False),
        ("browser_act", "", True),
        ("bash", "I merge it.", True),
    ],
)
def test_a_sentence_stands_for_the_calls_of_tools_but_never_for_a_command(
    tool, yes, is_read
):
    spec = {
        "title": "Book it?",
        "yes": yes,
        "then": [{"tool": tool, "shown": "THE CALL"}],
    }
    told = model.in_full(spec)
    assert ("THE CALL" in told) is ("After a yes" in told) is is_read
    # Who manages KT for the user reads all of it.
    assert "THE CALL" in model.in_full(spec, every_call=True)
