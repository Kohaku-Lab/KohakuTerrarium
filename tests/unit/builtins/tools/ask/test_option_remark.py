"""An option asks for a remark when its asker says so, or when its note does."""

import pytest

from kohakuterrarium.builtins.tools.ask.shown import Shelf
from kohakuterrarium.builtins.tools.ask.spec import question_event


@pytest.mark.parametrize(
    "option, remark",
    [
        ({"note": "say in a remark who pays return postage"}, True),
        ({"note": "請在備註寫由誰付運費"}, True),
        ({"note": "bitte in einer Bemerkung sagen, wer zahlt"}, True),
        ({"remark": "who pays"}, "who pays"),
        ({"note": "short", "remark": "true"}, "short"),
        ({"note": "say in a remark who pays", "remark": False}, None),
        ({"note": "a page with comments of readers below"}, None),
        ({"note": "as in the logo"}, None),
        ({}, None),
    ],
)
async def test_which_options_ask_for_a_remark(option, remark):
    options = [{"name": "Send it back", **option}, "Keep it"]
    event = await question_event(
        {"title": "And now?", "options": options}, None, Shelf()
    )
    first, second = event.payload["options"]
    wanted = option["note"] if remark is True else remark
    assert first.get("remark") == wanted and "remark" not in second
