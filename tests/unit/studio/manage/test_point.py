"""``kt_point``: the steps a manager composes, before a page gets them."""

import asyncio
import re

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.studio.identity.llm.default import set_default
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.know.settings.show import ENTRIES
from kohakuterrarium.studio.manage.point.pages import pages_of
from kohakuterrarium.studio.manage.point.point import look_at_page, point

GOOD = {"control": "provider.name", "text": "A short name."}
OF_THE_HOST = (
    *("key.edit:", "provider.add", "model.default", "setup.way:", "mcp.add"),
    *("way.open:", "pair.show", "device.remove:", "account.new", "machine.switch"),
)


class _Node:
    @property
    def engine(self):
        return self


class _PageThatShows:
    """The stream of a page the user looks at, which shows every guide."""

    def __init__(self):
        self.said = asyncio.Queue()
        self.said.put_nowait({"type": "here", "visible": True})

    def put_nowait(self, frame):
        self.said.put_nowait({"type": "answer", "ask": frame["ask"], "shown": True})

    async def receive(self):
        return await self.said.get()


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
        ([{**GOOD, "control": "way.open"}], "written way.open:NAME.*Nothing is marked"),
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
    whole, own = [
        re.split(r"[\s,]+", await look_at_page(_Node(), who)) for who in (owner, user)
    ]
    assert set(OF_THE_HOST) <= set(whole) and not set(OF_THE_HOST) & set(own)
    assert {"chat.add", "machine.menu:"} <= set(own)
    with pytest.raises(InvalidRequestError, match="whoever runs this KT"):
        await point(
            _Node(), user, {"steps": [{"control": "account.new", "text": "Here."}]}
        )


async def test_every_setting_can_be_framed_where_its_part_is(tmp_path):
    node, owner = _Node(), _reach(tmp_path, runs_host=True)
    here = Here(node, owner)
    parts = [e for e in ENTRIES if e.page.startswith("settings/") and e.there(here)]
    for few in (parts[i : i + 20] for i in range(0, len(parts), 20)):
        steps = [{"control": f"setting:{e.id}", "text": "Here."} for e in few]
        await point(node, owner, {"steps": steps})
        shown = pages_of(node).last_guide().steps
        assert [step["place"] for step in shown] == [e.page for e in few]
    link = (await point(node, owner, {"steps": steps[:1]})).text
    assert f"/?open={'/'.join(few[0].page.split('/')[:2])}&point=" in link
    user = _reach(tmp_path, id=2, runs_host=False)
    for name, who in (("nothing", owner), ("pearls", owner), ("keys", user)):
        steps = [{"control": f"setting:{name}", "text": "Here."}]
        with pytest.raises(InvalidRequestError, match="no control"):
            await point(node, who, {"steps": steps})


async def test_a_step_belongs_to_what_an_earlier_one_opened(tmp_path):
    named = ["key.edit:qwen", "key.edit.openai", "key.field", "key.save:"]
    node = _Node()
    steps = [{"control": name, "text": "Here."} for name in named]
    await point(node, _reach(tmp_path, runs_host=True), {"steps": steps})
    shown = [step["control"] for step in pages_of(node).last_guide().steps]
    keys = ["key.edit:qwen", "key.edit:openai", "key.field:openai", "key.save:openai"]
    assert shown == keys


@pytest.mark.parametrize(
    ("keys", "default", "last", "says"),
    [
        ((), "", "key.save:opencode-go", "Call kt_point again now"),
        ((), "other/m", "key.save:openrouter", "Call kt_point again now"),
        ((), "", "key.save:openrouter", "new creatures start with openrouter/"),
        (("openai",), "openai/m", "key.save:openrouter", "offer to show the rest"),
        ((), "openrouter/m", "key.save:openrouter", "start with openrouter/m."),
        ((), "", "model.default", ""),
    ],
)
async def test_what_a_saved_key_leaves_the_user_with_is_told(
    tmp_path, keys, default, last, says
):
    for provider in keys:
        save_api_key(provider, "k")
    set_default(default)
    node, page = _Node(), _PageThatShows()
    open_page = asyncio.ensure_future(pages_of(node).follow(page))
    await asyncio.sleep(0)
    steps = {"steps": [{"control": last, "text": "Save it."}]}
    told = (await point(node, _reach(tmp_path, runs_host=True), steps)).text
    open_page.cancel()
    assert "It is shown now" in told
    assert says in told if says else "new creatures" not in told


async def test_a_lesson_begins_in_the_page_and_an_account_gets_none_of_the_host(
    tmp_path,
):
    node, page = _Node(), _PageThatShows()
    open_page = asyncio.ensure_future(pages_of(node).follow(page))
    await asyncio.sleep(0)
    told = (
        await point(node, _reach(tmp_path, runs_host=True), {"lesson": "studio"})
    ).text
    assert "The lesson has begun" in told
    guide = pages_of(node).last_guide()
    assert guide.lesson == "studio" and guide.steps[0]["control"] == "studio.sentence"
    user = _reach(tmp_path, id=2, runs_host=False, accounts={"on": True, "name": "bob"})
    with pytest.raises(InvalidRequestError, match="no lesson 'outside'.*graph"):
        await point(node, user, {"lesson": "outside"})
    open_page.cancel()


async def test_the_way_to_the_computer_is_a_lesson_only_where_kt_runs_on_a_phone(
    tmp_path, monkeypatch
):
    node, owner = _Node(), _reach(tmp_path, runs_host=True)
    with pytest.raises(InvalidRequestError, match="no lesson 'to-computer'"):
        await point(node, owner, {"lesson": "to-computer"})
    open_page = asyncio.ensure_future(pages_of(node).follow(_PageThatShows()))
    await asyncio.sleep(0)
    monkeypatch.setenv("KT_PROFILE", "mobile")
    await point(node, owner, {"lesson": "to-computer"})
    assert pages_of(node).last_guide().steps[0]["control"] == "place.choose"
    open_page.cancel()
