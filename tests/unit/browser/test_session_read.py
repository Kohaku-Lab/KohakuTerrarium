"""``BrowserSession.read_page`` and the one-shot ``read_page``, over the scripted driver.

A read returns plain data, goes through the same URL check, proxy and policy
as ``navigate``, raises typed errors, and leaves no trace an agent could see.
What of a bad URL or argument never starts a browser is in ``test_session.py``.
"""

import asyncio

import pytest

from kohakuterrarium.browser.driver.protocol import NavResponse, PageContent
from kohakuterrarium.browser.errors import (
    BrowserClosedError,
    BrowserStateLostError,
    BrowserTimeoutError,
    ContextDestroyedError,
    DriverError,
    NavigationBlockedError,
    NavigationError,
    PageClosedError,
)
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.read import read_page
from kohakuterrarium.browser.session.reading import PageRead
from tests.helpers.browser_driver import (
    ScriptedDialog,
    ScriptedDownload,
    ScriptedDriver,
)
from tests.helpers.browser_session import proxied_get, shop, show, slices
from tests.helpers.waiting import wait_until

NEWS = "http://news.test/a"
NEWS_HTML = (
    "<!DOCTYPE html><html><head><title>News</title></head>"
    "<body><h1>Headline</h1><p>Body text</p></body></html>"
)
NEWS_PAGE = {
    "title_text": "News",
    "html_text": NEWS_HTML,
    "body_text": "Headline\nBody text",
    "snapshot_text": '- heading "Headline" [level=1] [ref=e1]',
}
SECRET = "Sx9f2kq-hunter-77"


def site(browser) -> None:
    shop(browser)
    browser.site[NEWS] = dict(NEWS_PAGE)


@pytest.fixture
async def reader(new):
    """Starts a session on the shop: ``await reader(goto, **options)`` gives session and browser.

    ``goto(page, url)`` runs when the page of a read is loaded; what it returns
    answers the load.
    """

    async def start(goto=None, **options):
        session, page = await show(new, site, **options)

        def setup(read):
            async def load(url, timeout):
                answer = await goto(read, url)
                return answer or NavResponse(url, 200)

            if goto is not None:
                read.handlers["goto"] = load

        page.browser.page_setup = setup
        return session, page.browser

    return start


def assert_no_read_left(session, browser) -> None:
    """Only the agent's tab is open, and no page of a read is still known."""
    assert [page.closed for page in browser.page_list[1:]].count(False) == 0
    assert [tab.page for tab in session._tabs] == browser.page_list[:1]
    assert session._windows_due == 0 and session._windows_early == 0
    assert session._expect_page == 0 and session._arrived == []
    assert session._read_undecided == {} and not session._read_owned


class TestRead:
    async def test_it_returns_what_the_final_page_says(self, reader):
        async def redirected(page, url):
            page.load(NEWS)
            return NavResponse(NEWS, 203)

        session, _ = await reader(redirected)
        assert await session.read_page("http://short.test/x") == PageRead(
            url=NEWS,
            status=203,
            title="News",
            html=NEWS_HTML,
            text="Headline\nBody text",
            html_truncated=False,
            text_truncated=False,
        )

    async def test_the_agent_sees_nothing_of_a_read(self, reader):
        session, browser = await reader()
        before = await session.snapshot()
        refs, last = repr(vars(session._refs)), session._last["t1"]
        assert (await session.read_page(NEWS)).title == "News"
        assert_no_read_left(session, browser)
        assert repr(vars(session._refs)) == refs and session._last == {"t1": last}
        listing = await session.tabs_list()
        assert listing.meta["tabs"] == [{"tab": "t1", "url": "http://shop.test/"}]
        assert (await session.snapshot()).text == before.text
        assert (await session.tab_new()).meta["active"] == "t2"

    async def test_the_bounds_hold_for_every_field(self, reader):
        session, browser = await reader()
        browser.site[NEWS] = {
            "html_text": "<p>" + "x" * 500,
            "body_text": "y" * 500,
            "title_text": "t" * 500,
        }
        got = await session.read_page(NEWS, max_chars=100)
        assert len(got.html) == 100 and got.html_truncated
        assert len(got.text) == 100 and got.text_truncated
        assert got.title == "t" * 100

    @pytest.mark.parametrize("by", ["redirect", "script"])
    async def test_a_blocked_hop_raises_and_stays_out_of_the_agents_view(
        self, reader, by
    ):
        async def leave(page):
            page.browser.sink.navigation_started(page, "http://b.test/landing")
            await proxied_get(session, "b.test")
            page._url = "http://b.test/landing"

        async def goto(page, url):
            if by == "redirect":
                await leave(page)
                return NavResponse(page.url, 403, "block_hosts")

            async def content(max_chars, timeout):
                await leave(page)
                return PageContent("", "", 0, 0)

            page.load(url)
            page.handlers["content"] = content

        session, browser = await reader(goto, block_hosts=["b.test"])
        with pytest.raises(NavigationBlockedError, match=r"\(it led to b.test\)"):
            await session.read_page("http://a.test/")
        assert_no_read_left(session, browser)
        assert "b.test" not in (await session.snapshot()).text

    async def test_an_unreachable_host_is_a_navigation_error(self, reader):
        async def goto(page, url):
            await proxied_get(session, "nowhere.invalid")
            return NavResponse(url, 502, "resolve_failed")

        session, browser = await reader(goto)
        with pytest.raises(NavigationError, match="could not resolve nowhere.invalid"):
            await session.read_page("http://nowhere.invalid/")
        assert_no_read_left(session, browser)

    @pytest.mark.parametrize(
        "step,error,says",
        [
            ("goto", DriverError("net::ERR_RESET", detail="by the page"), "ERR_RESET"),
            ("settle", PageClosedError("closed"), "closed during the read"),
            ("content", PageClosedError("closed"), "closed during the read"),
        ],
        ids=["load", "settle", "content"],
    )
    async def test_a_step_that_fails_is_a_navigation_error(
        self, reader, step, error, says
    ):
        session, browser = await reader()
        browser.page_setup = lambda page: page.raises.update({step: error})
        with pytest.raises(NavigationError, match=says) as info:
            await session.read_page(NEWS)
        assert info.value.detail == error.detail
        assert_no_read_left(session, browser)

    @pytest.mark.parametrize(
        "end,error",
        [
            ("timeout", BrowserTimeoutError),
            ("cancel", asyncio.CancelledError),
            ("close", BrowserClosedError),
        ],
    )
    async def test_a_load_that_hangs_can_end_in_three_ways(self, reader, end, error):
        session, browser = await reader()
        browser.page_setup = lambda page: page.hang.add("goto")
        task = asyncio.create_task(session.read_page(NEWS))
        await wait_until(
            lambda: any("goto" in p.names() for p in browser.page_list), timeout=5
        )
        if end == "cancel":
            task.cancel()
        elif end == "close":
            await session.close()
        with pytest.raises(error):
            await task
        if end == "close":
            assert not browser.alive
            return
        await wait_until(lambda: browser.page_list[1].closed, timeout=5)
        assert_no_read_left(session, browser)
        assert (await session.snapshot()).meta["tab"] == "t1"

    async def test_a_page_that_navigates_while_read_is_read_again(self, reader):
        async def goto(page, url):
            page.load(url)
            page.raises["content"] = ContextDestroyedError("navigated")

            async def loaded(timeout):
                page.raises.pop("content")

            page.handlers["wait_for_load"] = loaded

        session, _ = await reader(goto)
        assert (await session.read_page(NEWS)).text == "Headline\nBody text"

    async def test_a_lost_browser_is_still_reported_to_the_agent_after_a_read(
        self, reader
    ):
        session, browser = await reader()
        browser.crash()
        await session.read_page(NEWS)
        assert "Browser state was lost" in (await session.snapshot()).text
        assert "Browser state was lost" not in (await session.snapshot()).text


class TestSecrets:
    @pytest.fixture
    def secret_env(self, monkeypatch):
        monkeypatch.setenv("KT_T_READ_PW", SECRET)
        return {
            "secrets": {"pw": {"env": "KT_T_READ_PW", "origins": ["http://news.test"]}}
        }

    async def test_a_secret_is_redacted_from_every_field_and_error(
        self, reader, secret_env
    ):
        session, browser = await reader(block_hosts=["evil.test"], **secret_env)
        url = f"http://news.test/?token={SECRET}"
        browser.site[url] = {
            "title_text": f"Hi {SECRET}",
            "html_text": f"<p data-k='{SECRET}'>{SECRET}</p>",
            "body_text": f"your key {SECRET}",
        }
        got = await session.read_page(url)
        assert not [s for s in slices(SECRET, 6) if s in repr(got)], got
        for field in (got.url, got.title, got.html, got.text):
            assert "[secret:pw]" in field
        with pytest.raises(NavigationBlockedError) as info:
            await session.read_page(f"http://evil.test/?k={SECRET}")
        assert SECRET not in str(info.value) and "[secret:pw]" in str(info.value)

    @pytest.mark.parametrize("cut", range(1, len(SECRET)))
    async def test_a_cut_never_leaves_part_of_a_secret(self, reader, secret_env, cut):
        session, browser = await reader(**secret_env)
        before = "a" * (40 - cut)
        text = before + SECRET + "tail"
        browser.site[NEWS] = {"html_text": text, "body_text": text}
        got = await session.read_page(NEWS, max_chars=40)
        assert got.html_truncated and got.text_truncated
        for field in (got.html, got.text):
            assert field.startswith(before) and len(field) <= 40
            assert not any(field.endswith(SECRET[:k]) for k in range(1, cut + 1))

    @pytest.mark.parametrize("limit", [200, 33])
    async def test_the_values_of_password_fields_are_redacted(self, reader, limit):
        password = "pw-from-a-field-42"
        session, browser = await reader()
        browser.page_setup = lambda page: page.password_values.extend([password, "abc"])
        browser.site[NEWS] = {
            "html_text": "a" * 25 + f'<input type=password value="{password}">',
            "body_text": f"echo {password}",
            "title_text": password,
        }
        got = await session.read_page(NEWS, max_chars=limit)
        assert not [s for s in slices(password, 6) if s in repr(got)], got
        if limit == 200:
            assert '<input type=password value="[redacted]">' in got.html
            assert got.title == "[redacted]" and got.text == "echo [redacted]"


class TestNoTrace:
    async def test_dialogs_of_a_read_are_dismissed_and_never_pending(self, reader):
        dialogs = []

        async def goto(page, url):
            page.load(url)
            for kind in ("confirm", "alert", "prompt", "beforeunload"):
                dialogs.append(page.open_dialog(ScriptedDialog(kind, "Sure?")))

        session, _ = await reader(goto)
        assert (await session.read_page(NEWS)).title == "News"
        await wait_until(lambda: all(d.answer for d in dialogs), timeout=5)
        assert [d.answer for d in dialogs] == [("dismiss", None)] * 4
        after = await session.snapshot()
        assert after.meta["dialog"] is None and "Sure?" not in after.text

    async def test_downloads_of_a_read_are_cancelled_never_saved(
        self, reader, tmp_path
    ):
        download = ScriptedDownload("report.csv")

        async def goto(page, url):
            page.load(url)
            page.browser.sink.download_started(page, download)

        session, _ = await reader(goto)
        assert (await session.read_page(NEWS)).title == "News"
        await wait_until(lambda: download.cancelled, timeout=5)
        assert download.saved_to is None and not (tmp_path / "downloads").exists()
        assert "report.csv" not in (await session.snapshot()).text

    @pytest.mark.parametrize("announced", ["by_the_driver", "by_the_event"])
    async def test_a_url_that_only_downloads_is_a_navigation_error(
        self, reader, announced
    ):
        async def goto(page, url):
            if announced == "by_the_driver":
                return NavResponse("about:blank", download=True)
            page.browser.sink.download_started(page, ScriptedDownload("a.zip"))
            return NavResponse("about:blank")

        session, browser = await reader(goto)
        with pytest.raises(NavigationError, match="started a download"):
            await session.read_page("http://news.test/a.zip")
        assert_no_read_left(session, browser)

    async def test_only_the_reads_own_blocked_hops_are_dropped(self, reader):
        async def goto(page, url):
            for host in ("ads.test", "tick.test"):
                await proxied_get(session, host)
            page.browser.sink.navigation_started(page, "http://ads.test/landing")
            await proxied_get(session, "ads.test")
            return NavResponse("http://ads.test/landing", 403, "block_hosts")

        session, _ = await reader(goto, block_hosts=["ads.test", "tick.test"])
        await proxied_get(session, "ads.test")
        with pytest.raises(NavigationBlockedError, match="it led to ads.test"):
            await session.read_page("http://a.test/")
        text = (await session.snapshot()).text
        assert "Blocked 2 requests:" in text
        assert "tick.test:80 (" in text, "a blocked request of an agent tab was lost"
        assert text.count("ads.test:80 (") == 1, "that from before the read is kept"

    async def test_reads_and_agent_calls_never_interleave(self, reader):
        log, release = [], asyncio.Event()

        async def goto(page, url):
            log.append("read starts")
            await release.wait()
            page.load(url)
            log.append("read ends")

        session, browser = await reader(goto)
        browser.page.handlers["snapshot"] = lambda **_: log.append("agent") or ""
        calls = [asyncio.create_task(session.read_page(NEWS))]
        await wait_until(lambda: log, timeout=5)
        calls.append(asyncio.create_task(session.snapshot()))
        calls.append(asyncio.create_task(session.read_page(NEWS)))
        await asyncio.sleep(0.02)
        assert log == ["read starts"]
        release.set()
        await asyncio.gather(*calls)
        read = ["read starts", "read ends"]
        assert log == [*read, "agent", *read]


class TestWindows:
    """Windows that open during a read: the read's are closed, the agent's become tabs."""

    async def test_windows_of_the_read_page_are_closed_with_their_dialogs(self, reader):
        popups, dialogs = [], []

        def open_window(browser, **more):
            popups.append(browser.open_popup("http://pop.test/", **more))
            dialog = ScriptedDialog("confirm", "Stay?")
            dialogs.append(popups[-1].open_dialog(dialog))

        async def goto(page, url):
            page.load(url)
            open_window(page.browser, opener=page)
            open_window(page.browser)
            for _ in range(3):
                page.browser.sink.window_opening(page)
            asyncio.get_running_loop().call_later(0.05, open_window, page.browser)

        session, browser = await reader(goto)
        await session.read_page(NEWS)
        await wait_until(lambda: all(p.closed for p in popups), timeout=5)
        assert len(popups) == 3, "the read did not wait for its announced window"
        assert [d.answer for d in dialogs] == [("dismiss", None)] * 3
        assert_no_read_left(session, browser)
        after = await session.snapshot()
        assert "pop.test" not in after.text and after.meta["dialog"] is None

    async def test_a_window_of_an_agent_tab_becomes_its_tab(self, reader):
        async def goto(page, url):
            page.load(url)
            browser, agent = page.browser, page.browser.page
            browser.sink.window_opening(agent)
            browser.open_popup("http://agent-pop.test/", opener=agent)
            browser.open_popup("http://read-pop.test/", opener=page)

        session, browser = await reader(goto)
        await session.read_page(NEWS)
        result = await session.snapshot()
        assert "Tab opened: t2 http://agent-pop.test/" in result.text
        assert "read-pop.test" not in result.text
        urls = [page.url for page in browser.pages()]
        assert urls == ["http://shop.test/", "http://agent-pop.test/"]
        assert session._windows_due == 0 and session._windows_early == 0

    async def test_a_window_still_undecided_when_the_browser_is_lost_is_no_tab(
        self, reader
    ):
        async def goto(page, url):
            page.load(url)
            page.browser.open_popup("http://pop.test/", opener=page.browser.page)
            page.browser.crash()

        session, _ = await reader(goto)
        with pytest.raises(BrowserStateLostError):
            await session.read_page(NEWS)
        await asyncio.sleep(0.01)
        assert len(session._tabs) == 0 and session._read_undecided == {}

    @pytest.mark.parametrize("end", ["cancel", "timeout"])
    async def test_a_page_that_opens_after_the_read_gave_up_is_closed(
        self, reader, end
    ):
        session, browser = await reader()
        real, release = browser.new_page, asyncio.Event()
        asked, made = asyncio.Event(), []

        async def create(timeout):
            await release.wait()
            made.append(await real(timeout))
            return made[-1]

        async def slow(timeout):
            asked.set()
            return await asyncio.shield(asyncio.ensure_future(create(timeout)))

        browser.new_page = slow
        task = asyncio.create_task(session.read_page(NEWS))
        await asked.wait()
        if end == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(BrowserTimeoutError, match="opening a tab to read in"):
                await task
        release.set()
        await wait_until(lambda: made and made[0].closed, timeout=5)
        assert_no_read_left(session, browser)
        assert (await session.read_page(NEWS)).title == "News"

    async def test_a_late_tab_of_a_tool_never_takes_a_window_of_the_read(self, reader):
        async def goto(page, url):
            page.load(url)
            page.browser.open_popup("http://pop.test/", opener=page)
            page.browser.open_popup("http://pop.test/noopener")

        session, browser = await reader(goto)
        real, release, late = browser.new_page, asyncio.Event(), []

        async def slow_once(timeout):
            page = await real(timeout)
            if not late:
                late.append(page)
                await release.wait()
            return page

        browser.new_page = slow_once
        with pytest.raises(BrowserTimeoutError):
            await session.tab_new()
        await session.read_page(NEWS)
        release.set()
        await wait_until(lambda: len(browser.pages()) == 1, timeout=5)
        await wait_until(lambda: session._expect_page == 0, timeout=5)
        assert_no_read_left(session, browser)


class TestOneShot:
    async def test_it_launches_once_reads_and_leaves_nothing_running(self):
        driver = ScriptedDriver(site)
        got = await read_page(
            NEWS, BrowserOptions(allow_hosts=("news.test",)), driver=driver, max_chars=5
        )
        assert got.html == NEWS_HTML[:5] and got.status == 200
        assert len(driver.plans) == 1 and driver.alive() == []

    @pytest.mark.parametrize(
        "url,options,check,says",
        [
            (NEWS, {}, lambda host, port: "not today", "not today"),
            ("http://127.0.0.1:9/", {"allow_loopback": False}, None, "loopback"),
        ],
        ids=["external_check", "options"],
    )
    async def test_a_refusal_launches_nothing(self, url, options, check, says):
        driver = ScriptedDriver(site)
        with pytest.raises(NavigationBlockedError, match=says):
            await read_page(
                url, BrowserOptions(**options), driver=driver, external_check=check
            )
        assert driver.plans == []

    async def test_a_failed_load_leaves_nothing_running(self):
        def setup(browser):
            browser.page_setup = lambda page: page.raises.update(
                goto=DriverError("net::ERR_FAILED")
            )

        driver = ScriptedDriver(setup)
        with pytest.raises(NavigationError):
            await read_page(NEWS, driver=driver)
        assert len(driver.plans) == 1 and driver.alive() == []


async def test_a_session_is_closed_when_its_block_fails(new):
    session, driver = new(site)
    with pytest.raises(RuntimeError, match="boom"):
        async with session as entered:
            await entered.read_page(NEWS)
            raise RuntimeError("boom")
    assert session.state == "closed" and driver.alive() == []


async def test_a_session_without_a_downloads_directory_keeps_none(
    new, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    session, page = await show(new, given={"downloads_dir": None})
    download = ScriptedDownload("report.csv")
    page.handlers["click"] = lambda **_: page.browser.sink.download_started(
        page, download
    )
    result = await session.act([{"kind": "click", "ref": "e2"}])
    assert "Download failed" in result.text and "keeps no downloads" in result.text
    await wait_until(lambda: download.cancelled, timeout=5)
    assert download.saved_to is None and list(tmp_path.iterdir()) == []
