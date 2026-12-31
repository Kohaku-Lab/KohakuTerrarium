"""E2E journey: a person looks at every page of a new KT and sees no plain fault.

``kt serve`` runs with the settings of a first day. In a real Chromium the
person opens the pages of the menu, the window of a new session and every
settings page, in a narrow window with the larger text in German and on a
phone, once in a Chrome that darkens pages by itself. ``_plain_faults.js`` says what is wrong with each: words or signs on
each other, tiny words, things out of the window. The graph is left out. No settings
page moves when its scroll bar comes.

Then they open a session: the tab they are on has one colour with what lies
under it, however wide the column at the left is, and in no width of the window
does the bar change by itself or cut the name.

At a computer they choose the layout of a tablet in the settings: the list stays beside what
is open, a mouse and the keys reach all of it, also after the page is loaded again. On a phone
the same choice is one column until the phone is turned.

On a tablet they choose the layout of the desktop: in the sidebar, the lab, the tabs,
the menus and the rows of the tools there is nothing too small for a finger, and what
a mouse gets by a right-click has a button.

Needs what ``test_page.py`` needs.
"""

import io
import time
from pathlib import Path

import pytest
from PIL import Image

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

FAULTS = Path(__file__).with_name("_plain_faults.js").read_text(encoding="utf-8")
SHOWN = 30_000

SETTINGS = [
    "appearance",
    "notifications",
    "voice",
    "startup",
    "remote",
    "providers",
    "models",
    "mcp",
    "modules",
    "runtime",
    "computer",
    "account",
    "sites",
    "software",
    "setup",
    "storage",
    "audit",
]
# What stands still before it is measured: nothing loads and nothing moves.
SETTLED = """() => document.querySelector("#app > *:not(.boot)")
  && !document.querySelector(".el-loading-mask, .i-carbon-circle-dash")
  && document.getAnimations().every((a) => a.playState !== "running" || a.effect.getTiming().iterations === Infinity)"""


# How much narrower the part of a settings page that scrolls gets when its scroll bar comes.
SHIFT = """() => {
  const beside = document.querySelector("[data-settings-layout]").lastElementChild
  const scrolls = (el) => el.offsetParent && getComputedStyle(el).overflowY === "auto"
  const part = [beside, ...beside.querySelectorAll("*")].find(scrolls)
  if (!part) return "nothing scrolls"
  for (const child of part.children) child.style.display = "none"
  const short = part.clientWidth
  part.append(Object.assign(document.createElement("div"), { style: "height: 5000px" }))
  return part.scrollHeight > part.clientHeight ? short - part.clientWidth : "nothing scrolls"
}"""


def _look(page, name: str, found: dict) -> None:
    page.wait_for_load_state("networkidle", timeout=SHOWN)
    page.wait_for_function(SETTLED, timeout=SHOWN)
    if faults := page.evaluate(FAULTS):
        found[name] = faults


def _reader(browser, server, width: int, phone: bool):
    context = browser.new_context(
        viewport={"width": width, "height": 800},
        color_scheme="dark",
        reduced_motion="reduce",
        has_touch=phone,
        is_mobile=phone,
    )
    context.add_init_script(
        "localStorage.setItem('kt-reading-size', 'larger');"
        "localStorage.setItem('kt-locale', 'de')"
    )
    page = context.new_page()
    page.set_default_timeout(SHOWN)
    page.goto(server.url)
    return page


def _white_in(page, sign: str) -> bool:
    """Whether ``sign`` is drawn in white, though Chrome darkens the pages it is shown."""
    chrome = page.context.new_cdp_session(page)
    chrome.send("Emulation.setAutoDarkModeOverride", {"enabled": True})
    page.wait_for_timeout(300)
    shot = Image.open(io.BytesIO(page.locator(sign).screenshot())).convert("RGB")
    chrome.send("Emulation.setAutoDarkModeOverride", {"enabled": False})
    return max(map(min, zip(*[iter(shot.tobytes())] * 3))) > 200


def test_no_page_shows_a_plain_fault(tmp_path, browser):
    found: dict[str, list[str]] = {}
    with Kt(tmp_path, [{"response": "Yes."}]).serve() as server:
        for width, phone in ((1024, False), (390, True)):
            page = _reader(browser, server, width, phone)
            at = "phone" if phone else "narrow window"
            nav = "touch-nav" if phone else "rail-nav"
            page.locator(f"[data-test^={nav}-]").first.wait_for()
            for item in page.locator(f"[data-test^={nav}-]").all():
                item.click()
                _look(page, f"{item.get_attribute('data-test')}, {at}", found)
            if not phone:
                sign = "[data-test=rail-new-session] [class*=i-carbon]"
                if not _white_in(page, sign):
                    found["a white sign where Chrome darkens pages"] = [sign]
                page.locator("[data-test=rail-new-session]").click()
                page.locator("[role=dialog]").first.wait_for()
                _look(page, f"new session, {at}", found)
            for name in SETTINGS:
                page.goto(f"{server.url}/?open=settings/{name}")
                _look(page, f"settings {name}, {at}", found)
                if not phone and (shift := page.evaluate(SHIFT)):
                    found[f"scroll bar of settings {name}, {at}"] = [str(shift)]
            page.context.close()
    assert found == {}


HEADER = "[data-test=session-v2] header:has([data-test^=v2-tab-])"
# How often the bar folds or unfolds its tabs within ten frames, and what of the name is cut off.
BAR = """(header) => new Promise((done) => {
  const bar = document.querySelector(header)
  const name = bar.querySelector(".truncate")
  const nav = bar.querySelector("nav")
  let [turns, frames, last] = [0, 0, nav.offsetWidth]
  const look = () => {
    if (nav.offsetWidth !== last) turns += 1
    last = nav.offsetWidth
    if (++frames < 10) requestAnimationFrame(look)
    else done([turns, Math.max(0, name.scrollWidth - name.clientWidth)])
  }
  requestAnimationFrame(look)
})"""


# How wide an element is at once after it got 32 px more.
GROWN = """() => {
  const one = document.body.appendChild(document.createElement("span"))
  one.style.cssText = "position: absolute; padding: 0"
  const before = one.offsetWidth
  one.style.padding = "0 16px"
  const grown = one.offsetWidth - before
  one.remove()
  return grown
}"""


def _seam(page) -> list[tuple]:
    """The colours above and below the foot of the active tab, where they differ."""
    tab = page.locator(f"{HEADER} [role=tab][aria-selected=true]")
    box = tab.bounding_box()
    shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    foot = round(box["y"] + box["height"])
    left, right = round(box["x"]), round(box["x"] + box["width"])
    pairs = [
        (shot.getpixel((x, foot - 2)), shot.getpixel((x, foot + 2)))
        for x in (left + 4, (left + right) // 2, right - 4)
    ]
    return [pair for pair in pairs if pair[0] != pair[1]]


def test_the_bar_of_a_session_is_one_with_its_page_and_stands_still(tmp_path, browser):
    with Kt(tmp_path, [{"response": "Yes."}]).serve() as server:
        creature = tmp_path / "clerk"
        creature.mkdir()
        (creature / "config.yaml").write_text(
            "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
        )
        server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(tmp_path)},
        )
        page = browser.new_page(color_scheme="dark", reduced_motion="reduce")
        page.set_default_timeout(SHOWN)
        page.goto(server.url)
        page.get_by_role("button", name="Running", exact=True).click()
        page.locator("[draggable]", has_text="clerk").click()
        bar = page.locator(HEADER)
        bar.wait_for()
        assert page.evaluate(GROWN) == 32, "with less motion a change is there at once"

        seams = {}
        for column in (180, 320, 520):
            page.evaluate(
                "(w) => ['members', 'ws.files'].forEach((c) =>"
                " localStorage.setItem(`kt.v2.${c}${c === 'members' ? '.w' : 'W'}idth`, w))",
                str(column),
            )
            page.reload()
            for tab in ("chat", "status", "workspace", "debug", "settings"):
                bar.locator(f"[data-test=v2-tab-{tab}]").click()
                bar.locator(f"[data-test=v2-tab-{tab}][aria-selected=true]").wait_for()
                page.wait_for_function(SETTLED)
                if seam := _seam(page):
                    seams[f"{tab}, column of {column}"] = seam
        assert seams == {}

        restless = {}
        for tab in ("chat", "status"):
            bar.locator(f"[data-test=v2-tab-{tab}]").click()
            for width in range(900, 1300, 16):
                page.set_viewport_size({"width": width, "height": 800})
                # It may fold once, for the new width.
                turns, cut = page.evaluate(BAR, HEADER)
                if turns > 1 or cut:
                    restless[f"{tab}, window of {width}"] = turns, cut
        assert restless == {}


# The controls of a part of the page that a finger cannot hit 21 px from their middle.
TOO_SMALL = """(part) => {
  const wide = document.documentElement.clientWidth
  const small = []
  for (const one of document.querySelectorAll(`${part} :is(button, [role=button], [role=tab], [role=menuitem])`)) {
    // The whole row opens a project, not only its name.
    if (one.closest(".vue-flow, [data-test=project-name]") || !one.checkVisibility({ visibilityProperty: true })) continue
    // A button that lies over a row lets the pointer through to it.
    const target = one.matches(".kt-row-button") ? one.parentElement : one
    target.scrollIntoView({ block: "center", behavior: "instant" })
    const box = target.getBoundingClientRect()
    const [x, y] = [box.x + box.width / 2, box.y + box.height / 2]
    const hits = (dx, dy) => target.contains(document.elementFromPoint(x + dx, y + dy))
    if (!hits(0, 0) || x < 21 || x > wide - 21 || y > innerHeight - 21) continue
    if (![[-21, 0], [21, 0], [0, -21], [0, 21]].every((way) => hits(...way)))
      small.push(one.dataset.test || one.title || one.innerText || one.className)
    else if (getComputedStyle(one).opacity === "0") small.push(`unseen: ${one.title}`)
  }
  return small
}"""


def test_the_layout_of_a_tablet_can_be_chosen_everywhere(tmp_path, browser):
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    with Kt(tmp_path, [{"response": "I am here."}]).serve() as server:
        started = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(creature)},
        )
        row = f"[data-test=lab-session-{started['session_id']}]"
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        page = context.new_page()
        page.set_default_timeout(SHOWN)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/appearance")
        layout = page.locator("[data-test=settings-layout]")
        layout.get_by_role("button", name="Tablet").click()

        # The settings stay open, the list of sessions stands beside them.
        listed = page.locator("[data-test=touch-list]")
        listed.wait_for()
        page.locator("[data-test=touch-nav-dashboard]").click()
        page.locator(row).click()
        page.locator("textarea:visible").fill("Hello")
        page.keyboard.press("Enter")
        page.get_by_text("I am here.").first.wait_for()

        # Under the mouse the open row stays one surface, from edge to edge.
        def edges():
            box = page.locator(f"div:has(> {row})").bounding_box()
            return [
                page.screenshot(
                    clip={"x": x, "y": box["y"] + 8, "width": 1, "height": 1}
                )
                for x in (box["x"] + 4, box["x"] + box["width"] - 4)
            ]

        page.mouse.move(1000, 300)
        left, right = edges()
        assert left == right
        for part in (row, f"{row} + [data-test=lab-session-more]"):
            page.locator(part).hover()
            over_left, over_right = edges()
            assert over_left == over_right != left
        page.locator(row).click(button="right")
        page.locator("[role=dialog]").wait_for()
        page.keyboard.press("Escape")
        page.locator("[role=dialog]").wait_for(state="detached")

        grip = page.locator("[data-test=touch-list-grip]")
        before = listed.bounding_box()["width"]
        grip.focus()
        for _ in range(3):
            page.keyboard.press("ArrowRight")
        wider = listed.bounding_box()["width"]
        assert wider > before
        page.keyboard.press("Control+k")
        page.keyboard.type("Open Terminal")
        page.get_by_text("Open Terminal").last.wait_for()
        page.keyboard.press("Escape")
        page.locator("[data-test=palette-input]").wait_for(state="hidden")

        # The window that closed takes its step out of the history first.
        page.wait_for_timeout(300)
        page.reload()
        listed.wait_for()
        assert listed.bounding_box()["width"] == wider
        assert not page.locator(".kt-macro-shell").count()
        context.close()

        phone = browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
        )
        page = phone.new_page()
        page.set_default_timeout(SHOWN)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/appearance")
        layout = page.locator("[data-test=settings-layout]")
        usual = layout.inner_text()
        layout.get_by_role("button", name="Tablet").tap()
        page.wait_for_function(
            "(was) => document.querySelector('[data-test=settings-layout]').innerText !== was",
            arg=usual,
        )
        assert not page.locator("[data-test=touch-list]").count()
        page.set_viewport_size({"width": 844, "height": 390})
        page.locator("[data-test=touch-list]").wait_for()
        assert layout.inner_text() == usual
        page.locator("[data-test=phone-layout-return-icon]").tap()
        page.locator("[data-test=touch-list]").wait_for(state="detached")
        phone.close()
    assert errors == []


def test_enter_does_what_its_keyboard_and_the_settings_say(tmp_path, browser):
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    answers = [{"response": f"Answer number {n}."} for n in range(1, 6)]
    with Kt(tmp_path, answers).serve() as server:
        started = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(creature)},
        )
        context = browser.new_context(
            viewport={"width": 1100, "height": 720},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
        )
        page = context.new_page()
        page.set_default_timeout(SHOWN)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        words = page.locator("textarea:visible")

        def write(text: str, held: int) -> None:
            for letter in text:
                page.keyboard.press(letter, delay=held)

        keys = context.new_cdp_session(page)

        def tap_on_screen(key: str, code: str, text: str) -> None:
            """A key that is down and up in one moment, however busy the computer is."""
            at = {"key": key, "code": code, "timestamp": time.time()}
            keys.send("Input.dispatchKeyEvent", {"type": "keyDown", "text": text, **at})
            keys.send("Input.dispatchKeyEvent", {"type": "keyUp", **at})

        # The layout for a finger, with a real keyboard: its keys stay down for a moment.
        page.goto(f"{server.url}/?open=session/{started['session_id']}")
        page.locator("[data-test=touch-list]").wait_for()
        words.tap()
        write("ab", 60)
        page.keyboard.press("Shift+Enter", delay=60)
        write("c", 60)
        assert words.input_value() == "ab\nc"
        page.keyboard.press("Enter", delay=60)
        page.get_by_text("Answer number 1.").first.wait_for()
        assert words.input_value() == ""

        # Keys that are down and up at once are those of a keyboard on the screen.
        for letter in "de":
            tap_on_screen(letter, f"Key{letter.upper()}", letter)
        tap_on_screen("Enter", "Enter", "\r")
        tap_on_screen("f", "KeyF", "f")
        assert words.input_value() == "de\nf"
        page.keyboard.press("Control+Enter")
        page.get_by_text("Answer number 2.").first.wait_for()
        assert words.input_value() == ""

        page.goto(f"{server.url}/?open=settings/appearance")
        enter = page.locator("[data-test=settings-enter]")
        enter.get_by_role("button", name="New line").tap()
        page.goto(f"{server.url}/?open=session/{started['session_id']}")
        page.get_by_text("Answer number 2.").first.wait_for()
        words.tap()
        write("g", 60)
        page.keyboard.press("Enter", delay=60)
        write("h", 60)
        assert words.input_value() == "g\nh"
        page.keyboard.press("Control+Enter", delay=60)
        page.get_by_text("Answer number 3.").first.wait_for()
        assert not page.get_by_text("Answer number 4.").count()
        context.close()
    assert errors == []


def test_the_desktop_layout_is_made_for_a_finger_too(tmp_path, browser):
    script = [
        {"match": "Read it", "response": "[/read]\n@@path=config.yaml\n[read/]"},
        {"response": "I read it."},
    ]
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\ntool_format: bracket\n"
        "tools:\n  - { name: read, type: builtin }\n",
        encoding="utf-8",
    )
    small = {}
    with Kt(tmp_path, script).serve() as server:
        for ends in (True, False):
            started = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(creature)},
            )
            session, one = started["session_id"], started["creatures"][0]["creature_id"]
            server.post(
                f"/api/sessions/{session}/creatures/{one}/input",
                {"content": "Read it", "event_id": session},
            )

            def is_done() -> bool:
                (row,) = server.get(f"/api/sessions/active/{session}")["creatures"]
                return (row["turn"] or {}).get("state") == "completed"

            wait_until_sync(is_done, what="the creature to read it", timeout=30)
            if ends:
                server.post(f"/api/sessions/active/{session}/end", {})

        context = browser.new_context(
            viewport={"width": 1180, "height": 820},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
            reduced_motion="reduce",
        )
        context.add_init_script(
            "localStorage.setItem('kt.density.override', 'desktop')"
        )
        page = context.new_page()
        page.set_default_timeout(SHOWN)

        page.goto(server.url)
        # The bar that lies over the edge for a moment after scrolling takes no finger.
        page.add_style_tag(content="* { scrollbar-width: none }")

        def look(name: str, *parts: str) -> None:
            page.wait_for_function(SETTLED)
            for part in parts:
                assert page.locator(part).count(), part
                if found := page.evaluate(TOO_SMALL, part):
                    small[f"{name}, {part}"] = found

        page.locator("[data-test=rail-nav-lab]").tap()
        page.locator("[data-test=lab-tile-open]").wait_for()
        page.locator("[data-test=project-name]").tap()
        page.locator("[data-test=rested-session-more]").wait_for()
        look("lab", "[data-test=lab]", "[data-test=rail-projects]")

        # A session that rests tells what can be done with it without a right-click.
        page.locator("[data-test=rested-session-more]").tap()
        page.locator("[data-test=session-menu]").wait_for()
        look("rested session", "[data-test=session-menu]")
        page.keyboard.press("Escape")

        page.locator("[data-test=lab-tile-open]").tap()
        call = page.locator("[data-calls]").first
        call.wait_for()
        look("conversation", "[data-calls]", "[data-tab-strip]", HEADER)

        # Held, a tab opens its menu, and lifting the finger does nothing more.
        tab = page.locator("[data-tab-id^=attach]").first
        box = tab.bounding_box()
        spot = {"x": box["x"] + 30, "y": box["y"] + 20}
        finger = context.new_cdp_session(page)
        press = {"type": "touchStart", "touchPoints": [spot]}
        finger.send("Input.dispatchTouchEvent", press)
        page.locator("[role=menu]").wait_for()
        finger.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        look("held tab", "[role=menu]")
        context.close()
    assert small == {}
