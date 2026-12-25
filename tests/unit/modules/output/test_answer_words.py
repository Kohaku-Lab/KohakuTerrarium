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
