"""The pages of the phone: each keeps its width, and the first one shows a few of everything.

A scroll bar that takes its place from a page, or a line that sticks out of it, gives the
page a second bar at the bottom. Rows that are meant to go sideways, code and a diff with
long lines are left out.
"""

import json

import pytest

from tests.e2e._kt import Kt
from tests.helpers.browser.site import FixtureSite
from tests.helpers.browser.ears import unheard
from tests.helpers.browser.message_box import has_two_rows
from tests.helpers.managers.gem_life import call

pytestmark = pytest.mark.timeout(300)

SHOWN = 30_000

LINE = "a line of the plan that is longer than any phone is wide " * 3
PLAN = "\n".join(f"{number}. {LINE}" for number in range(60))
JARS = "\n".join(f"{number}. Jar {number} is full." for number in range(60))
TAGS = "creatures plugins tools skills chat-bot llm-backend external-creature".split()
SAVED = [f"Letter {number}" for number in range(7)]

SCREENS = {
    "finger": {"has_touch": True, "is_mobile": True},
    "narrow window": {},
}

# What takes width from a page, or gives it a bar at the bottom that nobody asked for.
STICKS_OUT = """(finger) => {
  const found = []
  const scrolls = (how) => how === "auto" || how === "scroll"
  if (document.scrollingElement.scrollWidth > innerWidth) found.push("the whole page")
  for (const one of document.querySelectorAll("*")) {
    if (!one.clientWidth || !one.checkVisibility()) continue
    const style = getComputedStyle(one)
    if (!scrolls(style.overflowX) && !scrolls(style.overflowY)) continue
    const name = `${one.closest("[data-test]")?.dataset.test} ${one.className}`
    const lines = parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth)
    if (finger && one.offsetWidth - one.clientWidth - lines >= 1) found.push(`bar: ${name}`)
    // The area around a small button may reach over an edge that hides it.
    const spare = scrolls(style.overflowX) ? 0 : 14
    const meant = one.matches("pre, .scrollbar-none, .kt-diff-page--long")
    if (!meant && one.scrollWidth > one.clientWidth + spare) found.push(`sideways: ${name}`)
  }
  return found
}"""

# Whether a low conversation shows its end. The figure below it takes two thirds at most.
SHOWS_END = """(low) => {
  const list = document.querySelector("[data-test=touch-main] .kt-conversation-list")
  const rows = [...list.children].map((row) => row.getBoundingClientRect())
  const end = Math.max(...rows.filter((row) => row.height).map((row) => row.bottom))
  const shown = list.closest(".kt-transcript-viewport").getBoundingClientRect()
  return shown.bottom < low && end <= shown.bottom && shown.bottom - end < shown.height * 2 / 3
}"""

# Whether a message of the user with these words stands in view.
IN_VIEW = """(words) => {
  const view = document.querySelector("[data-test=touch-main] .kt-transcript-viewport")
  const { top, bottom } = view.getBoundingClientRect()
  return [...view.querySelectorAll(".kt-conversation-list > *")].some((row) => {
    const at = row.getBoundingClientRect()
    return row.innerText.includes(words) && at.top < bottom && at.bottom > top
  })
}"""

# The Enter that takes a Chinese word, as Safari sends it once the word stands in the field.
TAKES_WORD = """(field) => field.dispatchEvent(new KeyboardEvent("keydown", {
  key: "Enter", keyCode: 229, bubbles: true, cancelable: true
}))"""

# The icons a home screen may take, each with the size it says and the one it has.
HOME_ICONS = """async () => {
  const link = (rel) => document.querySelector(`link[rel=${rel}]`)
  const manifest = await (await fetch(link("manifest").href)).json()
  const touch = link("apple-touch-icon")
  const icons = [...manifest.icons, { src: touch.href, sizes: touch.sizes.value }]
  return Promise.all(icons.map(async ({ src, sizes }) => {
    const { width, height } = await createImageBitmap(await (await fetch(src)).blob())
    return [sizes, `${width}x${height}`]
  }))
}"""

# Each page of the app: the place that a link names, and what shows that it stands.
PLACES = {
    "history": "history-headline",
    "pearls": "pearl-kind-code",
    "library": "library-tag-plugins",
    "studio": "studio-overview",
    "settings": "settings-host",
    "settings/appearance": "overlays-settings",
    "settings/models": "model-list",
    "settings/modules": "module-settings",
    "settings/remote": "remote-switch",
}
# Inside a conversation: what is tapped on the sheet of all that is in it, and the same.
INSIDE = {
    "the sheet": ([], "inside-stop"),
    "files": (["inside-tool-files"], "file-plan.md"),
    "a diff": (["inside-tool-files", "file-plan.md"], "unified-diff"),
    "search": (["inside-tool-search"], "search-mode-fts"),
    "plugins": (["inside-tool-plugins"], "v2-widget-plugins"),
    "usage": (["inside-tool-usage"], "v2-widget-usage"),
    "a new drive": (["inside-tile-drives", "drive-new"], "drive-kind-goal"),
    "a new channel": (["inside-add-channel"], "add-submit"),
    "a new creature": (["inside-add-creature", "add-wiring-toggle"], "add-new-channel"),
}


# The controls of the bar at the bottom that are not whole on the screen.
CUT_OFF = """() => [...document.querySelectorAll("[data-test=touch-nav] button")]
  .filter((one) => {
    const { top, left, right, bottom } = one.getBoundingClientRect()
    return top < 0 || left < 0 || right > innerWidth + 1 || bottom > innerHeight + 1
  })
  .map((one) => one.dataset.test)"""
HAS_NO_GROUND = "(one) => getComputedStyle(one).backgroundColor === 'rgba(0, 0, 0, 0)'"
# Whether the lines of the conversation have at least this share of the screen.
HAS_ROOM = """(share) => {
  const views = [...document.querySelectorAll(".kt-transcript-viewport")]
  const seen = views.find((one) => one.offsetWidth)
  return seen?.getBoundingClientRect().height >= innerHeight * share
}"""
# A window that gets lower has a keyboard in it, as only on a phone.
ON_ANDROID = (
    "Object.defineProperty(navigator, 'platform', { get: () => 'Linux armv8l' })"
)
ZOOM = "document.documentElement.currentCSSZoom"
LEAVES_AT_ONCE = """() => {
  document.querySelector("[data-test=touch-nav-catalog]").click()
  location.reload()
}"""


def test_the_pages_of_the_phone(tmp_path, browser):
    script = [
        {
            "match": "Write the plan",
            "response": f"[/write]\n@@path=plan.md\n{PLAN}\n[write/]",
        },
        {"match": "Count the jars", "response": JARS},
        {"match": "Which jar", "response": call("ask", title="Which?", wait="true")},
        {"response": "It is done."},
    ]
    kt = Kt(tmp_path / "home", script)
    creature = tmp_path / "writer"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: writer\nsystem_prompt: You write.\ntool_format: bracket\n"
        "tools: [{name: write, type: builtin}, {name: ask}]\n"
    )
    package = {"name": "many-tags", "tags": TAGS, "versions": [{"tag": "v1.0.0"}]}
    market = FixtureSite(tmp_path)
    market.file("/market", json.dumps({"packages": [package]}).encode(), "text/yaml")
    kt.env["KT_MARKETPLACE_SOURCES"] = market.url("/market")

    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "free"})

        def talk(title: str, words: str) -> str:
            folder = tmp_path / "projects" / title
            folder.mkdir(parents=True)
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(folder), "name": title},
            )
            session, one = made["session_id"], made["creatures"][0]["creature_id"]
            server.post(
                f"/api/sessions/{session}/creatures/{one}/input",
                {"content": words, "event_id": f"{one}-1"},
            )
            return session

        for title in SAVED:
            server.post(f"/api/sessions/active/{talk(title, title)}/end", {})
        talk("Plan", "Write the plan")

        for screen, kind in SCREENS.items():
            context = browser.new_context(
                viewport={"width": 360, "height": 740}, locale="de-DE", **kind
            )
            page = context.new_page()
            page.clock.install()
            errors, wrong = [], {}
            page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))

            def part(name: str, page=page):
                return page.locator(f'[data-test="{name}"]:visible').first

            def tap(name: str, part=part):
                part(name).wait_for(timeout=SHOWN)
                part(name).click()

            def look(name: str, mark: str, page=page, part=part, wrong=wrong):
                part(mark).wait_for(timeout=SHOWN)
                if found := page.evaluate(STICKS_OUT, screen == "finger"):
                    wrong[name] = found
                if found := unheard(page):
                    wrong[f"{name}, heard"] = found

            # The first page: a few projects, then a few conversations, each with the way to all.
            page.goto(server.url)
            look("the first page", "lab-all")
            rows = page.locator("div[data-test^=lab-saved-]:visible")
            assert rows.count() == 5
            projects = page.locator("[data-test=lab-project-name]:visible")
            assert projects.all_inner_texts() == ["Plan", *SAVED[:-4:-1]]
            order = [
                *[part("lab-graph"), projects.first, projects.last],
                *[part("lab-projects"), rows.first, rows.last],
            ]
            tops = [one.bounding_box()["y"] for one in [*order, part("lab-all")]]
            assert tops == sorted(tops)
            tap("lab-new")
            look("a new session", "new-who-writer")
            page.go_back()
            part("new-session-sheet").wait_for(state="detached", timeout=SHOWN)
            # A project leads to its own conversations, and its button to a new one in its folder.
            page.get_by_text(SAVED[-1], exact=True).first.click()
            headlines = page.locator("[data-test=history-headline]:visible")
            headlines.first.wait_for(timeout=SHOWN)
            assert headlines.all_inner_texts() == [SAVED[-1]]
            page.go_back()
            tap("lab-project-new")
            chosen = page.locator("[data-test^=new-where][aria-pressed=true]:visible")
            chosen.first.wait_for(timeout=SHOWN)
            assert chosen.all_inner_texts() == ["Plan"]
            page.goto(server.url)
            tap("lab-all")
            page.get_by_text(SAVED[0]).first.wait_for(timeout=SHOWN)

            for place, mark in PLACES.items():
                page.goto(f"{server.url}/?open={place}")
                look(place, mark)

            for name, (steps, mark) in INSIDE.items():
                page.goto(f"{server.url}/?open=history")
                for step in [
                    "touch-nav-dashboard",
                    "lab-headline",
                    "touch-session-title",
                    *steps,
                ]:
                    tap(step)
                look(name, mark)

            # The key that takes a word of an input method does nothing else in the page.
            channel = part("add-new-channel")
            channel.fill("tea")
            channel.evaluate(TAKES_WORD)
            assert channel.input_value() == "tea"
            channel.press("Enter")
            assert channel.input_value() == ""

            if screen == "finger":
                # Without a network the page says so soon; what is written waits for it.
                page.goto(f"{server.url}/?open=history")
                tap("touch-nav-dashboard")
                tap("lab-headline")
                words = page.locator("[data-test=touch-main] textarea")
                send = page.locator(".kt-chat-composer__primary:visible").last
                words.wait_for(timeout=SHOWN)
                page.wait_for_function(IN_VIEW, arg="It is done.", timeout=SHOWN)
                has_two_rows(page)
                # Its two folders open over it, and Back closes one and leaves the chat open.
                for folder, field in (
                    ("attach-folder", "attach-file"),
                    ("chat-folder", "folder-context"),
                ):
                    tap(folder)
                    look(folder, field)
                    page.go_back()
                    part(field).wait_for(state="detached", timeout=SHOWN)
                    assert words.is_visible()
                context.set_offline(True)
                page.clock.fast_forward(2_000)
                part("server-silent").wait_for(timeout=SHOWN)
                words.fill("Count the jars")
                send.click()
                part("queue-awaits-link").wait_for(timeout=SHOWN)
                has_two_rows(page)
                context.set_offline(False)
                part("server-silent").wait_for(state="detached", timeout=SHOWN)
                page.clock.fast_forward(2_000)
                page.wait_for_function(IN_VIEW, arg="Jar 59 is full", timeout=SHOWN)
                gone = f"(words) => !({IN_VIEW})(words)"
                page.wait_for_function(gone, arg="Write the plan", timeout=SHOWN)

                # What the search of the session finds is shown where it was said.
                tap("touch-session-title")
                tap("inside-tool-search")
                field = page.locator("[data-test=v2-widget-search] input")
                field.fill("Write the plan")
                field.press("Enter")
                hit = page.locator("[data-test=search-hit]", has_text="Write the plan")
                hit.first.wait_for(timeout=SHOWN)
                hit.first.click()
                page.wait_for_function(IN_VIEW, arg="Write the plan", timeout=SHOWN)

            assert (screen, wrong, errors) == (screen, {}, [])
            context.close()

        # A tablet on its side: the end of the conversation stays in view above the keyboard.
        context = browser.new_context(
            viewport={"width": 1270, "height": 627}, has_touch=True, is_mobile=True
        )
        page = context.new_page()
        page.goto(server.url)
        icons = page.evaluate(HOME_ICONS)
        assert len(icons) == 5 and all(said == real for said, real in icons), icons
        page.locator("[data-test=lab-headline]:visible").first.click()
        page.locator("[data-test=edge-figure][data-up=true]").wait_for(timeout=SHOWN)
        page.locator("[data-test=touch-main] textarea").tap()
        page.set_viewport_size({"width": 1270, "height": 307})
        page.wait_for_function(SHOWS_END, arg=307, timeout=SHOWN)
        page.set_viewport_size({"width": 1270, "height": 627})
        page.locator("[data-test=edge-figure][data-up=true]").wait_for(timeout=SHOWN)
        # The conversations of a project come beside the one that is open.
        page.get_by_text(SAVED[-1], exact=True).first.click()
        headlines = page.locator("[data-test=touch-list] [data-test=history-headline]")
        headlines.first.wait_for(timeout=SHOWN)
        assert headlines.all_inner_texts() == [SAVED[-1]]
        assert page.locator("[data-test=touch-main] textarea").is_visible()
        # A page that is left at once is the one that is there again.
        page.evaluate(LEAVES_AT_ONCE)
        page.locator("[data-test=touch-nav-catalog][aria-current=page]").wait_for(
            timeout=SHOWN
        )
        # A tap on a model opens it, and never the buttons a mouse finds on its row. The
        # models come once nothing more comes above them.
        row, too_early = page.locator("[data-model-row]"), []

        def still_to_come(route):
            too_early.append(row.count())
            route.continue_()

        for above in ("pictures", "compact-idle"):
            page.route(f"**/api/settings/{above}", still_to_come)
        page.goto(f"{server.url}/?open=settings/models")
        row.first.wait_for(timeout=SHOWN)
        assert len(too_early) >= 2 and not any(too_early), too_early
        assert not page.locator("[data-row-default]:visible").count()
        page.locator("[data-model-row]").first.tap()
        page.locator("[data-models-scroll]").wait_for(state="hidden", timeout=SHOWN)
        assert not page.locator("[data-models-back]").count()
        # What waits for the user is counted above its rows.
        jars = talk("Jars", "Which jar")
        page.goto(server.url)
        page.locator("[data-test^=waiting-row-]:visible").wait_for(timeout=SHOWN)
        heading = page.locator("[data-test=lab-touch] h2").first
        assert heading.locator("span").inner_text() == "1"
        context.close()

        # A page the user made larger ends where the screen ends, and can be made smaller again.
        for zoom in (1.5, 2):
            context = browser.new_context(
                viewport={"width": 390, "height": 800},
                locale="de-DE",
                **SCREENS["finger"],
            )
            context.add_init_script(ON_ANDROID)
            page = context.new_page()
            page.goto(server.url)
            page.evaluate(
                "(zoom) => localStorage.setItem('kt-mobile-zoom', zoom)", zoom
            )
            page.goto(f"{server.url}/?open=history")
            page.locator("[data-test=history-headline]:visible").first.wait_for(
                timeout=SHOWN
            )
            assert page.evaluate(ZOOM) == zoom
            assert page.evaluate(CUT_OFF) == []
            page.locator("[data-test=touch-nav-settings]").tap()
            page.locator("[data-test=settings-host]:visible").wait_for(timeout=SHOWN)
            # Above a keyboard the conversation keeps its part of what is left.
            page.goto(f"{server.url}/?open=session/{jars}")
            # With large letters and a question that waits the box has its two rows as well.
            page.locator("[data-test=chat-folder].is-asking:visible").wait_for(
                timeout=SHOWN
            )
            has_two_rows(page)
            page.locator("[data-test=v2-composer-area] textarea").tap()
            page.set_viewport_size({"width": 390, "height": 500})
            page.wait_for_function(HAS_ROOM, arg=0.45, timeout=SHOWN)
            page.goto(f"{server.url}/?open=settings/appearance")
            usual = page.locator("[data-place=display] button:has(.i-carbon-reset)")
            usual.wait_for(timeout=SHOWN)
            assert not page.evaluate(STICKS_OUT, False)
            usual.tap()
            page.wait_for_function(f"{ZOOM} === 1", timeout=SHOWN)
            context.close()

        # In a Gems, Back leads from its list and its settings to the talk, like the arrow.
        server.post("/api/gems", {"name": "Ruby", "creature": str(creature)})
        context = browser.new_context(
            viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True
        )
        page = context.new_page()
        page.goto(server.url)

        def gem(name):
            return page.locator(f"[data-test={name}]:visible").first

        gem("gem-row-ruby").tap(timeout=SHOWN)
        words = page.locator("[data-test=gem-page] textarea:visible").first
        for way, place in (("list", "gem-work"), ("settings", "gem-settings")):
            words.wait_for(timeout=SHOWN)
            gem(f"gem-view-{way}").tap()
            gem(place).wait_for(timeout=SHOWN)
            # No finger is as quick as this, before the browser knows of the new place.
            page.wait_for_function("history.state?.ktDepth === 2", timeout=SHOWN)
            page.go_back()
            gem(place).wait_for(state="hidden", timeout=SHOWN)
            # What the finger pressed is as before, though the browser takes it for hovered.
            pressed = gem(f"gem-view-{way}").element_handle()
            assert pressed.evaluate("(one) => one.matches(':hover')")
            page.wait_for_function(HAS_NO_GROUND, arg=pressed, timeout=SHOWN)
        words.wait_for(timeout=SHOWN)
        page.go_back()
        gem("gem-page").wait_for(state="hidden", timeout=SHOWN)
        context.close()
    market.close()
