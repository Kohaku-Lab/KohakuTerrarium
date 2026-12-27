"""E2E journey: a person gives their creatures the looks they like.

The writer starts with the look its config names. They right-click the figure at the message
box and take one that is never given at random; a second window shows it too. The critic gets
a picture of their own from the menu of the list, and on the phone both get another one. All
of it is there after a reload, after a restart of the server and in a copy of the session. A picture
that is deleted leaves no empty place, and with pictures off nothing offers the choice.
Somebody who wants no animation keeps the figure still, and still sees that she works.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

from pathlib import Path

import pytest

from tests.e2e._kt import Kt
from tests.helpers.packages.look_files import EXAMPLE, drawing
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
WIDE = {"viewport": {"width": 1280, "height": 860}, "locale": "en-US"}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
SLOW = {"match": "Friday", "response": "..", "chunk_size": 1, "delay_per_chunk": 4}
# How much of the picture of the figure is drawn.
DRAWN = """sheet => {
  const { width, height } = sheet
  const { data } = sheet.getContext("2d").getImageData(0, 0, width, height)
  return data.filter((value, at) => at % 4 === 3 && value).length / (width * height)
}"""


def test_creatures_get_the_looks_their_user_chooses(tmp_path, browser):
    kt = Kt(tmp_path / "home", [SLOW, *["Good morning."] * 5])
    for name, look in (("writer", "Jade"), ("critic", "")):
        (kt.home / name).mkdir()
        (kt.home / name / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\nlook: {look}\n", "utf-8"
        )
    errors = []

    def looks(server, session: str) -> dict[str, str]:
        """The look of each creature, as the server tells it."""
        creatures = server.get(f"/api/sessions/active/{session}")["creatures"]
        return {one["name"]: one["look"] for one in creatures}

    def open_page(server, session: str, **how):
        page = browser.new_context(**(how or WIDE)).new_page()
        page.set_default_timeout(SHOWN)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=session/{session}")
        return page

    def shows(page, look: str) -> None:
        """Wait until the list shows somebody with ``look``, and its picture has come."""
        face = page.locator(f"[data-test=conversation-rail] [data-look={look}] img")
        face.wait_for()
        page.wait_for_function(
            "face => face.naturalWidth > 0", arg=face.element_handle()
        )

    def middle(page) -> tuple[float, float]:
        """A place on the figure at the message box."""
        figure = page.locator("[data-test=edge-figure][data-up=true] .acting").first
        figure.wait_for()
        box = figure.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.7

    def held(page, entry: str) -> None:
        """Keep a finger on the figure until its menu has ``entry``."""
        x, y = middle(page)
        finger = page.context.new_cdp_session(page)
        touch = {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]}
        finger.send("Input.dispatchTouchEvent", touch)
        page.get_by_role("menuitem", name=entry).wait_for()
        finger.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def pulled(page, across: int) -> None:
        """Take the figure with a finger and move it so many px to the side."""
        x, y = middle(page)
        finger = page.context.new_cdp_session(page)
        for step in range(11):
            at = {"x": x + across * step / 10, "y": y}
            kind = "touchMove" if step else "touchStart"
            finger.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [at]})
        finger.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def lands(page, button: str, then: str) -> None:
        """Tap until ``then`` is there: the page drops the second half of a double tap."""

        def there() -> bool:
            page.locator(then).is_visible() or page.locator(button).tap()
            return page.locator(then).is_visible()

        wait_until_sync(there, interval=0.3, what=then, timeout=SHOWN / 1000)

    def picks(page, look: str) -> None:
        """Tap a look on the phone until the choice closes."""
        one = page.locator(f"[data-test=look-choice-{look}]")

        def closed() -> bool:
            if one.is_visible():
                one.tap()
            return not one.is_visible()

        wait_until_sync(closed, interval=0.5, what=look, timeout=SHOWN / 1000)

    with kt.serve() as server:
        body = {"config_path": str(kt.home / "writer"), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", body)
        session, writer = made["session_id"], made["creatures"][0]["creature_id"]
        server.post(
            f"/api/sessions/active/{session}/creatures",
            {"name": "critic", "config_path": str(kt.home / "critic")},
        )
        first = looks(server, session)
        assert first["writer"] == "jade" and first["critic"] not in ("", "jade")

        said = f"/api/sessions/{session}/creatures/{writer}"
        server.post(f"{said}/input", {"content": "Hello", "event_id": "hello"})
        wait_until_sync(
            lambda: "Good morning." in server.http.get(f"{said}/history").text,
            what="the answer",
        )

        page, other = (open_page(server, session) for _ in range(2))
        for window in (page, other):
            shows(window, "jade")

        page.mouse.click(*middle(page), button="right")
        page.get_by_role("menuitem", name="Change look").click()
        page.locator("[data-test=look-choice-kohaku]").click()
        for window in (page, other):
            shows(window, "kohaku")
        page.locator("[data-test=look-dialog]").wait_for(state="detached")

        page.locator("[data-test=more-critic]").click()
        page.get_by_role("menuitem", name="Change look").click()
        page.locator("[data-test=look-choice-own]").click()
        page.locator("[data-test=look-zip-file]").set_input_files(EXAMPLE)
        page.locator("[data-test=look-preview] [data-playing=work]").wait_for()
        waves = {"name": "wave.png", "mimeType": "image/png", "buffer": drawing()}
        page.locator("[data-test=look-act-files]").set_input_files(waves)
        page.locator("[data-test=look-act-act-1]").click()
        page.locator("[data-test=look-preview] [data-playing=work]").wait_for()
        page.locator("[data-test=look-name]").fill("Pip")
        page.locator("[data-test=look-keep]").click()
        shows(other, "own-pip")
        page.reload()
        for look in ("kohaku", "own-pip"):
            shows(page, look)
        assert looks(server, session) == {"writer": "kohaku", "critic": "own-pip"}

        in_chat = "[data-test=edge-figure]"
        page.mouse.click(*middle(page), button="right")
        page.get_by_role("menuitem", name="Keep it still").click()
        page.locator(f"{in_chat} [data-playing='']").wait_for()
        server.post(f"{said}/input", {"content": "Friday?", "event_id": "friday"})
        sheet = page.locator(f"{in_chat} [data-playing=work] canvas")
        sheet.wait_for()
        assert sheet.evaluate(DRAWN) > 0.1
        page.locator(f"{in_chat} [data-playing=idle]").wait_for()

        phone = open_page(server, session, **PHONE, is_mobile=True, locale="en-US")
        phone.locator("[data-test=touch-session-title]").tap()
        phone.locator("[data-test=inside-sheet]").wait_for()
        about = "[data-test=phone-agent-look]"
        lands(phone, "[data-test=inside-about-critic]", about)
        # It gets another name there, and is offered under it.
        lands(phone, "[data-test=phone-agent-rename]", ".el-message-box input")
        phone.locator(".el-message-box input").fill("judge")
        phone.get_by_role("button", name="Save").tap()
        # The sheet under the former name leaves first.
        phone.locator(about).wait_for(state="hidden")
        lands(phone, "[data-test=inside-about-judge]", about)
        for look in ("onyx", "own-pip"):
            lands(phone, about, f"[data-test=look-choice-{look}]")
            picks(phone, look)
            shows(page, look)

        # A finger carries the figure to the side, and she is there after a reload.
        phone.reload()
        stood = middle(phone)[0]
        pulled(phone, -150)
        # The page takes back what the sheets left in the history of the browser, which
        # gives up a reload that is under way then.
        phone.wait_for_function(
            "() => (({ ktDepth, ktPages }) => ktDepth === ktPages.length - 1)(history.state)",
            timeout=SHOWN,
        )
        phone.reload()
        assert abs(middle(phone)[0] - (stood - 150)) < 3
        assert not phone.get_by_role("menu").count()

        # A finger that stays on the figure offers it too.
        held(phone, "Change look")
        change = "[role=menuitem]:has-text('Change look')"
        lands(phone, change, "[data-test=look-choice-kt]")
        picks(phone, "kt")
        shows(page, "kt")

        # From the same menu the figure alone is hidden, on this device; Settings has it back.
        phone.reload()
        held(phone, "Hide it here")
        lands(phone, "[role=menuitem]:has-text('Hide it here')", ".el-message")
        assert not phone.locator(in_chat).count()
        page.mouse.click(*middle(page), button="right")
        page.get_by_role("menuitem", name="Hide it here").click()
        page.get_by_text("Figure in the chat brings it back").wait_for()
        assert not page.locator(in_chat).count()
        shows(page, "kt")
        page.get_by_role("button", name="Settings", exact=True).first.click()
        page.locator(".kt-settings-search input").fill("desk pet off")
        page.get_by_role("button", name="Appearance").first.click()
        row = page.locator("[data-test=settings-looks-size]")
        row.get_by_role("button", name="Medium").click()
        page.goto(f"{server.url}/?open=session/{session}")
        middle(page)

    chosen = {"writer": "kt", "judge": "own-pip"}
    with kt.serve(port=server.port) as server:

        def runs(session: str) -> bool:
            path = f"/api/sessions/active/{session}"
            return server.http.get(path).status_code == 200

        wait_until_sync(lambda: runs(session), what="the session", timeout=60)
        assert looks(server, session) == chosen

        [file] = kt.sessions(".kohakutr")
        # A branch has the names of its moment, before the critic was renamed, and the looks.
        events = server.get(f"/api/sessions/{file.stem}/events?limit=1000")["events"]
        last = max(one["event_id"] for one in events)
        copy = server.post(
            f"/api/sessions/{file.stem}/fork", {"at_event_id": last, "name": "copy"}
        )
        again = server.post(f"/api/sessions/{Path(copy['path']).stem}/resume", {})
        assert looks(server, again["instance_id"]) == {
            "writer": "kt",
            "critic": "own-pip",
        }

        page = open_page(server, session)
        shows(page, "own-pip")
        page.locator("[data-test=more-judge]").click()
        page.get_by_role("menuitem", name="Change look").click()
        page.locator("[data-test=look-choice-remove]").click()
        page.get_by_role("button", name="Delete", exact=True).click()
        page.locator("[data-test=look-choice-own-pip]").wait_for(state="detached")
        page.keyboard.press("Escape")
        shows(page, "own-pip")

        page.evaluate("localStorage.setItem('kt.looks', '0')")
        page.reload()
        page.locator("[data-test=more-judge]").click()
        page.get_by_role("menuitem", name="Remove").wait_for()
        assert not page.get_by_role("menuitem", name="Change look").count()
        assert not page.locator("[data-look]").count()
    assert errors == []
