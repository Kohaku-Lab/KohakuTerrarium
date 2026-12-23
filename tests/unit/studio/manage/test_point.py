"""``kt_point``: the steps a manager composes, before a page gets them."""

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.point.point import look_at_page, point

GOOD = {"control": "provider.name", "text": "A short name."}
OF_THE_HOST = (
    *("key.edit:", "provider.add", "model.default", "setup.way:", "mcp.add"),
    *("way.open:", "pair.show", "device.remove:", "account.new"),
)


class _Node:
    @property
    def engine(self):
        return self


def _reach(tmp_path, **about) -> Reach:
    return Reach(session_dir=tmp_path, server=lambda: about, user_id=about.get("id"))


@pytest.mark.parametrize(
    ("steps", "says"),
    [
        (None, "a list of 1 to 20"),
        ([], "a list of 1 to 20"),
        ([GOOD] * 21, "a list of 1 to 20"),
        ("[{", "no JSON"),
        (["provider.name"], "Step 1 needs a control and a text"),
        ([GOOD, {"control": "provider.save"}], "Step 2 needs a control and a text"),
        ([{**GOOD, "text": "x" * 301}], "too long"),
        ([{**GOOD, "done": "pressed"}], "click, filled, gone, next"),
        ([{**GOOD, "control": "provider.nam"}], "Near it: provider.name"),
        ([{**GOOD, "control": "provider.name:mine"}], "no control"),
        ([{**GOOD, "control": "key.edit:"}], "needs a name behind it"),
        ([{**GOOD, "unless": ["provider.save", "nothing"]}], "no control 'nothing'"),
    ],
)
async def test_a_step_that_no_page_could_show_is_told(tmp_path, steps, says):
    with pytest.raises(InvalidRequestError, match=says):
        await point(_Node(), _reach(tmp_path, runs_host=True), {"steps": steps})


async def test_an_account_is_shown_only_what_its_page_has(tmp_path):
    accounts = {"accounts": {"on": True, "name": "bob"}, "machines": {"takes": True}}
    owner = _reach(tmp_path, runs_host=True, **accounts)
    user = _reach(tmp_path, id=2, runs_host=False, **accounts)
    whole, own = await look_at_page(_Node(), owner), await look_at_page(_Node(), user)
    for name in OF_THE_HOST:
        assert f"- {name} (" in whole
        assert f"- {name} (" not in own
    assert "- chat.add (" in own and "- machine.add (" in own
    with pytest.raises(InvalidRequestError, match="whoever runs this KT"):
        await point(
            _Node(), user, {"steps": [{"control": "account.new", "text": "Here."}]}
        )
