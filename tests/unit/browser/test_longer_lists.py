"""Unit tests for lists of actions that find controls by name, wait and repeat."""

import asyncio

import pytest

from kohakuterrarium.browser.errors import DriverTimeoutError, NoTabError
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.session import BrowserSession
from tests.helpers.browser_driver import ScriptedDialog, ScriptedDriver

NEXT = {"role": "link", "name": "Next"}


def page_number(number: int, of: int = 3) -> str:
    """Page ``number``; ``Next`` has another ref on each and is missing on the last."""
    lines = [f'- heading "Page {number}" [level=1] [ref=e1]']
    lines += [f'- button "Delete {n}" [ref=e{n + 1}]' for n in range(1, number + 1)]
    if number < of:
        lines.append(f'- link "Next" [ref=e{number + 2}] [cursor=pointer]')
    return "\n".join(lines)


@pytest.fixture
async def made(tmp_path):
    def setup(browser):
        browser.page._url = "http://shop.test/1"
        browser.page.snapshot_text = page_number(1)

    driver = ScriptedDriver(setup)
    values = {"action_timeout_s": 0.4, "nav_timeout_s": 0.5}
    session = BrowserSession(
        BrowserOptions.from_mapping(values),
        downloads_dir=tmp_path / "downloads",
        driver=driver,
        close_stage_timeout=0.1,
        settle_grace=0.001,
    )
    await session.snapshot()
    yield session, driver.browser.page
    await session.close()


def turn_pages(page, of: int = 3) -> None:
    """A click on ``Next`` loads the page after this one."""
    page.number = 1

    def click(ref, **_):
        if page.number < of and ref == f"e{page.number + 2}":
            page.number += 1
            page.load(f"http://shop.test/{page.number}", page_number(page.number, of))

    page.handlers["click"] = click


def clicks(page) -> list[str]:
    return [call["ref"] for name, call in page.calls if name == "click"]


class TestFindingByName:
    async def test_a_list_goes_on_over_new_pages(self, made):
        session, page = made
        turn_pages(page)
        result = await session.act(
            [
                {"kind": "click", **NEXT},
                {"kind": "wait", "until": {"control": {"name": "Delete 2"}}},
                {"kind": "click", **NEXT},
            ]
        )
        assert result.meta["ok"], result.text
        assert '1. click link "Next": done' in result.text
        assert page.number == 3 and clicks(page) == ["e3", "e4"]

    async def test_a_ref_of_the_first_page_presses_nothing_on_the_second(self, made):
        session, page = made
        turn_pages(page)
        result = await session.act(
            [{"kind": "click", **NEXT}, {"kind": "click", "ref": "e3"}]
        )
        assert clicks(page) == ["e3"]
        assert "2. click e3: failed" in result.text

    async def test_two_of_the_same_name_press_nothing_and_are_listed(self, made):
        session, page = made
        page.snapshot_text = (
            '- region "Results" [ref=e1]:\n  - link "Next" [ref=e2]\n'
            '- region "Comments" [ref=e3]:\n  - link "next" [ref=e4]'
        )
        result = await session.act([{"kind": "click", **NEXT}])
        assert result.is_error and clicks(page) == []
        status, _, inside = result.text.partition("page_content")
        assert "2 controls are called this (e2, e4)" in status
        assert "Results" not in status
        assert 'link "Next" [ref=e2] in region "Results"' in inside
        assert 'link "next" [ref=e4] in region "Comments"' in inside
        second = await session.act([{"kind": "click", **NEXT, "nth": 2}])
        listed = await session.act([{"kind": "click", "ref": "e2"}])
        assert second.meta["ok"] and listed.meta["ok"], second.text + listed.text
        assert clicks(page) == ["e4", "e2"]
        third = await session.act([{"kind": "click", **NEXT, "nth": 3}])
        assert "only 2 called this" in third.text and clicks(page) == ["e4", "e2"]

    @pytest.mark.parametrize(
        ("row", "pressed"),
        [
            ("Order 1", ["e2"]),
            ("order 12", ["e3"]),
            ("Order", []),
            ("Order 3", []),
            ("안나", ["e4"]),
        ],
    )
    async def test_words_of_the_row_choose_one_of_many(self, made, row, pressed):
        session, page = made
        names = ("Order 1", "Order 12", "안나의 주문")
        page.snapshot_text = "- table:\n" + "\n".join(
            f'  - row "{name} Edit":\n    - cell "{name}"\n'
            f'    - button "Edit" [ref=e{number}]'
            for number, name in enumerate(names, 2)
        )
        await session.act([{"kind": "click", "name": "Edit", "row": row}])
        assert clicks(page) == pressed

    async def test_a_list_that_opens_an_address_needs_no_tab_before(self, made):
        session, _ = made
        await session.tab_close()
        with pytest.raises(NoTabError):
            await session.act([{"kind": "press", "key": "a"}])
        opened = await session.act(
            [
                {"kind": "open", "url": "http://shop.test/9"},
                {"kind": "press", "key": "a"},
            ]
        )
        assert opened.meta["ok"], opened.text
        assert opened.meta["url"] == "http://shop.test/9"

    async def test_a_name_that_only_begins_the_same_is_named_not_pressed(self, made):
        session, page = made
        page.snapshot_text = '- button "Next chapter" [ref=e2]\n- link "Help" [ref=e3]'
        result = await session.act([{"kind": "click", **NEXT}])
        assert clicks(page) == []
        assert "no control is called this within 0.4 s" in result.text
        assert 'called alike: 1. button "Next chapter" [ref=e2]' in result.text
        assert '"Help" [ref=e3]' not in result.text.split("called alike")[1][:60]

    async def test_a_control_that_comes_later_or_is_disabled_is_waited_for(self, made):
        session, page = made
        texts = iter(
            [
                "- paragraph [ref=e1]: Loading",
                '- button "Send" [disabled] [ref=e2]',
                '- button "Send" [ref=e2]',
            ]
        )
        page.handlers["snapshot"] = lambda **_: next(texts, '- button "Send" [ref=e2]')
        result = await session.act([{"kind": "click", "name": "Send"}])
        assert result.meta["ok"], result.text
        assert clicks(page) == ["e2"]
        page.handlers["snapshot"] = lambda **_: '- button "Send" [disabled] [ref=e2]'
        result = await session.act([{"kind": "click", "name": "Send"}])
        assert "stayed disabled for 0.4 s" in result.text and clicks(page) == ["e2"]

    async def test_text_in_a_field_is_not_its_name(self, made):
        session, page = made
        page.snapshot_text = "- textbox [ref=e2]: Next"
        result = await session.act([{"kind": "click", "name": "Next"}])
        assert "no control is called this" in result.text and clicks(page) == []


class TestRepeat:
    async def test_it_ends_when_the_condition_holds(self, made):
        session, page = made
        turn_pages(page)
        result = await session.act(
            [
                {
                    "kind": "repeat",
                    "steps": [{"kind": "click", **NEXT}],
                    "until": {"control_gone": NEXT},
                },
                {"kind": "click", "name": "Delete 3"},
            ]
        )
        assert (
            '1. repeat until link "Next" gone: done — held after round 2' in result.text
        )
        assert '2. click "Delete 3": done' in result.text and page.number == 3
        assert clicks(page) == ["e3", "e4", "e4"]

    async def test_times_that_run_out_are_told_and_end_the_list(self, made):
        session, page = made
        turn_pages(page, of=9)
        result = await session.act(
            [
                {
                    "kind": "repeat",
                    "steps": [{"kind": "click", **NEXT}],
                    "times": 3,
                    "until": {"control_gone": NEXT},
                },
                {"kind": "click", **NEXT},
            ]
        )
        assert "failed — still not so after 3 rounds" in result.text
        assert '2. click link "Next": not executed' in result.text
        assert len(clicks(page)) == 3 and result.is_error

    async def test_a_control_that_hides_while_it_works_is_not_gone(self, made):
        session, page = made
        shown = page_number(1)
        clicked_at = []

        def click(**_):
            clicked_at.append(asyncio.get_running_loop().time())

        def look(**_):
            now = asyncio.get_running_loop().time()
            busy = clicked_at and now - clicked_at[-1] < 0.8
            return "- status [ref=e9]: Loading" if busy else shown

        page.handlers.update(click=click, snapshot=look)
        again = {"kind": "repeat", "steps": [{"kind": "click", **NEXT}], "times": 2}
        result = await session.act([{**again, "until": {"control_gone": NEXT}}])
        assert "still not so after 2 rounds" in result.text and len(clicked_at) == 2

    async def test_the_end_may_come_after_the_last_look(self, made):
        session, page = made
        looks = []

        def text(**_):
            looks.append(1)
            if len(looks) == 2:
                page.snapshot_text = '- heading "The end" [ref=e1]'
            if len(looks) < 3:
                raise DriverTimeoutError("no such text")

        page.handlers["wait_for_text"] = text
        again = {"kind": "repeat", "steps": [{"kind": "click", **NEXT}]}
        result = await session.act([{**again, "until": {"text": "The end"}}])
        assert "1. repeat until text: done — held after round 2" in result.text
        assert len(clicks(page)) == 2

    async def test_without_a_condition_all_rounds_are_done(self, made):
        session, page = made
        step = {"kind": "press", "key": "End"}
        result = await session.act([{"kind": "repeat", "steps": [step], "times": 4}])
        assert "1. repeat: done — 4 rounds" in result.text
        assert page.names().count("press") == 4

    async def test_a_failure_inside_names_the_round_and_the_step(self, made):
        session, page = made
        turn_pages(page)
        steps = [{"kind": "press", "key": "End"}, {"kind": "click", **NEXT}]
        result = await session.act([{"kind": "repeat", "steps": steps, "times": 9}])
        assert (
            '1. repeat: failed — at 1.3.2 click link "Next": no control is called'
            in result.text
        )
        assert len(clicks(page)) == 2

    async def test_a_page_that_shows_nothing_yet_has_nothing_gone(self, made):
        session, page = made
        shown = iter(["", "", ""])
        page.handlers["snapshot"] = lambda **_: next(shown, page.snapshot_text)
        wait = {"kind": "wait", "until": {"control_gone": NEXT}}
        result = await session.act([wait])
        assert result.is_error
        assert "it is still there after 0.4 s" in result.text

    async def test_an_interrupt_ends_it_in_the_middle(self, made):
        session, page = made
        step = {"kind": "press", "key": "End"}
        task = asyncio.create_task(
            session.act([{"kind": "repeat", "steps": [step], "times": 1000}])
        )
        while page.names().count("press") < 3:
            await asyncio.sleep(0.005)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        pressed = page.names().count("press")
        await asyncio.sleep(0.1)
        assert page.names().count("press") == pressed < 1000
        assert (await session.snapshot()).text.startswith("[t1]")

    async def test_a_dialog_inside_ends_the_list_until_it_is_answered(self, made):
        session, page = made

        async def ask(**_):
            await page.open_dialog(ScriptedDialog("confirm", "Leave?")).answered

        page.handlers["press"] = ask
        step = {"kind": "press", "key": "End"}
        result = await session.act([{"kind": "repeat", "steps": [step], "times": 5}])
        assert "1. repeat: dialog pending — at 1.1.1 press End" in result.text
        assert page.names().count("press") == 1
