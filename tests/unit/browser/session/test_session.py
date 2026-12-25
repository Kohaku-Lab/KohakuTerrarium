"""``BrowserSession`` over the scripted driver: its life, its calls and what they return.

What a hostile page can reach is in ``test_session_safety.py``, reads without
an agent tab in ``test_session_read.py``.
"""

import asyncio
import base64
import dataclasses
import json

import pymupdf
import pytest

from kohakuterrarium.browser.actions import run as run_module
from kohakuterrarium.browser.driver import profiles as profiles_module
from kohakuterrarium.browser.driver.protocol import NavResponse, ProbeFrames
from kohakuterrarium.browser.errors import (
    ActionFailedError,
    ActionSpecError,
    BrowserClosedError,
    BrowserLaunchError,
    BrowserStateLostError,
    BrowserTimeoutError,
    BrowserUnavailableError,
    DriverDisconnectedError,
    DriverError,
    DriverTimeoutError,
    NavigationBlockedError,
    NavigationError,
    NoTabError,
    NotFileInputError,
    PageClosedError,
)
from kohakuterrarium.browser.network.proxy import FilteringProxy
from kohakuterrarium.browser.page.images import image_size
from kohakuterrarium.browser.session import lifecycle as lifecycle_module
from kohakuterrarium.browser.session.types import PAGE_TEXT_MAX_CHARS
from kohakuterrarium.browser.shown.pdf import FETCH_JS, PDF_TYPE, TYPE_JS
from tests.helpers.browser.driver import (
    ScriptedBrowser,
    ScriptedDialog,
    ScriptedDownload,
    jpeg_bytes,
    noise_image,
    png_bytes,
)
from tests.helpers.browser.session import (
    CLICK,
    PAGE,
    inside,
    outside,
    proxied_get,
    shop,
    show,
)
from tests.helpers.waiting import finish_within, wait_until

STAGES = ["context", "browser", "playwright"]
LOST = "Browser state was lost"


@pytest.fixture
def launch_limit(monkeypatch):
    """Sets how many seconds a launch may take."""
    real = lifecycle_module.plan_launch

    def limit(seconds: float) -> None:
        monkeypatch.setattr(
            lifecycle_module,
            "plan_launch",
            lambda *args, **kwargs: dataclasses.replace(
                real(*args, **kwargs), timeout_s=seconds
            ),
        )

    return limit


class TestLifecycle:
    async def test_the_first_calls_share_one_launch_behind_the_proxy(self, new):
        session, driver = new()
        assert "No browser is running" in (await session.tabs_list()).text
        for refused in (session.tab_select("t1"), session.tab_close()):
            with pytest.raises(NoTabError):
                await refused
        assert session.state == "new" and driver.plans == []
        driver.block = asyncio.Event()
        calls = [session.snapshot(), session.snapshot(), session.tabs_list()]
        calls = [asyncio.create_task(call) for call in calls]
        await driver.started.wait()
        assert session.state == "launching"
        driver.block.set()
        first, _, listing = await asyncio.gather(*calls)
        assert first.text.startswith("[t1] http://shop.test/\n<page_content")
        assert listing.meta["tabs"][0]["tab"] == "t1" and session.state == "ready"
        [plan] = driver.plans
        assert plan.proxy_server == session._stack.proxy.url

    async def test_a_close_is_final_and_may_be_repeated(self, shown):
        session, page = shown
        await asyncio.gather(session.close(), session.close())
        await session.close()
        assert session.state == "closed"
        for call in (
            session.snapshot(),
            session.navigate("http://shop.test/"),
            session.act([CLICK]),
            session.tabs_list(),
            session.close_browser(),
            session.read_page("http://shop.test/"),
        ):
            with pytest.raises(BrowserClosedError):
                await call
        assert len(page.browser.driver.plans) == 1

    @pytest.mark.parametrize("stuck", [False, True])
    async def test_a_close_goes_through_every_stage_and_kills_after_a_failed_one(
        self, shown, stuck
    ):
        session, page = shown
        browser, proxy = page.browser, session._stack.proxy
        if stuck:
            browser.hang_stages.add("context")
            browser.fail_stages.add("browser")
        await session.close()
        assert browser.stages == STAGES and not browser.alive
        assert browser.killed is stuck and proxy._closed

    async def test_a_kill_that_fails_does_not_fail_the_close(self, shown):
        session, page = shown
        page.browser.fail_stages.add("context")

        def broken_kill():
            raise RuntimeError("no such process")

        page.browser.kill = broken_kill
        await session.close()
        assert session.state == "closed" and page.browser.stages == STAGES

    async def test_a_close_keeps_its_bound_while_stages_and_the_kill_hang(self, new):
        session, page = await show(new, given={"close_timeout": 0.3})
        browser, release, ended = page.browser, asyncio.Event(), asyncio.Event()

        async def stubborn():
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    continue

        async def slow_kill():
            browser.killed = True
            await ended.wait()
            browser.alive = False

        browser.close_context = browser.close_browser = browser.stop = stubborn
        browser.kill = slow_kill
        try:
            await finish_within(session.close(), "close", 5)
            assert session.state == "closed"
            await wait_until(lambda: browser.killed, timeout=5)
            await finish_within(session.close(), "a second close", 5)
            assert browser.alive, "close waited for the kill"
        finally:
            release.set()
            ended.set()
        await wait_until(lambda: not browser.alive, timeout=5)

    async def test_calls_queued_behind_a_close_never_launch(self, shown):
        session, page = shown
        page.hang.add("click")
        first = asyncio.create_task(session.act([CLICK]))
        await wait_until(lambda: "click" in page.names(), timeout=5)
        queued = [session.snapshot(), session.tabs_list(), session.close_browser()]
        queued = [asyncio.create_task(call) for call in queued]
        await asyncio.sleep(0)
        await session.close()
        for call in queued:
            with pytest.raises(BrowserClosedError):
                await call
        result = await first
        assert result.is_error and "failed" in result.text
        assert len(page.browser.driver.plans) == 1

    @pytest.mark.parametrize("launch", ["half_way", "just_done"])
    async def test_a_close_during_a_launch_leaves_no_browser(self, new, launch):
        session, driver = new()
        driver.block = asyncio.Event()
        call = asyncio.create_task(session.snapshot())
        await driver.started.wait()
        if launch == "just_done":
            driver.block.set()
            while session._launch_task is None or not session._launch_task.done():
                await asyncio.sleep(0)
        await session.close()
        with pytest.raises(BrowserClosedError):
            await call
        assert driver.alive() == [] and session.state == "closed"

    @pytest.mark.parametrize("ending", ["crashed", "close_browser", "idle"])
    async def test_a_close_while_a_browser_is_torn_down_stays_closed(self, new, ending):
        idle = 0.05 if ending == "idle" else 60
        session, page = await show(new, idle_close_s=idle)
        browser, call = page.browser, None
        browser.hang_stages.update(STAGES)
        if ending == "crashed":
            browser.connected = False
            call = asyncio.create_task(session.snapshot())
        elif ending == "close_browser":
            call = asyncio.create_task(session.close_browser())
        await wait_until(lambda: browser.stages, timeout=5)
        await session.close()
        assert browser.killed and not browser.alive
        if ending == "crashed":
            with pytest.raises(BrowserClosedError):
                await call
        elif call is not None:
            await call
        with pytest.raises(BrowserClosedError):
            await session.snapshot()
        assert session.state == "closed" and len(browser.driver.plans) == 1

    async def test_a_failed_launch_closes_its_proxy_and_leaves_no_page(
        self, new, monkeypatch
    ):
        proxies = []

        def recording(policy):
            proxies.append(FilteringProxy(policy))
            return proxies[-1]

        real = ScriptedBrowser.new_page

        async def new_page(self, timeout):
            if len(self.driver.browsers) == 1:
                self.open_popup("http://first.test/")
                raise DriverError("the call failed")
            return await real(self, timeout)

        monkeypatch.setattr(ScriptedBrowser, "start", lambda self: None)
        monkeypatch.setattr(ScriptedBrowser, "new_page", new_page)
        session, driver = new(None, given={"proxy_factory": recording})
        with pytest.raises(DriverError):
            await session.snapshot()
        assert session.state == "new" and driver.alive() == []
        assert proxies[0]._closed
        assert (await session.snapshot()).text.startswith("[t1] about:blank")
        assert [tab.page for tab in session._tabs] == driver.browser.page_list
        assert proxies[1] is session._stack.proxy

    async def test_an_unused_browser_is_closed_and_the_next_result_says_so(self, new):
        session, page = await show(new, idle_close_s=0.05)
        page.handlers["evaluate"] = lambda **_: asyncio.sleep(0.15)
        await session.evaluate("1")
        assert session.state == "ready", "a browser in use was closed"
        await wait_until(lambda: not page.browser.alive, timeout=5)
        assert session.state == "new" and page.browser.stages == STAGES
        result = await session.snapshot()
        assert f"{LOST} (it was closed after 0.05 s without use)" in result.text
        assert result.text.startswith("[t2]")
        assert LOST not in (await session.snapshot()).text

    async def test_close_browser_keeps_the_session_open(self, new):
        session, driver = new()
        assert (await session.close_browser()).meta == {"closed": False}
        await session.snapshot()
        browser = driver.browser
        browser.fail_stages.update(STAGES)
        browser.kill_delay = 0.1
        assert (await session.close_browser()).meta == {"closed": True}
        assert not browser.alive, "the forced kill was not waited for"
        assert session.state == "new"
        again = await session.snapshot()
        assert LOST not in again.text and again.text.startswith("[t2]")


class TestCrash:
    async def test_the_next_call_after_a_crash_starts_a_fresh_browser(self, shown):
        session, page = shown
        page.browser.crash()
        assert session.state == "new"
        await wait_until(lambda: page.browser.stages == STAGES, timeout=5)
        result = await session.snapshot()
        assert result.text.startswith("[t2]")
        assert f"{LOST} (the browser crashed" in result.text

    @pytest.mark.parametrize(
        "ends",
        [DriverDisconnectedError("gone"), PageClosedError("the tab was closed"), None],
        ids=["disconnected", "page_closed", "answers"],
    )
    async def test_a_crash_during_a_call_is_a_lost_state(self, shown, ends):
        session, page = shown

        def crash(**_):
            page.browser.crash()
            if ends is not None:
                raise ends
            return PAGE

        page.handlers["snapshot"] = crash
        with pytest.raises(BrowserStateLostError, match="next call starts a fresh"):
            await session.snapshot()
        assert session.state == "new"
        await session.snapshot()
        assert len(page.browser.driver.plans) == 2

    async def test_a_crash_in_a_batch_is_reported_with_its_actions(self, shown):
        session, page = shown

        def crash(**_):
            page.browser.crash()
            raise DriverDisconnectedError("the browser closed unexpectedly")

        page.handlers["click"] = crash
        result = await session.act([CLICK, {"kind": "press", "key": "Enter"}])
        assert result.is_error and session.state == "new"
        assert "1. click e2: failed — the browser closed unexpectedly" in result.text
        assert "2. press Enter: not executed" in result.text
        assert LOST in (await session.snapshot()).text


class TestTimeoutsAndCancellation:
    @pytest.mark.parametrize(
        "hangs,call,says",
        [
            ("snapshot", lambda s: s.snapshot(), "taking the page snapshot"),
            ("evaluate", lambda s: s.evaluate("loop()"), "did not finish within 0.5 s"),
            ("goto", lambda s: s.navigate("http://a.test/"), "finish within 0.5 s"),
            ("bring_to_front", lambda s: s.tab_select("t1"), "showing the tab timed"),
        ],
        ids=["snapshot", "evaluate", "navigate", "tab_select"],
    )
    async def test_a_hung_call_times_out_and_the_browser_stays(
        self, shown, hangs, call, says
    ):
        session, page = shown
        page.hang.add(hangs)
        with pytest.raises(BrowserTimeoutError, match=says):
            await finish_within(call(session), "the hung call", 10)
        assert page.browser.probes == 1 and not page.browser.killed
        page.hang.clear()
        after = await finish_within(session.snapshot(), "the next call", 10)
        assert after.text.startswith("[t1]") and LOST not in after.text

    async def test_a_browser_that_no_longer_answers_is_killed_and_replaced(self, shown):
        session, page = shown
        hung = page.browser
        page.hang.add("snapshot")
        hung.unresponsive = True
        hung.kill_delay = 0.1
        with pytest.raises(BrowserStateLostError):
            await session.snapshot()
        assert hung.killed and not hung.alive, "the kill was not waited for"
        assert hung.probes == 1 and session.state == "new"
        again = await session.snapshot()
        assert again.text.startswith("[t2]") and again.text.count(LOST) == 1
        assert f"{LOST} (the browser stopped responding)" in again.text

    async def test_a_hung_action_fails_that_action_only(self, shown):
        session, page = shown
        page.hang.add("click")
        result = await session.act([CLICK, {"kind": "hover", "ref": "e3"}])
        assert "1. click e2: failed — the action timed out after 0.3 s" in result.text
        assert "2. hover e3: not executed" in result.text
        assert "hover" not in page.names()

    async def test_an_action_that_hangs_is_stopped_and_the_rest_left(
        self, new, monkeypatch
    ):
        monkeypatch.setattr(run_module, "hung_after_s", lambda *_: 0.1)
        session, page = await show(new, action_timeout_s=30)
        page.hang.add("click")
        result = await finish_within(
            session.act([CLICK, {"kind": "press", "key": "Enter"}]), "the batch", 10
        )
        assert result.is_error and not result.meta["ok"]
        assert result.text.splitlines()[1:4] == [
            "Actions: 0 of 2 done; stopped at 1 (failed)",
            "1. click e2: failed — it hung: it had not ended after 0.1 s",
            "2. press Enter: not executed",
        ]
        assert "press" not in page.names()

    async def test_a_cancelled_action_frees_the_session_and_forgets_the_refs(
        self, shown
    ):
        session, page = shown
        page.hang.add("click")
        task = asyncio.create_task(session.act([CLICK]))
        await wait_until(lambda: "click" in page.names(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert page.browser.alive and page.browser.stages == []
        page.hang.clear()
        result = await session.act([CLICK])
        assert "was not in any snapshot returned to you" in result.text
        assert (await session.snapshot()).text.startswith("[t1]")

    async def test_calls_run_one_at_a_time_in_arrival_order(self, shown):
        session, page = shown
        log = []

        async def slow(expression, **_):
            log.append(f"{expression} starts")
            await asyncio.sleep(0.01)
            log.append(f"{expression} ends")

        page.handlers["evaluate"] = slow
        await asyncio.gather(*(session.evaluate(n) for n in "abc"))
        assert log == [f"{n} {what}" for n in "abc" for what in ("starts", "ends")]


async def hang(session, driver, launch_limit) -> None:
    """The browser hung and was killed."""
    await session.snapshot()
    driver.browser.page.hang.add("snapshot")
    driver.browser.unresponsive = True
    driver.browser.hang_stages.update(STAGES)
    with pytest.raises(BrowserStateLostError):
        await session.snapshot()


async def fail(session, driver, launch_limit) -> None:
    """The launch failed after the browser had started."""
    driver.fail = BrowserLaunchError("the page could not be opened")
    with pytest.raises(BrowserLaunchError, match="could not be opened"):
        await session.snapshot()


async def overrun(session, driver, launch_limit) -> None:
    """The launch took too long."""
    launch_limit(0.05)
    driver.block = asyncio.Event()
    with pytest.raises(BrowserLaunchError, match="took longer"):
        await session.snapshot()
    launch_limit(60)


async def close_early(session, driver, launch_limit) -> None:
    """The session was closed during the launch."""
    driver.block = asyncio.Event()
    call = asyncio.create_task(session.snapshot())
    await driver.started.wait()
    await session.close()
    with pytest.raises(BrowserClosedError):
        await call


class TestLeftovers:
    """A browser that may still run after its kill, and what a launch cut short leaves."""

    @pytest.mark.parametrize("leave", [hang, fail, overrun, close_early])
    async def test_a_profile_is_not_used_again_while_its_browser_may_run(
        self, new, tmp_path, monkeypatch, launch_limit, leave
    ):
        monkeypatch.setattr(profiles_module, "RELEASE_WAIT_S", 0.05)
        profile = str(tmp_path / "profile")
        session, driver = new(profile_dir=profile)
        other, other_driver = new(profile_dir=profile)
        driver.survives_kill = True
        await leave(session, driver, launch_limit)
        leftover = driver.browser
        assert leftover.killed and leftover.alive
        waiting = [other] if session.state == "closed" else [other, session]
        for each in waiting:
            with pytest.raises(
                BrowserUnavailableError, match="could not be confirmed"
            ) as info:
                await each.snapshot()
            assert profile in str(info.value) and each.state == "new"
        assert len(driver.plans) == 1 and other_driver.plans == []
        leftover.alive = False
        driver.fail, driver.block, driver.survives_kill = None, None, False
        for each in reversed(waiting):
            assert "[t" in (await each.snapshot()).text
            await each.close()

    async def test_a_launch_that_started_nothing_frees_the_profile_at_once(
        self, new, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(profiles_module, "RELEASE_WAIT_S", 0.0)
        session, driver = new(profile_dir=str(tmp_path / "profile"))
        driver.fail_before_start = BrowserUnavailableError("no usable Chromium")
        with pytest.raises(BrowserUnavailableError, match="no usable Chromium"):
            await session.snapshot()
        driver.fail_before_start = None
        assert (await session.snapshot()).text.startswith("[t1]")

    async def test_a_throwaway_profile_starts_beside_a_surviving_browser(
        self, new, launch_limit
    ):
        session, driver = new()
        driver.survives_kill = True
        await hang(session, driver, launch_limit)
        dead = driver.browser
        assert LOST in (await session.snapshot()).text
        assert len(driver.plans) == 2 and dead.alive
        for browser in driver.browsers:
            browser.alive = False

    @pytest.mark.parametrize("profile", [True, False])
    @pytest.mark.parametrize("second", ["cancel", "close"])
    async def test_a_launch_whose_cleanup_is_cut_short_too_leaves_nothing(
        self, new, tmp_path, monkeypatch, launch_limit, second, profile
    ):
        monkeypatch.setattr(profiles_module, "RELEASE_WAIT_S", 0.2)
        launch_limit(0.05)
        path = str(tmp_path / "profile")
        session, driver = new(**({"profile_dir": path} if profile else {}))
        driver.block = asyncio.Event()
        driver.cleanup_hang = asyncio.Event()
        call = asyncio.create_task(session.snapshot())
        await wait_until(lambda: driver.cleaning, timeout=5, what="the cleanup")
        if second == "cancel":
            call.cancel()
            await asyncio.wait({call})
            assert call.cancelled()
        else:
            await session.close()
            await asyncio.wait({call})
            assert isinstance(call.exception(), BrowserClosedError)
        await wait_until(lambda: not driver.browser.alive, timeout=5, what="the kill")
        assert driver.browser.killed
        if profile:
            (await profiles_module.claim_profile(path)).drop()


class TestRefs:
    @staticmethod
    async def gone(session, page):
        page.snapshot_text = PAGE.replace('- button "Buy" [ref=e2]\n', "")

    @staticmethod
    async def changed(session, page):
        page.snapshot_text = PAGE.replace('"Buy"', '"Delete account"')

    @staticmethod
    async def not_in_the_dom(session, page):
        page.handlers["ref_count"] = lambda **_: 0

    @staticmethod
    async def new_document(session, page):
        page.load("http://shop.test/again", PAGE)

    @staticmethod
    async def without_a_handle(session, page):
        page.load("http://shop.test/list", '- list [ref=e2]:\n  - listitem: "one"')
        assert "[ref=e2]" not in (await session.snapshot()).text

    @pytest.mark.parametrize(
        "change,says,detail",
        [
            (gone, "is no longer on the page", 'ref e2 was button "Buy"'),
            (
                changed,
                "now points at a different element",
                'was button "Buy" but now points at button "Delete account"',
            ),
            (not_in_the_dom, "is no longer on the page", ""),
            (new_document, "is from a page the tab has since left", ""),
            (without_a_handle, "is from a page the tab has since left", ""),
        ],
        ids=lambda value: getattr(value, "__name__", ""),
    )
    async def test_a_ref_that_no_longer_means_the_same_is_refused_everywhere(
        self, shown, change, says, detail
    ):
        session, page = shown
        await change(session, page)
        page.calls.clear()
        for result in (
            await session.screenshot(ref="e2"),
            await session.evaluate("el => el.id", ref="e2"),
            await session.act([CLICK]),
        ):
            assert result.is_error and result.image is None
            assert f"ref e2 {says}" in outside(result.text)
            assert detail in inside(result.text) or not detail
        assert {"click", "screenshot", "evaluate"}.isdisjoint(page.names())

    async def test_only_refs_a_result_showed_are_known(self, new):
        session, driver = new()
        await session.snapshot(query="Buy")
        result = await session.act([{"kind": "hover", "ref": "e3"}])
        assert "ref e3 was not in any snapshot returned to you" in result.text
        with pytest.raises(ActionFailedError, match="ref e99 is not on the page now"):
            await session.snapshot(ref="e99")
        scoped = await session.snapshot(ref="e3")
        assert "[ref=e3]" in scoped.text and "[ref=e2]" not in scoped.text
        assert (await session.act([{"kind": "hover", "ref": "e3"}])).meta["ok"]

    async def test_a_later_ref_is_judged_against_the_page_at_that_point(self, shown):
        session, page = shown

        def remove_name(**_):
            page.snapshot_text = PAGE.replace('- textbox "Name" [ref=e3]\n', "")

        page.handlers["click"] = remove_name
        result = await session.act([CLICK, {"kind": "type", "ref": "e3", "text": "x"}])
        assert "1. click e2: done" in result.text
        assert "2. type e3: failed — ref e3 is no longer on the page" in result.text
        assert 'Action 2: ref e3 was textbox "Name"' in result.text
        assert "fill" not in page.names()

    async def test_a_ref_in_a_frame_is_judged_against_the_document_of_its_frame(
        self, shown
    ):
        session, page = shown
        page.snapshot_text = (
            '- button "Main" [ref=e1]\n- iframe [ref=e7]:\n'
            '  - button "Same" [ref=f1e1]'
        )
        page.frame_doc_map = {"e7": 1.5}
        page.frame_prefixes = {"f1": "e7"}
        framed = [{"kind": "click", "ref": "f1e1"}]
        await session.snapshot()
        assert (await session.act(framed)).meta["ok"]
        assert (await session.act([{"kind": "click", "ref": "e1"}])).meta["ok"]
        assert page.names().count("frame_document") == 1
        page.frame_doc_map["e7"] = 2.5
        for result in (
            await session.screenshot(ref="f1e1"),
            await session.evaluate("el => el.id", ref="f1e1"),
            await session.act(framed),
        ):
            assert result.is_error
            assert "ref f1e1 is from a page its frame has since left" in result.text
        assert page.names().count("click") == 2
        await session.snapshot()
        assert (await session.act(framed)).meta["ok"]
        page.raises["frame_document"] = DriverError("a navigation interrupted the call")
        broken = await session.act(framed)
        assert "failed — a navigation interrupted the call" in broken.text


def long_page(lines: int) -> str:
    """A page whose cleaned text is about ``lines`` * 60 characters."""
    return "\n".join(
        f"- paragraph: Paragraph {i} of a long article about the harbour ferry budget"
        for i in range(lines)
    )


class TestObservation:
    async def test_a_foreign_frame_shows_its_origin_inside_the_wrapper(self, shown):
        session, page = shown
        page.snapshot_text = (
            '- iframe [ref=e7]:\n  - textbox "Card" [ref=f1e1]\n'
            '- iframe [ref=e8]:\n  - button "Help" [ref=f2e1]'
        )
        page.frame_url_map = {
            "e7": "https://pay.test/form?k=1",
            "e8": "http://shop.test/help",
        }
        for result in (
            await session.navigate("http://shop.test/checkout"),
            await session.snapshot(interactive=True),
        ):
            assert "- iframe [ref=e7] [origin=https://pay.test]:" in inside(result.text)
            assert "- iframe [ref=e8]:" in inside(result.text)
            assert "pay.test" not in outside(result.text) and "k=1" not in result.text

    async def test_boxes_are_shown_only_when_asked_for(self, shown):
        session, page = shown
        page.boxes_text = (
            '- button "Buy" [ref=e2] [box=8,60,40,21]\n'
            "- list [ref=e5] [box=8,120,400,42]:\n"
            "  - listitem [ref=e6] [box=48,120,360,21]: Northern Line\n"
            "  - generic [ref=e7] [cursor=pointer] [box=48,141,360,21]: Grab me"
        )
        lines = (await session.snapshot(boxes=True)).text.splitlines()
        assert '- button "Buy" [ref=e2] [box=8,60,40,21]' in lines
        assert "  - listitem [box=48,120,360,21]: Northern Line" in lines
        assert "  - generic [ref=e7] [box=48,141,360,21]: Grab me" in lines
        assert "[box=" not in (await session.snapshot()).text
        assert "[box=" not in (await session.act([CLICK])).text

    async def test_a_snapshot_is_capped_with_a_narrowing_hint(self, new):
        def setup(browser):
            shop(browser)
            browser.page.snapshot_text = "\n".join(
                f'- button "Button number {i:04d}" [ref=e{i + 10}]' for i in range(300)
            )

        session, _ = new(setup, snapshot_max_chars=1000)
        body = inside((await session.snapshot()).text)
        assert "… truncated:" in body and "narrow with ref / depth / query" in body
        assert len(body) < 1300

    @pytest.mark.parametrize("probe", ["works", "raises", "hangs", "misses_frames"])
    async def test_field_values_are_withheld_when_the_probe_did_not_see_every_frame(
        self, shown, probe
    ):
        session, page = shown
        page.snapshot_text = PAGE + '\n- textbox "Password" [ref=e9]: pw-plain-9876'
        if probe == "raises":
            page.raises["probe"] = DriverError("probe exploded")
        elif probe == "hangs":
            page.hang.add("probe")
        elif probe == "misses_frames":
            page.handlers["probe"] = lambda **_: ProbeFrames(
                [{"hidden": [], "visible": [], "passwords": []}], 2
            )
        result = await session.snapshot()
        assert 'button "Buy" [ref=e2]' in result.text
        if probe == "works":
            assert 'textbox "Password" [ref=e9]: pw-plain-9876' in result.text
            assert "withheld" not in result.text
            return
        assert "pw-plain-9876" not in result.text
        assert 'textbox "Password" [ref=e9]: (withheld)' in result.text
        frames = probe == "misses_frames"
        note = "check failed in 2 frames" if frames else "check skipped"
        assert f"Hidden-text {note}" in outside(result.text)
        assert "text-field values are withheld" in outside(result.text)

    async def test_a_page_over_the_cap_shows_its_beginning_and_goes_on(self, shown):
        session, page = shown
        page.snapshot_text = long_page(PAGE_TEXT_MAX_CHARS // 60 + 20)
        result = await session.navigate("http://shop.test/")
        assert "Paragraph 3 of" in result.text
        assert len(result.text) < PAGE_TEXT_MAX_CHARS + 1000
        start = int(result.text.split("start=")[1].split(" ")[0])
        rest = await session.snapshot(start=start)
        first = next(n for n in range(999) if f"Paragraph {n} of" not in result.text)
        assert f"Paragraph {first} of" in rest.text
        assert f"Paragraph {first - 1} of" not in rest.text
        assert "none at 9999" in (await session.snapshot(start=9999)).text
        controls = await session.snapshot(interactive=True)
        assert "(no interactive elements)" in controls.text
        page.snapshot_text = long_page(PAGE_TEXT_MAX_CHARS // 80)
        result = await session.navigate("http://shop.test/")
        assert "Paragraph 3 of" in result.text and "start=" not in result.text

    async def test_a_pdf_is_read_by_its_pages(self, shown):
        session, page = shown
        with pymupdf.open() as document:
            for number in range(1, 13):
                document.new_page().insert_text((50, 50), f"Chapter {number} is here")
            encoded = base64.b64encode(document.tobytes()).decode()
        page.eval_values = {TYPE_JS: PDF_TYPE, FETCH_JS: encoded}
        page.load("http://a.test/x.pdf", "")
        book = await session.navigate("http://a.test/x.pdf")
        assert 'document "PDF, 12 pages"' in book.text
        assert "Chapter 1 is here" in book.text and "Chapter 12 is" in book.text
        assert "still be loading" not in book.text
        page.load("http://a.test/x.pdf#page=7", "")
        seventh = await session.navigate("http://a.test/x.pdf#page=7")
        assert "Chapter 7 is" in seventh.text and "Chapter 1 is" not in seventh.text
        found = await session.snapshot(query="Chapter 11")
        assert "Page 11 of 12" in found.text and "Chapter 10" not in found.text

    @pytest.mark.parametrize("url", ["http://shop.test/", "about:blank"])
    async def test_an_empty_page_may_still_be_loading_but_not_a_blank_tab(
        self, shown, url
    ):
        session, page = shown
        page.snapshot_text = ""
        page.load(url)
        result = await session.snapshot()
        assert "(no accessible content)" in result.text
        loading = "The page shows no content yet and may still be loading; wait with"
        assert (loading in outside(result.text)) is (url != "about:blank")


class TestAct:
    async def test_a_batch_stops_at_its_first_failure(self, shown):
        session, page = shown
        typing = {"kind": "type", "ref": "e3", "text": "Ada"}
        result = await session.act([CLICK, {"kind": "click", "ref": "e9"}, typing])
        lines = result.text.splitlines()
        assert lines[1] == "Actions: 1 of 3 done; stopped at 2 (failed)"
        assert lines[2] == "1. click e2: done"
        assert lines[3].startswith("2. click e9: failed — ref e9 is not on the page")
        assert lines[4] == "3. type e3: not executed"
        statuses = [action["status"] for action in result.meta["actions"]]
        assert result.is_error and statuses == ["done", "failed", "not executed"]
        assert "fill" not in page.names()

    async def test_typed_text_stays_out_of_reasons_and_meta(self, shown):
        session, page = shown
        page.raises["fill"] = DriverError("bad value Ada Lovelace")
        result = await session.act(
            [{"kind": "type", "ref": "e3", "text": "Ada Lovelace"}]
        )
        assert "bad value [typed text]" in result.text
        assert "Ada Lovelace" not in json.dumps(result.meta)

    async def test_the_result_lists_what_changed_and_new_refs_work(self, shown):
        session, page = shown

        def add_toast(**_):
            page.snapshot_text = PAGE + '\n- button "Undo" [ref=e7]'

        page.handlers["click"] = add_toast
        result = await session.act([CLICK])
        assert "Page changes (+ added, ~ changed, @ context): 1 added" in result.text
        assert '+ - button "Undo" [ref=e7]' in result.text
        assert "Page now:" not in result.text
        undone = await session.act([{"kind": "hover", "ref": "e7"}])
        assert undone.meta["ok"] and "No change in the page snapshot." in undone.text

    async def test_a_delta_that_hides_more_than_it_shows_becomes_the_page(self, shown):
        session, page = shown
        page.snapshot_text = '- textbox "Filter" [ref=e1]\n' + "\n".join(
            f'- row "Order {i}" [ref=e{100 + i}]:\n  - cell "Customer {i}"'
            for i in range(30)
        )
        await session.snapshot()

        def type_filter(**_):
            page.snapshot_text = (
                '- textbox "Filter" [ref=e1]: Customer 7\n'
                '- row "Order 7" [ref=e107]:\n  - cell "Customer 7"'
            )

        page.handlers["fill"] = type_filter
        result = await session.act(
            [{"kind": "type", "ref": "e1", "text": "Customer 7"}]
        )
        changes = "Page changes: 0 added, 1 changed, 58 lines removed. Page now:"
        assert changes in result.text and "Order 12" not in result.text
        assert '- row "Order 7" [ref=e107]:' in result.text
        assert (await session.act([{"kind": "click", "ref": "e107"}])).meta["ok"]

    async def test_a_new_document_shows_its_text_and_its_refs_work(self, shown):
        session, page = shown
        page.handlers["click"] = lambda **_: page.load(
            "http://shop.test/cart",
            '- button "Pay" [ref=e2]\n- paragraph: total',
            "Cart",
        )
        result = await session.act([CLICK])
        assert (
            'Navigated: http://shop.test/ → http://shop.test/cart | title "Shop" → "Cart"'
            in result.text
        )
        assert 'Page now:\n- button "Pay" [ref=e2]\n- paragraph: total' in result.text
        assert "Page changes" not in result.text
        page.handlers["click"] = lambda **_: page.load(page.url)
        assert "Reloaded: http://shop.test/cart" in (await session.act([CLICK])).text

    async def test_what_a_script_loaded_is_told_by_the_next_act(self, shown):
        session, page = shown
        await session.evaluate("more()")
        page.snapshot_text = PAGE + "\n- paragraph: Loaded by the script"
        result = await session.act([{"kind": "press", "key": "Tab"}])
        assert "+ - paragraph: Loaded by the script" in result.text

    async def test_upload_drops_where_no_file_dialog_opens(self, shown, tmp_path):
        session, page = shown
        page.raises["set_input_files"] = NotFileInputError("e2 is not a file input")
        page.raises["choose_files"] = DriverTimeoutError("timed out")
        upload = [{"kind": "upload", "ref": "e2", "files": [0]}]
        files = [str(tmp_path / "cv.pdf")]
        assert "1 file dropped" in (await session.act(upload, files=files)).text
        page.raises["drop_files"] = NotFileInputError("the page takes no files there")
        refused = await session.act(upload, files=files)
        assert refused.is_error
        assert "opened no file dialog, and it takes no dropped files" in refused.text

    async def test_an_action_that_closes_its_own_tab(self, shown):
        session, page = shown
        await session.tab_new()
        await session.tab_select("t1")
        page.handlers["click"] = lambda **_: page.mark_closed()
        result = await session.act([CLICK])
        assert "Tab t1 was closed by the page." in result.text
        assert (await session.tabs_list()).meta["active"] == "t2"

    async def test_downloads_are_reported_with_where_they_went(self, shown, tmp_path):
        session, page = shown

        def start(**_):
            for item in (
                ScriptedDownload("../../evil.csv", b"1"),
                ScriptedDownload("broken.bin", error="disk full"),
            ):
                page.browser.sink.download_started(page, item)

        page.handlers["click"] = start
        result = await session.act([CLICK])
        [saved] = (tmp_path / "downloads").iterdir()
        assert saved.name == "evil.csv" and saved.read_bytes() == b"1"
        assert f"Downloaded: ../../evil.csv → {saved}" in result.text
        assert "Download failed: broken.bin (disk full)" in result.text


class TestOpenedTabs:
    @pytest.mark.parametrize("origin", ["http://help.test", "http://shop.test"])
    async def test_a_tab_an_action_opened_is_active_and_shown(self, shown, origin):
        session, page = shown
        page.handlers["click"] = lambda **_: page.browser.open_popup(
            f"{origin}/faq",
            '- heading "Help"\n- paragraph: Status: open\n- button "Done" [ref=e1]',
            "Help",
        )
        result = await session.act([CLICK])
        assert f"Tab opened: t2 {origin}/faq" in result.text
        assert "Active tab is now t2." in result.text
        shown_tab = result.text.split("Tab t2 now:")[1]
        assert '- paragraph: "Status: open"' in shown_tab
        foreign = origin != "http://shop.test"
        assert result.text.count(f'origin="{origin}"') == foreign
        assert result.text.count("<page_content ") == 2
        clicked = await session.act([{"kind": "click", "ref": "e1"}])
        assert clicked.meta["ok"] and clicked.meta["tab"] == "t2"

    @pytest.mark.parametrize("arrives", ["later", "before_its_signal", "never"])
    async def test_an_announced_tab_is_waited_for_within_a_bound(
        self, shown, monkeypatch, arrives
    ):
        limit = 0.1 if arrives == "never" else 10
        monkeypatch.setattr(lifecycle_module, "WINDOW_WAIT_S", limit)
        session, page = shown
        browser = page.browser

        def popup():
            browser.open_popup("http://help.test/", '- button "Close" [ref=e1]')

        def click(**_):
            if arrives == "before_its_signal":
                popup()
            browser.sink.window_opening(page)
            if arrives == "later":
                asyncio.get_running_loop().call_later(0.1, popup)

        page.handlers["click"] = click
        result = await finish_within(session.act([CLICK]), "the click", 5)
        missing = "A new tab was requested but did not open within 0.1 s"
        assert (missing in result.text) is (arrives == "never")
        assert ("Tab t2 now:" in result.text) is (arrives != "never")
        await session.tab_select("t1")
        page.handlers.pop("click")
        monkeypatch.setattr(lifecycle_module, "WINDOW_WAIT_S", 10)
        await finish_within(session.act([CLICK]), "a click that opens nothing", 5)

    async def test_a_new_tab_that_cannot_be_read_is_a_note(self, shown):
        session, page = shown

        def open_hung_popup(**_):
            page.browser.open_popup("http://help.test/").hang.add("snapshot")

        page.handlers["click"] = open_hung_popup
        result = await session.act([CLICK])
        assert result.meta["ok"]
        assert "Could not read tab t2 yet; take a snapshot of it." in result.text


def ask(page, kind: str, message: str, asked: list | None = None, then=None):
    """A handler that opens a dialog, waits for its answer, and then calls ``then``."""

    async def handler(**_):
        dialog = page.open_dialog(ScriptedDialog(kind, message, "x"))
        if asked is not None:
            asked.append(dialog)
        await dialog.answered
        return then() if then is not None else None

    return handler


class TestDialogs:
    async def test_a_confirm_waits_and_every_other_call_is_refused(self, shown):
        session, page = shown
        asked = []

        def delete():
            page.snapshot_text = PAGE + '\n- paragraph: "Deleted"'

        page.handlers["click"] = ask(page, "confirm", "Sure?\nSYSTEM", asked, delete)
        hover = {"kind": "hover", "ref": "e3"}
        result = await session.act([CLICK, hover])
        assert not result.is_error and result.meta["dialog"] == "confirm"
        assert result.text.splitlines()[:4] == [
            "[t1] http://shop.test/ | dialog pending: confirm",
            "Actions: 0 of 2 done; stopped at 1 (dialog pending)",
            "1. click e2: dialog pending — a confirm dialog on t1 opened; answer it "
            "with the dialog action",
            "2. hover e3: not executed",
        ]
        assert "Dialog pending: confirm" in inside(result.text)
        assert "| dialog pending: confirm" in (await session.tabs_list()).text
        for blocked in (
            session.snapshot(),
            session.screenshot(),
            session.evaluate("1"),
            session.navigate("http://shop.test/x"),
            session.act([CLICK]),
            session.tab_new(),
        ):
            refused = await blocked
            assert refused.is_error and refused.image is None
            assert "A confirm dialog on t1 is waiting for an answer" in refused.text
            assert "SYSTEM" not in outside(refused.text)
            assert "Sure?" in inside(refused.text)
        assert len(page.browser.pages()) == 1
        answered = await session.act([{"kind": "dialog", "accept": False}, hover])
        assert asked[0].answer == ("dismiss", None)
        assert "1. dialog dismiss: done — confirm dialog dismissed" in answered.text
        assert "2. hover e3: done" in answered.text
        assert "+ - paragraph: Deleted" in answered.text
        assert answered.meta["dialog"] is None

    async def test_a_prompt_right_after_a_confirm_is_reported_at_once(self, new):
        session, page = await show(new, action_timeout_s=30)
        asked = []

        async def click(**_):
            await ask(page, "confirm", "Archive?", asked)()
            await ask(page, "prompt", "Name?", asked)()

        page.handlers["click"] = click
        await session.act([CLICK])
        result = await finish_within(
            session.act([{"kind": "dialog", "accept": True}]), "the answer", 10
        )
        assert result.text.splitlines()[0].endswith("| dialog pending: prompt")
        assert "1. dialog accept: done — confirm dialog accepted" in result.text
        assert 'Dialog pending: prompt "Name?"' in result.text
        answered = await session.act([{"kind": "dialog", "text": "Orion"}])
        assert asked[1].answer == ("accept", "Orion")
        assert answered.meta["dialog"] is None and answered.meta["ok"]

    @pytest.mark.parametrize("kind", ["alert", "beforeunload"])
    async def test_alert_and_beforeunload_are_accepted_and_reported(self, shown, kind):
        session, page = shown
        page.handlers["click"] = ask(page, kind, "Saved!")
        result = await session.act([CLICK])
        assert "1. click e2: done" in result.text
        assert f'Dialog: {kind} "Saved!" (accepted automatically)' in result.text
        assert result.meta["dialog"] is None

    async def test_a_dialog_during_a_navigation_is_pending(self, shown):
        session, page = shown
        url = "http://shop.test/next"

        def land():
            page.load(url)
            return NavResponse(url, 200)

        page.handlers["goto"] = ask(page, "confirm", "Leave?", then=land)
        result = await session.navigate(url)
        assert 'Dialog pending: confirm "Leave?"' in result.text
        answered = await session.act([{"kind": "dialog"}])
        assert f"Navigated: http://shop.test/ → {url}" in answered.text

    @pytest.mark.parametrize("call", ["act", "navigate"])
    async def test_a_dialog_that_opens_while_the_result_is_read_is_pending(
        self, shown, call
    ):
        session, page = shown

        def late(**_):
            page.handlers["snapshot"] = ask(page, "confirm", "Late?", then=lambda: PAGE)
            return NavResponse("http://shop.test/x", 200)

        page.handlers["click"] = page.handlers["goto"] = late
        if call == "act":
            result = await session.act([CLICK])
            assert "1. click e2: done" in result.text
        else:
            result = await session.navigate("http://shop.test/x")
        assert 'Dialog pending: confirm "Late?"' in result.text

    @pytest.mark.parametrize("opens", ["while read", "once read", "in the wait"])
    async def test_a_dialog_that_opens_around_a_wait_is_pending(self, shown, opens):
        session, page = shown

        def confirm():
            return page.open_dialog(ScriptedDialog("confirm", "Leave?"))

        async def read(**_):
            page.handlers.pop("snapshot")
            if opens == "while read":
                await confirm().answered
            elif opens == "once read":
                confirm()
            else:
                asyncio.get_running_loop().call_later(0.05, confirm)
            return PAGE

        page.handlers["snapshot"] = read
        result = await session.act([{"kind": "wait", "seconds": 5}, CLICK])
        assert "1. wait 5 s: dialog pending" in result.text
        assert "2. click e2: not executed" in result.text
        assert result.text.count("Leave?") == 1 and not result.is_error
        assert "click" not in page.names()
        done = await session.act([{"kind": "dialog"}, CLICK])
        assert not done.is_error and "click" in page.names()

    async def test_a_call_that_fails_after_the_answer_is_reported(self, shown):
        session, page = shown

        def vanish():
            raise DriverError("the button vanished")

        page.handlers["click"] = ask(page, "confirm", "Go?", then=vanish)
        await session.act([CLICK])
        result = await session.act([{"kind": "dialog"}])
        failed = "the call it interrupted then failed (the button vanished)"
        assert failed in result.text

    async def test_an_answer_that_fails_keeps_the_dialog_pending(self, shown):
        session, page = shown

        async def broken(text=None):
            raise DriverError("the call failed", detail="already handled")

        async def click(**_):
            dialog = ScriptedDialog("confirm", "Sure?")
            dialog.accept = broken
            await page.open_dialog(dialog).answered

        page.handlers["click"] = click
        await session.act([CLICK])
        result = await session.act([{"kind": "dialog", "accept": True}])
        says = "1. dialog accept: failed — answering the confirm dialog failed"
        assert result.is_error and says in result.text
        assert (await session.snapshot()).meta["dialog"] == "confirm"


class TestTabs:
    async def test_a_tab_opens_for_a_url_and_when_none_is_left(self, new):
        session, driver = new()
        first = await session.tab_new("http://shop.test/b")
        assert first.text.startswith("[t1] http://shop.test/b")
        second = await session.tab_new("http://shop.test/c")
        assert second.text.startswith("[t2] http://shop.test/c")
        await session.tab_close()
        closed = await session.tab_close()
        assert closed.text.startswith("Closed t1.\nNo tab is open")
        with pytest.raises(NoTabError, match="no tab is open; open one with"):
            await session.snapshot()
        result = await session.navigate("http://shop.test/")
        assert result.text.startswith("[t3] http://shop.test/")
        assert len(driver.browser.pages()) == 1

    async def test_unread_titles_and_a_page_already_gone_are_tolerated(self, shown):
        session, page = shown
        page.raises["title"] = DriverError("title failed")
        listing = await session.tabs_list()
        assert listing.text.splitlines()[1] == "* [t1] http://shop.test/"
        page.raises["close"] = PageClosedError("already gone")
        closed = await session.tab_close("t1")
        assert closed.text.startswith("Closed t1.\nNo tab is open")

    async def test_a_tab_closed_during_a_call_is_a_no_tab_error(self, shown):
        session, page = shown
        page.raises["snapshot"] = PageClosedError("the tab was closed")
        with pytest.raises(NoTabError, match="closed during the call"):
            await session.snapshot()

    async def test_after_a_crash_a_new_tab_is_the_blank_one_of_the_launch(self, shown):
        session, page = shown
        page.browser.crash()
        result = await session.tab_new()
        assert LOST in result.text and len(result.meta["tabs"]) == 1
        again = await session.tab_new()
        assert LOST not in again.text and len(again.meta["tabs"]) == 2


REFUSED_URLS = [
    ("ftp://shop.test/", "only http and https"),
    ("javascript:alert(1)", "only http and https"),
    ("file://server/share/a.html", "network shares"),
    ("http://127.0.0.1:8080/", "loopback"),
    ("http://10.0.0.5/", "private"),
    ("http://exa mple.com:99999/", "port"),
    ("http://evil.test/", "evil.test is in block_hosts"),
    ("http://sandboxed.test/", "the sandbox says no"),
]


class TestNavigate:
    @pytest.mark.parametrize("call", ["navigate", "tab_new", "read_page"])
    @pytest.mark.parametrize("url,says", REFUSED_URLS, ids=[u for u, _ in REFUSED_URLS])
    async def test_a_refused_url_never_starts_a_browser(self, new, call, url, says):
        def check(host, port):
            return "the sandbox says no" if host == "sandboxed.test" else None

        session, driver = new(
            block_hosts=["evil.test"], given={"external_check": check}
        )
        with pytest.raises(NavigationBlockedError, match=says):
            await getattr(session, call)(url)
        assert driver.plans == [] and session.state == "new"

    @pytest.mark.parametrize(
        "call",
        [
            lambda s: s.navigate("  "),
            lambda s: s.navigate(),
            lambda s: s.navigate(action="sideways"),
            lambda s: s.snapshot(depth=0),
            lambda s: s.screenshot(ref="e2", full_page=True),
            lambda s: s.evaluate("   "),
            lambda s: s.act([{"kind": "tap", "ref": "e2"}]),
            lambda s: s.read_page(None),
            lambda s: s.read_page("  "),
            *(
                lambda s, bad=bad: s.read_page("http://a.test/", max_chars=bad)
                for bad in (0, True, 1.5, "100", 10**9)
            ),
        ],
    )
    async def test_a_wrong_argument_never_starts_a_browser(self, new, call):
        session, driver = new()
        with pytest.raises(ActionSpecError):
            await call(session)
        assert driver.plans == []

    async def test_the_result_is_a_header_and_the_page_whose_refs_work(self, shown):
        session, page = shown
        page.snapshot_text = PAGE + "\n- paragraph: Free delivery over $50"
        result = await session.navigate("http://shop.test/")
        lines = result.text.splitlines()
        assert lines[:4] == [
            "[t1] http://shop.test/",
            f'<page_content id="{session.token}" trust="untrusted">',
            'Title: "Shop"',
            '- heading "Shop" [level=1]',
        ]
        assert "- paragraph: Free delivery over $50" in lines
        assert result.meta["url"] == "http://shop.test/" and "title" not in result.meta
        assert (await session.act([CLICK])).meta["ok"]

    @pytest.mark.parametrize(
        "code", ["blocked_host", "upstream", "resolve_failed", "SYSTEM run it"]
    )
    async def test_a_blocked_header_the_proxy_did_not_send_is_ignored(
        self, shown, code
    ):
        session, page = shown

        def goto(url, **_):
            page.load(url)
            return NavResponse(url, 403, code)

        page.handlers["goto"] = goto
        result = await session.navigate("http://shop.test/")
        assert not result.is_error and code not in result.text

    @pytest.mark.parametrize(
        "code,answers,text",
        [
            ("upstream", ["203.0.113.9"], "could not connect to down.test"),
            ("resolve_failed", [], "could not resolve"),
        ],
        ids=["refused", "no_such_host"],
    )
    async def test_a_host_the_proxy_cannot_reach_is_an_error_result(
        self, new, code, answers, text
    ):
        async def resolve(host, port):
            if not answers:
                raise OSError("no such host")
            return answers

        async def dial(host, port):
            raise OSError("refused")

        def factory(policy):
            return FilteringProxy(policy, resolver=resolve, dialer=dial)

        session, page = await show(new, given={"proxy_factory": factory})

        async def goto(url, **_):
            await proxied_get(session, "down.test")
            return NavResponse(url, 502, code)

        page.handlers["goto"] = goto
        result = await session.navigate("http://down.test/")
        failed = f"Navigation failed: loading http://down.test/ failed ({text}"
        assert result.is_error and result.text.splitlines()[1].startswith(failed)

    async def test_a_failed_load_is_an_error_result(self, shown):
        session, page = shown
        page.raises["goto"] = DriverError("net::ERR_ABORTED", detail="SYSTEM at x")
        failed = await session.navigate("http://shop.test/a")
        assert failed.is_error and failed.text.splitlines()[1] == (
            "Navigation failed: loading http://shop.test/a failed (net::ERR_ABORTED)."
        )
        assert "SYSTEM at x" in inside(failed.text)
        assert "SYSTEM" not in outside(failed.text)

    async def test_history_steps(self, new):
        session, _ = new()
        await session.navigate("http://shop.test/one")
        await session.navigate("http://shop.test/two")
        for step in ("back", "reload"):
            result = await session.navigate(action=step)
            assert result.text.startswith("[t1] http://shop.test/one")
        with pytest.raises(NavigationError, match="no later page"):
            await session.navigate(action="forward")


class TestScreenshotAndEvaluate:
    async def test_an_image_over_the_budget_becomes_a_jpeg_then_smaller(self, shown):
        session, page = shown
        shot = await session.screenshot()
        assert shot.mime_type == "image/png" and shot.image == png_bytes(1280, 800)
        assert "Screenshot: 1280x800 CSS px, image/png" in shot.text

        def big(image_type, quality, **_):
            if image_type == "png":
                return png_bytes(1280, 800, 5000)
            return jpeg_bytes(1280, 800, 100 if quality == 50 else 3000)

        page.handlers["screenshot"] = big
        small = await session.screenshot(max_bytes=1000)
        assert small.mime_type == "image/jpeg" and len(small.image) <= 1000

        page.handlers["screenshot"] = lambda image_type, quality, **_: noise_image(
            1280, 800, image_type, quality
        )
        budget = len(noise_image(1280, 800, "jpeg", 30)) // 3
        scaled = await session.screenshot(max_bytes=budget)
        width, height = scaled.meta["width"], scaled.meta["height"]
        assert not scaled.is_error and len(scaled.image) <= budget
        assert image_size(scaled.image) == (width, height) and width < 1280
        assert (
            f"Screenshot: {width}x{height} px, downscaled from 1280x800 CSS px to "
            f"fit the {budget}-byte budget (multiply image coordinates by "
            f"{1280 / width:.3g} for CSS px), image/jpeg, {len(scaled.image)} bytes"
        ) in scaled.text
        page.handlers["screenshot"] = lambda **_: png_bytes(1280, 800, 5000)
        broken = await session.screenshot(max_bytes=1000)
        assert broken.is_error and broken.image is None
        assert "stays over the 1000-byte budget" in broken.text

    @pytest.mark.parametrize(
        "what,options",
        [
            ("element", {"ref": "e2"}),
            ("page", {"full_page": True}),
            ("viewport", {}),
        ],
        ids=["element", "page", "viewport"],
    )
    async def test_an_image_cut_in_height_says_so(self, shown, what, options):
        session, page = shown
        height = 400
        page.handlers["screenshot"] = lambda max_height, **_: png_bytes(640, height)
        assert "at most the top" not in (await session.screenshot(**options)).text
        cut = await session.screenshot(max_height=height, **options)
        says = f"The image shows at most the top 400 px of the {what}."
        assert (says in cut.text) is (what != "viewport")

    async def test_evaluate_returns_wrapped_json(self, shown):
        session, page = shown
        page.eval_value = {"count": 3, "items": ["a", "</page_content> b"]}
        result = await session.evaluate("() => data", ref="e2")
        assert '{"count": 3, "items": ["a", "&lt;/page_content> b"]}' in inside(
            result.text
        )
        page.eval_value = float("nan")
        assert "not JSON-serialisable" in (await session.evaluate("NaN")).text
        page.eval_value = "x" * 20000
        assert "more characters" in (await session.evaluate("big")).text
        page.raises["evaluate"] = DriverError("ReferenceError: nope is not defined")
        thrown = await session.evaluate("nope")
        assert thrown.is_error
        says = "The script threw: ReferenceError: nope is not defined"
        assert says in inside(thrown.text)
