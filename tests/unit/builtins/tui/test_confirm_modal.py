"""The Textual confirm modal: a long detail scrolls while the buttons stay on screen."""

from textual.app import App

from kohakuterrarium.builtins.tui.widgets.ui_event_modals import BusConfirmModal
from tests.helpers.waiting import wait_until

OPTIONS = [{"id": "allow_once", "label": "Allow"}, {"id": "deny", "label": "Deny"}]


async def test_a_long_detail_scrolls_to_its_end_and_buttons_stay_reachable():
    results = []
    detail = "\n".join(f"step {i} [bold]" for i in range(200))
    app = App()
    async with app.run_test(size=(80, 30)) as pilot:
        await app.push_screen(
            BusConfirmModal("Allow tool: bash?", detail, OPTIONS), results.append
        )
        await pilot.pause()
        screen = app.screen
        scroll = screen.query_one("#bus-confirm-scroll")
        button = screen.query_one("#act-allow_once")
        assert screen.region.contains_region(button.region)
        assert app.focused is button
        box = screen.query_one("#bus-confirm-container")
        await wait_until(lambda: box.border_subtitle, what="the scroll hint")
        assert "PgDn" in str(box.border_subtitle)
        while scroll.scroll_y < scroll.max_scroll_y:
            before = scroll.scroll_y
            await pilot.press("pagedown")
            await pilot.pause()
            assert scroll.scroll_y > before
        assert scroll.max_scroll_y >= 200 - scroll.size.height
        await pilot.click("#act-allow_once")
        await pilot.pause()
    assert results == [{"action_id": "allow_once"}]


async def test_a_short_detail_has_no_scroll_hint_and_keeps_its_brackets():
    app = App()
    async with app.run_test(size=(80, 30)) as pilot:
        await app.push_screen(BusConfirmModal("Allow?", "items[0] = [red]", OPTIONS))
        await pilot.pause()
        detail = app.screen.query_one("#bus-confirm-detail")
        assert str(detail.render()) == "items[0] = [red]"
        assert not app.screen.query_one("#bus-confirm-container").border_subtitle


async def test_every_answer_can_be_read_when_they_do_not_fit_beside_each_other():
    words = ["Allow once", "Always allow bash in this session", "Deny"]
    words.append("Allow everything, never ask again")
    options = [{"id": f"o{n}", "label": word} for n, word in enumerate(words)]
    app = App()
    async with app.run_test(size=(80, 30)) as pilot:
        await app.push_screen(BusConfirmModal("Allow?", "ls", options))
        await pilot.pause()
        for n, word in enumerate(words):
            button = app.screen.query_one(f"#act-o{n}")
            assert app.screen.region.contains_region(button.region)
            assert button.content_size.width >= len(word)
