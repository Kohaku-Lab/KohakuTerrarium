"""E2E journey: a person leaves a long conversation, comes back, and reads its last line.

They go to another page of the session and to the Lab. Whenever the conversation is on the
page again, from its first picture on, its last line stands above the figure at the message
box; somebody who had scrolled up is where they were, without the figure. In both engines
that show KT: Chromium, and WebKit, which the desktop app has on macOS and Linux.

Needs the built page, Playwright and its browsers, as ``test_page.py``.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
SENTENCE = "Moss grows slowly on the shady side of the jar. "
ANSWER = "\n\n".join(f"Paragraph {n}. {SENTENCE * 8}" for n in range(30))

# What stands on the page after each picture: how far the last line ends above the message
# box, whether the figure is there, and where the line at the top is.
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
  const drawn = new MessageChannel()
  const frame = () => (drawn.port2.postMessage(0), requestAnimationFrame(frame))
  drawn.port1.onmessage = () => now() && seen.push(now())
  frame()
}"""


def test_the_last_line_stands_above_the_figure(tmp_path, each_browser):
    kt = Kt(tmp_path / "home", [ANSWER])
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

        size = {"width": 1280, "height": 860}
        page = each_browser.new_page(viewport=size, locale="en-US")
        page.goto(f"{server.url}/?open=session/{session}")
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

        page.locator(".kt-transcript-viewport:visible").last.hover()
        page.mouse.wheel(0, -900)
        figure.wait_for(state="detached", timeout=SHOWN)
        name, stood = at_rest()["reads"]
        for seen in away_and_back():
            assert not any(one["figure"] for one in seen)
            again, stands = seen[-1]["reads"]
            assert again == name and abs(stands - stood) <= 2
