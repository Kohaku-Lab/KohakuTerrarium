"""E2E journey: a person uses KT with the keys alone, and hears what a screen reader says.

``kt serve`` runs a team of three. Without the mouse the person goes from the first page
past the rail, looks into a dialog and out of it, opens a conversation, hears an answer
paragraph by paragraph while it is written, answers a question, and on the graph goes from node to node, connects two
and opens the conversation in one. A pane is made wider by its grip and stays so. On the
phone what lies behind a sheet is out of reach, and closing it leads back to where it was.

Needs what ``test_page.py`` needs.
"""

import random

import pytest

from tests.e2e._kt import Kt
from tests.e2e.page.test_graph_page import TEAM, WRITER
from tests.e2e.page.test_page import SCREENS
from tests.helpers.browser.ears import unheard
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

ARROWS = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]

ANSWER = [
    "One page is enough for it.",
    "The jars of the left shelf come first.",
    "Then the ones of the right shelf.",
]

# Keeps every text a screen reader is given to say, with how urgent it is.
HEAR = """() => {
  window.heard = []
  new MutationObserver((changes) => {
    for (const { target } of changes) {
      const line = target.parentElement?.closest("[data-test^=said-]") || target
      const text = line.dataset?.test?.startsWith("said-") && line.textContent
      if (text) window.heard.push([line.getAttribute("role"), text])
    }
  }).observe(document.documentElement, { childList: true, characterData: true, subtree: true })
}"""


def test_a_person_uses_kt_without_a_mouse(tmp_path, browser):
    for name, text in {
        "creature/config.yaml": WRITER,
        "team/terrarium.yaml": TEAM,
    }.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text(text, encoding="utf-8")
    kt = Kt(
        tmp_path / "home",
        [
            {
                "match": "How long",
                "response": "\n\n".join(ANSWER),
                "chunk_size": 3,
                "delay_per_chunk": 0.05,
            },
            {
                "match": "Which colour",
                "response": '[/ask]\n@@title=Red or blue?\n@@wait=true\n@@options=["Red", "Blue"]\n[ask/]',
            },
            {"response": "Blue it is."},
        ],
    )
    errors = []

    def has_focus(part):
        return page.evaluate(
            "(part) => Boolean(document.activeElement?.matches(part))", part
        )

    def comes_to(part):
        wait_until_sync(lambda: has_focus(part), what=f"the focus on {part}")

    def go_to(part, key="Tab", most=80):
        """Press the key until the focus is on what ``part`` names."""
        for _ in range(most):
            if has_focus(part):
                return
            page.keyboard.press(key)
        seen = page.evaluate("() => document.activeElement?.outerHTML.slice(0, 200)")
        raise AssertionError(f"{key} does not come to {part}; it is on {seen}")

    def hears(role, words):
        def said():
            return [text for r, text in page.evaluate("() => heard") if r == role]

        wait_until_sync(
            lambda: any(words in text for text in said()), what=f"{words!r} to be said"
        )
        return [text for text in said() if words in text]

    def on_node():
        found = "() => document.activeElement?.closest('.vue-flow__node')?.dataset.id"
        return (page.evaluate(found) or "").split(":")[-1]

    def walk_to(name):
        """Go with the arrows, wherever the nodes lie, to the one of that name."""
        steps, seen = random.Random(name), []
        for _ in range(60):
            if on_node().endswith(name):
                return
            page.keyboard.press(steps.choice(ARROWS))
            page.wait_for_timeout(50)
            seen.append(on_node())
        raise AssertionError(f"the arrows do not come to {name}, only to {set(seen)}")

    def creature(name):
        (graph,) = server.get("/api/runtime/graph")["graphs"]
        return next(c for c in graph["creatures"] if c["name"] == name)

    with kt.serve() as server:
        body = {"config_path": str(tmp_path / "team"), "pwd": str(kt.work)}
        made = server.http.post("/api/sessions/active/terrariums", json=body)
        assert made.status_code < 300, made.text
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.locator("[data-test=lab-tile-open]").wait_for(timeout=30_000)
        page.evaluate(HEAR)
        entry = page.evaluate("() => navigation.currentEntry.index")

        # A dialog takes the focus in, keeps it, and gives it back.
        go_to("[data-test=rail-new-session]")
        page.keyboard.press("Enter")
        dialog = page.get_by_role("dialog")
        dialog.wait_for()
        for _ in range(30):
            page.keyboard.press("Tab")
            assert dialog.evaluate("(one) => one.contains(document.activeElement)")
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        comes_to("[data-test=rail-new-session]")

        # The rail made wider by its grip is as wide after a reload.
        grip = page.locator("[data-test=rail-grip]")
        usual = int(grip.get_attribute("aria-valuenow"))
        go_to("[data-test=rail-grip]")
        for _ in range(2):
            page.keyboard.press("ArrowRight")
        # The browser drops a reload for the step back in its history that Escape began.
        page.wait_for_function(
            "(entry) => navigation.currentEntry.index === entry", arg=entry
        )
        page.reload()
        grip.wait_for(timeout=30_000)
        assert int(grip.get_attribute("aria-valuenow")) == usual + 32
        assert round(grip.locator("..").bounding_box()["width"]) == usual + 32
        go_to("[data-test=rail-grip]")
        page.keyboard.press("Enter")
        assert int(grip.get_attribute("aria-valuenow")) == usual
        page.locator("[data-test=lab-tile-open]").wait_for(timeout=30_000)
        page.evaluate(HEAR)

        # Past the rail to the page, a look inside the session and back, and into it.
        go_to("[data-test=skip]", "Shift+Tab")
        page.keyboard.press("Enter")
        go_to("[data-test=lab-tile-look]")
        page.keyboard.press("Enter")
        comes_to("[data-test=lab-back]")
        page.wait_for_timeout(300)
        assert has_focus("[data-test=lab-back]")
        page.keyboard.press("Escape")
        comes_to("[data-test=lab-tile-look]")
        go_to("[data-test=lab-tile-open]")
        page.keyboard.press("Enter")
        comes_to("textarea")
        page.keyboard.type("How long?")
        page.keyboard.press("Enter")
        # The first paragraph is said while the rest is still written, and each one once.
        hears("status", ANSWER[0])
        assert page.get_by_role("button", name="Stop").count()
        hears("status", ANSWER[-1])
        said = " ".join(text for _, text in page.evaluate("() => heard"))
        assert [said.count(part) for part in ANSWER] == [1] * len(ANSWER)
        assert unheard(page) == []

        chosen = page.locator("[data-test^=switch-][aria-current]")
        first = chosen.get_attribute("data-test").removeprefix("switch-")

        # A question is said at once; answered, it leaves the focus in the message.
        page.keyboard.type("Which colour?")
        page.keyboard.press("Enter")
        (asked,) = hears("alert", f"{first} asks: Red or blue?")
        assert "Red" in asked.split("?")[1] and "Blue" in asked.split("?")[1]
        go_to("[data-test=question-words]", "Shift+Tab")
        page.keyboard.type("Blue")
        page.keyboard.press("Enter")
        hears("status", "Blue it is.")
        comes_to("[data-test=v2-composer-area] textarea")

        # The row of a call opens and closes, with whatever else is in it beside that.
        row = "[data-testid=tool-toggle]"
        go_to(row, "Shift+Tab")
        for key, is_open in (("Enter", "true"), ("Space", "false")):
            page.keyboard.press(key)
            page.locator(f"{row}[aria-expanded={is_open}]").first.wait_for()
        assert unheard(page) == []
        go_to("[data-test=v2-composer-area] textarea")

        # To another creature of the team and back.
        for name in ("Ren", first):
            go_to(f"[data-test='switch-{name}']", "Shift+Tab")
            page.keyboard.press("Enter")
            page.locator(f"[data-test='switch-{name}'][aria-current]").wait_for()

        # The graph: from node to node, a line from port to port, a conversation in a node.
        go_to("[data-test=v2-tab-chat]", "F6")
        go_to("[data-test=v2-tab-graph]", "ArrowRight")
        page.keyboard.press("Enter")
        page.locator(".vue-flow__node").nth(3).wait_for(timeout=30_000)
        # A reader passes the arrows on for a toolbar in an application, not for one itself.
        go_to("[role=application] [role=toolbar].kt-graph-canvas")
        walk_to("Mika")
        go_to("[data-port=hear]")
        page.keyboard.press("Enter")
        walk_to("plan")
        page.keyboard.press("Enter")
        wait_until_sync(
            lambda: "plan" in creature("Mika")["listen_channels"],
            what="Mika to hear the channel",
        )
        # A node says what it is connected to.
        walk_to("Mika")
        told = "() => document.activeElement.getAttribute('aria-label')"
        assert "plan" in page.evaluate(told)
        assert unheard(page) == []
        walk_to("Otto")
        page.keyboard.press("Enter")
        comes_to(".kt-graph-opened textarea")
        page.keyboard.press("Escape")
        comes_to(".vue-flow__node")
        assert (
            on_node().endswith("Otto") or creature("Otto")["creature_id"] in on_node()
        )

        # The bus and the log: rows that hold buttons, and lines that say the same.
        page.get_by_role("radio", name="Bus").press("Space")
        page.get_by_role("button", name="plan", exact=True).press("Enter")
        comes_to(".kt-graph-opened textarea")
        page.keyboard.press("Escape")
        comes_to("[aria-label=plan]")
        assert unheard(page) == []
        page.locator("[data-test=v2-tab-debug]").press("Enter")
        page.get_by_role("tab", name="Logs").press("Enter")
        page.locator("[data-index]").first.wait_for(timeout=30_000)
        assert unheard(page) == []

        # The phone: a page over a sheet over the conversation, and the way back.
        page = browser.new_page(locale="en-US", **SCREENS[1][2])
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.locator("[data-test^=lab-session-graph]").first.tap(timeout=30_000)

        def reached(part):
            return page.locator(part).evaluate("(one) => !one.closest('[inert]')")

        page.locator("[data-test=touch-session-title]").tap(timeout=30_000)
        comes_to("[data-test=inside-sheet]")
        assert not reached("[data-test=touch-main]")

        def activate(part, does):
            """As a screen reader does it; what just opened takes nothing for a moment."""
            press = (
                "(all) => all.forEach((one) => one.checkVisibility() && one.click())"
            )

            def done():
                return does() or page.locator(part).evaluate_all(press)

            wait_until_sync(done, what=f"{part} to do what it does")

        files = page.locator("[data-test=files-page]")
        activate("[data-test=inside-tool-files]", files.count)
        comes_to("[data-test=files-page]")
        assert not reached("[data-test=inside-sheet]")
        back = "[data-test=files-page] [data-test=touch-back]"
        activate(back, lambda: not files.count())
        comes_to("[data-test=inside-tool-files]")
        assert reached("[data-test=inside-sheet]")
        assert not reached("[data-test=touch-main]")
        sheet = page.locator("[data-test=inside-sheet]")
        activate(
            "[data-test=inside-sheet] [data-test=sheet-close]",
            lambda: not sheet.count(),
        )
        comes_to("[data-test=touch-session-title]")
        assert reached("[data-test=touch-main]")
    assert errors == []
