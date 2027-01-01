"""E2E journeys: people read the last line of a long conversation, or put the figure aside.

They go to another page of the session and to the Lab. Whenever the conversation is on the
page again, from its first picture on, its last line stands above the figure at the message
box. They write a long message and wait while the creature works: the view stays at the end
and the figure where she is, as long as nobody scrolls. Scrolled up a little, so that the
last line stands beside her, she stays as well while the message box grows. Somebody who scrolled up is where
they were after they come back, without the figure. Without figures the buttons below the
last answer are whole.

The other carries her away from the text and finds her there again. A third reads on a phone
and can press every button of the last answer. In both engines that show KT: Chromium, and WebKit, which the
desktop app has on macOS and Linux.

Needs the built page, Playwright and its browsers, as ``test_page.py``.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
SENTENCE = "Moss grows slowly on the shady side of the jar. "
ANSWER = "\n\n".join(f"Paragraph {n}. {SENTENCE * 8}" for n in range(30)) + "\n\nAll."
# Nothing can be read of it while the line counts the seconds, from ten on.
LATE = {"match": "Friday", "response": "  ", "chunk_size": 2, "delay_per_chunk": 14}

# What stands in each picture: how far the last line ends above the message box, whether the
# figure is there, and where the line at the top is. It is read when the page has answered to
# new sizes, right before the picture is drawn: a task after it may come behind the next key.
# What lies at a point of the page from the top down, and what the figure shows.
THERE = """([x, y]) => {
  const said = (one) => one.dataset.test || one.className || one.tagName
  const acting = document.querySelector("[data-test=edge-figure] .acting")
  return JSON.stringify({
    under: document.elementsFromPoint(x, y).slice(0, 4).map(said),
    up: acting.closest("[data-up]").dataset.up,
    plays: [acting.dataset.playing, acting.dataset.move],
    focus: [document.hasFocus(), document.visibilityState],
  })
}"""

WATCH = """() => {
  const shown = (what) => [...document.querySelectorAll(what)].filter((e) => e.checkVisibility()).at(-1)
  window.now = () => {
    const [view, figure] = [shown(".kt-transcript-viewport"), shown("[data-test=edge-figure]")]
    const lines = view ? [...view.querySelectorAll("p")] : []
    if (!figure || !lines.length) return null
    const [box, top] = [figure.getBoundingClientRect(), view.getBoundingClientRect().top]
    const first = lines.find((line) => line.getBoundingClientRect().bottom > top + 9)
    return {
      above: box.bottom - lines.at(-1).getBoundingClientRect().bottom,
      figure: figure.dataset.up === "true",
      tall: figure.querySelector(".edge-figure__seat").offsetHeight,
      reads: [first.textContent.slice(0, 13), Math.round(first.getBoundingClientRect().top - top)],
    }
  }
  window.seen = []
  // Sizes are told from the outside in, and those that change meanwhile in a further round.
  const [outer, inner] = [document.createElement("div"), document.createElement("div")]
  outer.style.cssText = "position: fixed; visibility: hidden"
  outer.append(inner)
  document.body.append(outer)
  const other = (box) => (box.style.width = box.style.width === "1px" ? "2px" : "1px")
  new ResizeObserver(() => other(inner)).observe(outer)
  new ResizeObserver(() => now() && seen.push(now())).observe(inner)
  const frame = () => (other(outer), requestAnimationFrame(frame))
  frame()
}"""


# The conversation is lower for one layout, and as high again before anybody looks.
BLINK = """() => {
  const view = [...document.querySelectorAll(".kt-transcript-viewport")].at(-1)
  view.firstElementChild.style.marginTop = "-20px"
  void (view.scrollHeight + view.scrollTop)
  view.firstElementChild.style.marginTop = ""
}"""


# Her place is there before her picture, which a slow line brings after the words.
DRAWN = """() => {
  const picture = document.querySelector("[data-test=edge-figure] .acting img[src]")
  return !!picture?.complete && picture.naturalWidth > 0
}"""


@contextmanager
def long_conversation(home) -> Iterator[str]:
    """The address of a session with a creature that has given a long answer."""
    kt = Kt(home, [LATE, {"response": ANSWER}])
    (kt.home / "moss").mkdir()
    (kt.home / "moss/config.yaml").write_text(
        "name: moss\nsystem_prompt: You help.\nlook: Jade\n", "utf-8"
    )
    with kt.serve() as server:
        body = {"config_path": str(kt.home / "moss"), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", body)
        session, moss = made["session_id"], made["creatures"][0]["creature_id"]
        said = f"/api/sessions/{session}/creatures/{moss}"
        server.post(f"{said}/input", {"content": "Hello", "event_id": "hello"})
        wait_until_sync(
            lambda: "Paragraph 29." in server.http.get(f"{said}/history").text,
            what="the answer",
        )
        yield f"{server.url}/?open=session/{session}"


def test_the_last_line_stands_above_the_figure(tmp_path, each_browser):
    with long_conversation(tmp_path / "home") as address:
        size = {"width": 1280, "height": 860}
        page = each_browser.new_page(viewport=size, locale="en-US")
        page.goto(address)
        figure = page.locator("[data-test=edge-figure][data-up=true]")
        figure.wait_for(timeout=SHOWN)
        page.evaluate(WATCH)
        tabs = page.locator("[data-test=session-v2] header [role=tab]")
        lab = page.get_by_role("button", name="Lab", exact=True).first

        def to_the_lab() -> None:
            """Until the browser can go back from there."""
            was = page.evaluate("JSON.stringify(history.state)")
            lab.click()
            left = "was => JSON.stringify(history.state) !== was"
            page.wait_for_function(left, arg=was, timeout=SHOWN)

        def away_and_back() -> list[list[dict]]:
            """What was seen since the return, from the Graph page and from the Lab."""
            returns = []
            for leave, back in (
                (tabs.nth(1).click, tabs.nth(0).click),
                (to_the_lab, page.go_back),
            ):
                leave()
                page.wait_for_function("() => !now()", timeout=SHOWN)
                page.evaluate("() => void (seen.length = 0)")
                back()
                page.wait_for_function("() => seen.length > 30", timeout=SHOWN)
                returns.append(page.evaluate("() => seen"))
            return returns

        def at_rest() -> dict:
            return page.evaluate("now()")

        page.get_by_text("Paragraph 29.").wait_for(timeout=SHOWN)
        page.evaluate("() => void (seen.length = 0)")
        page.wait_for_function("() => seen.length > 60", timeout=SHOWN)
        for seen in away_and_back():
            assert seen[-1]["figure"]
            assert min(one["above"] for one in seen) >= at_rest()["tall"]

        box = page.locator("textarea:visible").last
        page.locator(".kt-transcript-viewport:visible").last.hover()
        page.mouse.wheel(0, -60)
        page.wait_for_function("() => now().above < 200", timeout=SHOWN)
        page.wait_for_timeout(600)
        beside = at_rest()["above"]
        assert not page.locator("[data-test=jump-to-latest]").count()
        for write in (SENTENCE * 16, ""):
            page.evaluate("() => void (seen.length = 0)")
            box.press_sequentially(write) if write else box.fill("")
            page.wait_for_timeout(400)
            # A busy computer draws a picture only now and then.
            page.wait_for_function("() => seen.length > 5", timeout=SHOWN)
            drawn = page.evaluate("() => seen")
            assert all(one["figure"] for one in drawn)
            assert not [one for one in drawn if abs(one["above"] - beside) > 2], beside
        page.mouse.wheel(0, 200)
        page.wait_for_timeout(600)

        page.evaluate("() => void (seen.length = 0)")
        box.press_sequentially(SENTENCE * 16 + "Until Friday.")
        page.keyboard.press("Enter")
        page.locator("[data-test=session-v2]").get_by_text("s so far").wait_for(
            timeout=SHOWN
        )
        for _ in range(3):
            page.evaluate(BLINK)
            page.wait_for_timeout(400)
        assert all(one["figure"] for one in page.evaluate("() => seen"))
        assert not page.locator("[data-test=jump-to-latest]").count()
        page.locator("[data-test=session-v2]").get_by_text("KohakUwUing").wait_for(
            state="detached", timeout=SHOWN
        )

        # In a low window she is smaller, and stays while the message box grows.
        her = "() => document.querySelector('.edge-figure__seat').offsetWidth"
        tall = page.evaluate(her)
        page.set_viewport_size({"width": 1280, "height": 480})
        page.wait_for_function(f"(tall) => ({her})() < tall", arg=tall, timeout=SHOWN)
        box.fill("one\ntwo")
        page.wait_for_timeout(600)
        assert figure.is_visible() and at_rest()["figure"]
        box.fill("")
        page.set_viewport_size(size)
        page.wait_for_function(f"(tall) => ({her})() === tall", arg=tall, timeout=SHOWN)

        page.locator(".kt-transcript-viewport:visible").last.hover()
        page.mouse.wheel(0, -900)
        figure.wait_for(state="detached", timeout=SHOWN)
        # The wheel still turns for a moment in WebKit, on a busy computer a long one.
        page.evaluate("() => void (seen.length = 0)")
        page.wait_for_function(
            """() => {
              const last = seen.slice(-30).map((one) => one.reads.join())
              return last.length === 30 && new Set(last).size === 1
            }""",
            timeout=SHOWN,
        )
        name, stood = at_rest()["reads"]
        for seen in away_and_back():
            assert not any(one["figure"] for one in seen)
            again, stands = seen[-1]["reads"]
            assert again == name and abs(stands - stood) <= 2

        page.evaluate("localStorage.setItem('kt.looks', '0')")
        page.reload()
        page.locator("[data-test=jump-to-latest]").click(timeout=SHOWN)
        page.wait_for_function(
            """() => {
              const buttons = [...document.querySelectorAll(".chat-msg-actions")].at(-1)
              if (!buttons) return false
              const view = buttons.closest(".kt-transcript-viewport").getBoundingClientRect()
              const { top, bottom } = buttons.getBoundingClientRect()
              return top > view.top && bottom + 4 <= view.bottom
            }""",
            timeout=SHOWN,
        )


def test_the_figure_stays_where_she_was_put(tmp_path, each_browser):
    with long_conversation(tmp_path / "home") as address:
        size = {"width": 1700, "height": 860}
        page = each_browser.new_page(viewport=size, locale="en-US")
        page.goto(address)
        figure = page.locator("[data-test=edge-figure][data-up=true]")
        figure.wait_for(timeout=SHOWN)
        page.wait_for_function(DRAWN, timeout=SHOWN)
        page.evaluate(WATCH)
        seat = figure.locator(".edge-figure__seat")
        taken = page.locator("[data-test=edge-figure].is-carried")
        text = page.get_by_text("Paragraph 29.")
        composer = page.locator("[data-test=v2-composer-area] textarea").last

        def place() -> tuple[float, float]:
            """Her left end and that of the last line, once both rest."""
            page.wait_for_timeout(900)
            return seat.bounding_box()["x"], text.bounding_box()["y"]

        def carry(to: float) -> None:
            """Take her at the chest and carry the middle of her to ``to``."""
            box = seat.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.7
            page.mouse.move(x, y)
            there = page.evaluate(THERE, [x, y])
            page.mouse.down()
            page.mouse.move((x + to) / 2, y - 20, steps=5)
            page.wait_for_timeout(100)
            assert taken.count(), f"She is not taken at {x}, {y}: {there}"
            page.mouse.move(to, y - 20, steps=5)

        def greet_until_she_serves() -> None:
            """Until she answers the pointer with the act that is drawn beside where she
            stands; she takes another one than the last each time."""
            page.evaluate("() => void (Math.random = () => 0.99)")
            box = seat.bounding_box()
            for _ in range(20):
                page.mouse.move(box["x"] - 200, 200)
                page.wait_for_timeout(200)
                page.mouse.move(box["x"] + wide / 2, box["y"] + wide / 2)
                page.wait_for_timeout(1000)
                if figure.locator("[data-playing=serve]").count():
                    return
            pytest.fail("She never serves")

        home, line = place()
        wide = seat.bounding_box()["width"]
        field = composer.bounding_box()

        greet_until_she_serves()
        carry(field["x"] + 200)
        assert abs(place()[0] + wide / 2 - field["x"] - 200) < 3
        assert not page.evaluate("getSelection().toString()")
        page.mouse.up()
        assert place()[1] == line

        carry(1690)
        assert place()[1] == line
        page.mouse.up()
        aside, lower = place()
        assert aside > field["x"] + field["width"]
        assert lower > line + 60
        assert not page.locator("[data-test=jump-to-latest]").count()

        page.reload()
        figure.wait_for(timeout=SHOWN)
        page.wait_for_function(DRAWN, timeout=SHOWN)
        assert abs(place()[0] - aside) < 3

        box = seat.bounding_box()
        middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.7)
        page.mouse.click(*middle, button="right")
        page.get_by_role("menuitem", name="Back to its place").click(timeout=SHOWN)
        there, above = place()
        assert abs(there - home) < 3 and abs(above - line) < 3


# Where the buttons of the last answer end, those something else lies over, and where the arrow begins.
BUTTONS = """() => {
  const row = [...document.querySelectorAll(".chat-msg-actions")].at(-1)
  const arrow = document.querySelector("[data-test=jump-to-latest]")
  const all = [...row.querySelectorAll("button")].map((one) => [one, one.getBoundingClientRect()])
  const under = all.filter(([one, { x, y, width, height }]) =>
    !one.contains(document.elementFromPoint(x + width / 2, y + height / 2)))
  return {
    count: all.length,
    end: Math.max(...all.map(([, { right }]) => right)),
    under: under.map(([one]) => one.title),
    arrow: arrow && arrow.getBoundingClientRect().left,
  }
}"""


@pytest.mark.parametrize(
    "width, zoom", [(360, 1), (412, 1), (320, 1.3), (360, 1.3), (412, 1.3)]
)
def test_a_phone_reaches_each_button_of_the_last_answer(tmp_path, browser, width, zoom):
    with long_conversation(tmp_path / "home") as address:
        phone = browser.new_context(
            viewport={"width": width, "height": 780},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
        ).new_page()
        phone.goto(address)
        phone.evaluate("(zoom) => localStorage.setItem('kt-mobile-zoom', zoom)", zoom)
        phone.goto(address)
        phone.locator("[data-test=edge-figure][data-up=true]").wait_for(timeout=SHOWN)
        phone.wait_for_timeout(1000)
        # What tells the model from others is there; the stickers give way to it.
        name = phone.locator("[data-test=phone-model-chip] [data-test=model-name]")
        said = "(e) => e.dataset.short || e.textContent"
        # On the smallest one the chip is only its sign.
        if width / zoom > 260:
            assert name.evaluate(said) in ("gpt-6.2-sol", "…6.2-sol", "6.2-sol")
        else:
            assert not name.is_visible()
        phone.locator(".kt-transcript-viewport:visible").hover()
        # Up to where the last answer ends just above the bottom, with only empty room below.
        for _ in range(4):
            phone.mouse.wheel(0, -28)
            phone.wait_for_timeout(500)
            buttons = phone.evaluate(BUTTONS)
            assert buttons["count"] >= 6
            assert (buttons["under"], buttons["arrow"]) == ([], None)
        phone.mouse.wheel(0, -200)
        phone.locator("[data-test=jump-to-latest]").wait_for(timeout=SHOWN)
        phone.wait_for_timeout(400)
        buttons = phone.evaluate(BUTTONS)
        assert buttons["arrow"] >= buttons["end"]
