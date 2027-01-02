"""E2E journey: a person uses KT in the browser, against a real server.

``kt serve`` runs as its own process on a new home; the only seam is the model
(``KT_TEST_LLM_SCRIPT``). In a real Chromium the person starts a session, gets
an answer about a picture, allows one change to a file and denies another,
loads the page again, types while the connection ends, and goes on after the
server was killed and started once more. Every message arrives, and once; one
typed into a page that closes while it still connects waits there to be sent.
A window opened over the conversation moves none of its lines, until it is pinned.
The creature at the edge answers the pointer and leaves the page under it as it is.
A message that was sent, and one that waits, is changed and given pictures and files.
What the creature wrote is kept as a pearl and found on the page of the pearls, by a click
in the sidebar, the bar of a phone, or an older link.
The size of the text of single places stays as they set it.
While the model does not answer, the page says when it is asked again, and leads to
where the turn broke off.
A tab in the background goes over to the session its own was joined to. An answer
in their channel says whom it answers, there and in the chat of who hears it, and
the creature itself reads that name as its own. They download stickers there and send
one, and another one beside what they are writing to a creature. They find the session
again by words of it.

Needs the built page (``npm run build``), Playwright and a Chromium; skips
without them, and fails instead under ``KT_TEST_REQUIRE_BROWSER=1``.
"""

import contextlib
import base64
import io
import json
import re
import zlib

import pytest
from PIL import Image

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.wording.answered import part_of_quote, quote_of
from tests.e2e._kt import Kt
from tests.helpers.browser.site import FixtureSite
from tests.helpers.packages.git_tree import Tree
from tests.helpers.packages.stickers import packed
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
# Long before the server looks for changed lists by itself, on a slow machine too.
SOON = 10_000


# The open chats of the page, and those among them that are closed but still in memory.
OPEN_CHATS = """[...document.querySelector("#app").__vue_app__.config
  .globalProperties.$pinia._s].filter(([id]) => id.startsWith("chat:"))"""
REMEMBER_CHATS = f"""() => {{
  window.rememberedChats ??= []
  for (const [id, chat] of {OPEN_CHATS}) window.rememberedChats.push(new WeakRef(chat))
}}"""
CLOSED_CHATS = f"""() => {{
  const open = new Set({OPEN_CHATS}.map(([id, chat]) => chat))
  const kept = new Set(window.rememberedChats.map((one) => one.deref()).filter(Boolean))
  return [...kept].filter((chat) => !open.has(chat)).length
}}"""


# Each part of it is drawn by another library.
DRAWN = """# Drawn

It costs $x^2$ and $\\ce{H2O}$.

```python
def grow(): return 1
```

```mermaid
flowchart LR
  Seed --> Leaf
```

```graphviz
digraph { seed -> leaf }
```

```markmap
# Garden
## It costs $y^2$
## Leaves
```

```plantuml
Seed -> Leaf: grows für {n} days
```

```plantuml
Leaf -> Seed
```
"""
PLANTUML = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
BASE64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _read_by_plantuml(address: str) -> str:
    """The text that plantuml.com finds in ``address``."""
    code = address.partition("/svg/")[2].translate(str.maketrans(PLANTUML, BASE64))
    return zlib.decompress(base64.b64decode(code), wbits=-15).decode()


def _writes(name: str) -> str:
    return f"[/write]\n@@path={name}\nwritten by the creature\n[write/]"


# What the model reads of the message that is answered.
REPLY = 'your message: "One is red, one is blue.", written after "And in both?"'
SCRIPT = [
    {"match": "Which room", "response": "The meeting is in room 4."},
    {"match": "Save the agenda", "response": _writes("agenda.txt")},
    {"match": "Save the budget", "response": _writes("budget.txt")},
    {"match": "Save the minutes", "response": _writes("minutes.txt")},
    {"match": "Did you get this", "response": "Yes, I got it."},
    {
        "match": "Take your time",
        "response": "I looked at every page of it.",
        "chunk_size": 2,
        "delay_per_chunk": 0.2,
    },
    {"match": "And this one", "response": "That one too."},
    {"match": "Are you there", "response": "Yes, still here."},
    {"match": "Is this one lost", "response": "No, here it is."},
    {"match": "What do you see", "response": "A green square."},
    {
        "match": "Look around",
        "response": "I look around the whole room. " * 20,
        "chunk_size": 2,
        "delay_per_chunk": 0.2,
    },
    {"match": "Is the line dead", "response": "It was", "breaks": True},
    {"match": "left off", "response": " only asleep."},
    {"match": "Dead again", "response": "", "breaks": True},
    {"match": "left off", "response": "Awake again."},
    {
        "match": "Write the plan",
        "response": "```markdown\n# Plan of the day\n\nMinutes first.\n```",
    },
    {"match": "And in both", "response": "One is red, one is blue."},
    {"match": f"[The user replies to {REPLY}]", "response": "The red one is first."},
    {"match": f"[The user replies to {REPLY}]", "response": "The blue one is last."},
    {
        "match": "Tell the others",
        "response": "[/send_channel]\n@@channel=plan\nI take the minutes.\n[send_channel/]",
    },
    {"response": "That step is over."},
]

# What the person and the creature said and answered, as the page shows it.
WORDS = [
    "Which room is it?",
    "The meeting is in room 4.",
    "Save the agenda",
    "Allow once",
    "That step is over.",
    "Save the budget",
    "Deny",
    "That step is over.",
]
CUT = ["Did you get this?", "Yes, I got it."]
CUT_AT_WORK = [
    "Take your time.",
    "I looked at every page of it.",
    "And this one?",
    "That one too.",
]
LATER = ["Are you there?", "Yes, still here."]
KEPT = ["Is this one lost?", "No, here it is."]


# The files of what a person opens later, by the names the build gives them.
OPENED_LATER = re.compile(
    r"/assets/((?:element-|touch-)?(?:pages|page-parts|session|views)|\S+-later)-"
)
SAVE_DATA = "Object.defineProperty(navigator, 'connection', {value: {saveData: true}})"
# What shows that the page is there, the file of the other kind of screen, and the screen.
SCREENS = [
    (
        "[data-test=rail-new-session]",
        "/assets/touch",
        {"viewport": {"width": 1280, "height": 860}},
    ),
    (
        "[data-test=touch-nav-settings]",
        "/assets/desk",
        {
            "viewport": {"width": 390, "height": 844},
            "has_touch": True,
            "is_mobile": True,
        },
    ),
]


# The icons on the screen that have no picture, by their class.
BLANK_ICONS = """() => [...document.querySelectorAll('[class*="i-carbon-"]')]
  .filter((one) => one.checkVisibility() && getComputedStyle(one).maskImage === "none")
  .map((one) => one.className)"""


def opened_early(browser, url: str) -> list[str]:
    """What the first screens load for later or for the other one, and the icons they lack."""
    early = []
    for shown, other, screen in SCREENS:
        asked = []
        page = browser.new_page(locale="en-US", **screen)
        # Without this the page loads the other views by itself once it is idle.
        page.add_init_script(SAVE_DATA)
        page.on("request", lambda request, asked=asked: asked.append(request.url))
        page.route("**/assets/icons-*.css", lambda route: route.abort())
        page.goto(url)
        page.locator(shown).wait_for(timeout=SHOWN)
        page.wait_for_load_state("networkidle")
        early += page.evaluate(BLANK_ICONS)
        page.close()
        early += [url for url in asked if other in url or OPENED_LATER.search(url)]
    return early


# Hands the element a file as a paste or a drop of a person does.
GIVE = """(element, [type, name, mime, base64]) => {
  const bytes = Uint8Array.from(atob(base64), (one) => one.charCodeAt(0))
  const given = new DataTransfer()
  given.items.add(new File([bytes], name, { type: mime }))
  const init = { bubbles: true, cancelable: true }
  element.dispatchEvent(
    type === "paste"
      ? new ClipboardEvent(type, { ...init, clipboardData: given })
      : new DragEvent(type, { ...init, dataTransfer: given }),
  )
}"""


def square(colour: str) -> bytes:
    """A picture as the clipboard has it."""
    out = io.BytesIO()
    Image.new("RGB", (20, 20), colour).save(out, "PNG")
    return out.getvalue()


def give(element, how: str, name: str, mime: str, data: bytes) -> None:
    element.evaluate(GIVE, [how, name, mime, base64.b64encode(data).decode()])


class Line:
    """The chat connection of the page; it can end while a message is under way, or not open."""

    def __init__(self, page) -> None:
        self._cut = ""
        self._page = page
        self.opens = True
        page.route_web_socket(re.compile(r"/ws/sessions/.*/chat"), self._opened)

    def cut(self, when: str) -> None:
        """End it at the next message, ``before`` or ``after`` the server has it."""
        self._cut = when

    def _opened(self, ws) -> None:
        if not self.opens:
            while not self.opens:
                self._page.wait_for_timeout(50)
            return
        server = ws.connect_to_server()

        def end() -> None:
            ws.close(code=1012)
            server.close()

        def answered(frame) -> None:
            if json.loads(frame)["type"] == "user_input":
                end()

        def typed(frame) -> None:
            if not self._cut or json.loads(frame)["type"] != "input":
                server.send(frame)
                return
            if self._cut == "after":
                # What the server says from here on does not reach the page.
                server.on_message(answered)
                server.send(frame)
            else:
                end()
            self._cut = ""

        ws.on_message(typed)


def test_a_person_works_in_the_page(tmp_path, browser):
    creature, clerk = tmp_path / "secretary", tmp_path / "clerk"
    for folder in (creature, clerk):
        folder.mkdir()
        (folder / "config.yaml").write_text(
            f"name: {folder.name}\nsystem_prompt: You help.\ntool_format: bracket\n"
            "tools:\n  - { name: write, type: builtin }\n",
            encoding="utf-8",
        )
    kt = Kt(tmp_path / "home", SCRIPT)
    site = FixtureSite()
    pack, checksum = packed(tmp_path / "pack")
    kt.env["KT_STICKERS_URL"] = f"{site.url('/pack.zip')}#sha256={checksum}"
    errors = []

    def say(text):
        """Type and send; while there is no connection the page keeps the text."""
        box = page.locator("textarea:visible").last
        box.fill(text)

        def sent() -> bool:
            if box.input_value() == text:
                page.get_by_role("button", name="Send message", exact=True).click()
                page.wait_for_timeout(250)
            return box.input_value() == ""

        wait_until_sync(sent, what=f"{text!r} to leave the input")

    def shows(text, times=1):
        try:
            page.get_by_text(text, exact=True).nth(times - 1).wait_for(timeout=SHOWN)
        except Exception as e:
            seen = page.evaluate("() => document.body.innerText")
            raise AssertionError(f"{text!r} not shown; the page:\n{seen}") from e

    def answer(choice):
        page.get_by_role("button", name=choice, exact=True).click(timeout=SHOWN)

    def talk():
        """What the conversation shows of the words that matter, in order."""
        # Without the hidden lines beside it that tell a screen reader the same.
        # The session is called by its first words elsewhere on the page.
        shown = page.locator("[data-test=v2-chat-area]").last
        found = shown.evaluate("(area) => area.innerText")
        words = [*WORDS, *CUT, *CUT_AT_WORK, *LATER, *KEPT]
        return re.findall("|".join(map(re.escape, words)), found)

    def whole_talk_is(words):
        """Its end is drawn first, the rows above it a moment later."""
        with contextlib.suppress(AssertionError):
            wait_until_sync(lambda: talk() == words, what="the whole conversation")
        assert talk() == words

    def text_stands():
        """Width, height and place of the messages, and where they are scrolled to."""
        return page.locator(".kt-conversation-list").last.evaluate(
            "list => [list.offsetWidth, list.offsetHeight, list.getBoundingClientRect().top]"
        )

    def sends_a_sticker(row, word):
        """Choose the one for ``word``; it is drawn in ``row``, without the words."""
        page.locator("[data-test=stickers-open]:visible").click()
        download = page.locator("[data-test=stickers-download]")
        one = page.locator("[data-sticker]").first
        download.or_(one).first.wait_for(timeout=SHOWN)
        if download.is_visible():
            # There is no file yet: it says so without the address, and the next try works.
            download.click()
            fault = page.locator("[data-test=stickers] [role=alert]")
            fault.wait_for(timeout=SHOWN)
            assert "http" not in fault.inner_text()
            site.file("/pack.zip", pack, "application/zip")
            download.click()
        page.locator("[data-test=sticker-search]").fill(word, timeout=SHOWN)
        wait_until_sync(
            lambda: page.locator("[data-sticker]").count() == 1, what="one that fits"
        )
        one.click()
        shows_a_sticker(row)

    def shows_a_sticker(row):
        picture = page.locator(f"{row}:visible img.kt-sticker").last
        picture.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: picture.evaluate("one => one.naturalWidth") == 480,
            what="the picture of the sticker",
        )
        assert page.locator(f"{row}:visible").last.inner_text().strip() == ""

    def the_service_is_away(server):
        """The creature waits for its model and says so; the person has it ask at once,
        then gives up, goes on later, and switches the waiting off."""
        waits = page.locator(".kt-transcript-processing.is-still:visible")
        clock = page.locator("[data-test=conversation-rail] .i-carbon-time:visible")
        say("Is the line dead?")
        for again in (False, True):
            if again:
                page.reload()
            waits.get_by_text(re.compile(r"1 of 20")).wait_for(timeout=SHOWN)
            clock.first.wait_for(timeout=SHOWN)
        # The list of a provider's models would be asked of the real one.
        no_models = {"models": [], "fetched_at": None, "stale": False}
        lists = "**/settings/backends/*/models*"
        page.route(lists, lambda route: route.fulfill(json=no_models))
        answer("Change model")
        menu = page.locator(".model-switcher-drawer:visible")
        menu.wait_for(timeout=SHOWN)
        page.keyboard.press("Escape")
        menu.wait_for(state="hidden", timeout=SOON)
        answer("Try now")
        shows("only asleep.")
        waits.wait_for(state="hidden", timeout=SOON)
        say("Dead again?")
        waits.wait_for(timeout=SHOWN)
        answer("Stop trying")
        # The question itself leads to where the turn broke off, by the keyboard too.
        name = re.compile(r"^Continue where it broke off\? Go to")
        question = page.get_by_role("button", name=name)
        question.wait_for(timeout=SHOWN)
        view = page.locator(".kt-transcript-viewport:visible").first
        left = "one => one.scrollHeight - one.scrollTop - one.clientHeight"
        view.hover()
        page.mouse.wheel(0, -500)
        wait_until_sync(lambda: view.evaluate(left) > 100, what="the text further up")
        question.press("Enter")
        wait_until_sync(lambda: view.evaluate(left) < 3, what="where it broke off")
        page.locator("[data-test=turn-go-on]").click(timeout=SHOWN)
        shows("Awake again.")
        page.locator("[data-test=rail-settings]").click()
        page.get_by_role("button", name="Providers", exact=True).click()
        page.locator("[data-settings-fold]").click(timeout=SHOWN)
        row = page.locator("[data-test=outage-openai]")
        tries = row.get_by_role("spinbutton").first
        tries.fill("7", timeout=SHOWN)
        tries.press("Enter")

        def saved(**fields):
            rows = server.get("/api/settings/backends")["backends"]
            [openai] = [one for one in rows if one["name"] == "openai"]
            return fields.items() <= openai["outage"].items()

        wait_until_sync(lambda: saved(tries=7, enabled=True), what="seven tries")
        wait_until_sync(lambda: tries.input_value() == "7", what="the field to show it")
        tries.fill("")
        tries.press("Enter")
        wait_until_sync(
            lambda: saved(tries=20), what="the usual number for an empty field"
        )
        row.locator(".el-switch").click()
        wait_until_sync(lambda: saved(tries=20, enabled=False), what="no waiting")
        page.locator("[data-tab-id^='attach:']").click()

    def the_creature_answers_the_pointer(figure):
        """Once for each time the pointer comes to it; what is under it gets the pointer."""
        moves = figure.locator("[data-playing]:not([data-playing=''])")
        box = figure.locator("[data-playing]").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.6
        page.mouse.move(box["x"] - 200, y)
        moves.wait_for(state="detached", timeout=SHOWN)
        page.mouse.move(x, y)
        moves.wait_for(state="attached", timeout=SOON)
        assert page.evaluate(
            "([x, y]) => !!document.elementFromPoint(x, y).closest('.kt-transcript-viewport')",
            [x, y],
        )
        # An act of a single picture lasts three breaths, 9.9 s.
        moves.wait_for(state="detached", timeout=SHOWN)
        page.mouse.move(x + 4, y)
        page.wait_for_timeout(600)
        assert moves.count() == 0
        page.mouse.move(box["x"] - 200, y)

    def a_window_lies_over_the_text():
        """Opened while a person reads further up, and at the end; closed by Esc; pinned."""
        window = page.locator("section[data-test=v2-widget-agents]")
        more = page.locator("[data-test=v2-dock-more]")
        jump = page.locator("[data-test=jump-to-latest]")
        whole = page.viewport_size
        text = page.locator(".kt-conversation-list").last
        for width in (1280, 1440):
            page.set_viewport_size({"width": width, "height": 560})
            text.hover()
            page.mouse.wheel(0, -300)
            jump.wait_for(timeout=SHOWN)
            page.wait_for_timeout(300)
            before = text_stands()
            more.click()
            page.locator("[data-test=v2-more-agents]").click()
            window.wait_for(timeout=SHOWN)
            page.wait_for_timeout(300)
            assert text_stands() == before, "the text wrapped anew or moved"
            # Playwright refuses a click on what something else lies over.
            jump.click(trial=True)
            page.locator("textarea:visible").last.click(trial=True)
            page.keyboard.press("Escape")
            window.wait_for(state="hidden", timeout=SOON)
            assert text_stands() == before
            assert more.evaluate("button => button === document.activeElement")

        def last_line_comes_out():
            jump.click()
            page.wait_for_timeout(500)
            before = text_stands()
            more.click()
            page.locator("[data-test=v2-more-search]").click()
            over = page.locator("section[data-test=v2-widget-search]")
            over.wait_for(timeout=SHOWN)
            page.wait_for_timeout(300)
            assert text_stands() == before
            field = page.locator("textarea:visible").last.bounding_box()
            page.mouse.move(text.bounding_box()["x"] + 20, field["y"] - 120)
            page.mouse.wheel(0, 3000)
            page.wait_for_timeout(300)
            edges = [one.bounding_box() for one in (text, over)]
            assert edges[0]["y"] + edges[0]["height"] <= edges[1]["y"]
            page.locator("[data-test=v2-window-close]").click()
            over.wait_for(state="hidden", timeout=SOON)
            page.wait_for_timeout(300)
            assert text_stands() == before

        def letters(button, times=1):
            page.locator("[data-test=text-size-chat]").click()
            for _ in range(times):
                page.locator(f"[data-test=text-size-{button}]").click()
            page.keyboard.press("Escape")

        # At the end the last line can be scrolled out from under the window, with
        # large letters too.
        last_line_comes_out()
        figure = page.locator("[data-test=edge-figure]:visible").last
        the_creature_answers_the_pointer(figure)
        tall = figure.bounding_box()["height"]
        letters("larger", 3)
        assert figure.bounding_box()["height"] == pytest.approx(tall, abs=2)
        page.mouse.move(text.bounding_box()["x"] + 20, 200)
        page.mouse.wheel(0, -300)
        jump.wait_for(timeout=SHOWN)
        last_line_comes_out()
        letters("usual")
        # With smaller letters the lines are short enough to stand beside it.
        page.set_viewport_size({"width": 1450, "height": 560})
        letters("smaller", 3)
        more.click()
        page.locator("[data-test=v2-more-agents]").click()
        window.wait_for(timeout=SHOWN)
        page.wait_for_timeout(300)
        lines = page.locator(".kt-conversation-list").last.bounding_box()
        assert lines["x"] + lines["width"] <= window.bounding_box()["x"] + 16
        page.locator("[data-test=v2-window-close]").click()
        letters("usual")
        page.set_viewport_size({"width": 1440, "height": 560})
        page.wait_for_timeout(300)
        before = text_stands()
        more.click()
        page.locator("[data-test=v2-more-agents]").click()
        page.locator("[data-test=v2-window-pin]").click()
        beside = page.locator("[data-test=v2-side-unpin]")
        beside.wait_for(timeout=SHOWN)
        assert text_stands()[0] < before[0]
        page.reload()
        beside.wait_for(timeout=SHOWN)
        beside.click()
        page.locator("[data-test=v2-window-close]").click()
        page.set_viewport_size(whole)

    def shows_the_plan():
        """The picture of the first message is drawn, from a file of the session."""
        plan = page.locator("img[src*='/artifacts/given_images/']")
        plan.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: plan.evaluate("image => image.naturalWidth") == 40,
            what="the picture",
        )

    def was_read(server, text):
        """What the creature got as ``text``: the pictures with it and the other parts."""
        [live] = server.get("/api/sessions/active")
        [one] = server.get(f"/api/sessions/active/{live['session_id']}")["creatures"]
        at = f"/api/sessions/{live['session_id']}/creatures/{one['creature_id']}"
        said = [
            event["content"]
            for event in server.get(f"{at}/history")["events"]
            if event["type"] == "user_message" and text in json.dumps(event["content"])
        ]
        parts = said[-1]
        urls = [p["image_url"]["url"] for p in parts if p["type"] == "image_url"]
        others = [p for p in parts[1:] if p["type"] != "image_url"]
        return [server.http.get(url).content for url in urls], others

    def they_change_what_they_sent(server):
        """A sent message takes what the composer takes, and one that waits keeps what it has."""
        bubble = page.locator(".kt-conversation-user-bubble")
        bubble.last.hover()
        page.get_by_role("button", name="Edit and rerun message").last.click()
        form = page.locator(".message-edit-form")
        box = form.locator("textarea")
        box.fill("What do you see?")
        give(box, "paste", "image.png", "image/png", square("green"))
        give(box, "drop", "notes.txt", "text/plain", b"a square")
        form.get_by_text("notes.txt").wait_for(timeout=SHOWN)
        # A file dragged from the files of the session is pointed at.
        box.evaluate(
            """(element, file) => {
              const dataTransfer = new DataTransfer()
              dataTransfer.setData("application/x-kt-file", JSON.stringify(file))
              const init = { bubbles: true, cancelable: true, dataTransfer }
              element.dispatchEvent(new DragEvent("drop", init))
            }""",
            {"path": (kt.work / "agenda.txt").as_posix()},
        )
        form.get_by_text("agenda.txt").wait_for(timeout=SHOWN)
        # The desktop app says where files were dropped, and their paths.
        at = box.bounding_box()
        page.evaluate(
            "detail => window.dispatchEvent(new CustomEvent('kt:desktop-file-drop', {detail}))",
            {
                "phase": "drop",
                "paths": ["/a/b.txt"],
                "x": at["x"] + 9,
                "y": at["y"] + 9,
            },
        )
        assert box.input_value() == "What do you see?\n`/a/b.txt`"
        composer = page.locator(".kt-chat-composer")
        assert not composer.locator(".kt-chat-composer__chip").count()
        assert composer.locator("textarea").input_value() == ""
        form.get_by_role("button", name="Save and rerun").click()
        shows("A green square.")
        page.reload()
        shows("A green square.")
        seen = bubble.last.locator("img")
        wait_until_sync(
            lambda: seen.evaluate("image => image.naturalWidth") == 20,
            what="the pasted picture",
        )
        pictures, [notes, agenda] = was_read(server, "What do you see?")
        assert pictures == [square("green")]
        assert notes["file"]["name"] == "notes.txt"
        assert server.http.get(notes["file"]["path"]).content == b"a square"
        assert "agenda.txt" in str(agenda)

        say("Look around")
        page.get_by_text("I look around").wait_for(timeout=SHOWN)
        typed = composer.locator("textarea")
        give(typed, "paste", "red.png", "image/png", square("red"))
        composer.get_by_text("red.png").wait_for(timeout=SHOWN)
        say("And in this one?")
        page.get_by_title("Edit queued message").click()
        waits = page.locator("[data-test=queue-edit]")
        waits.get_by_text("red.png").wait_for(timeout=SHOWN)
        waits.locator("input").fill("And in both?")
        give(waits.locator("input"), "paste", "blue.png", "image/png", square("blue"))
        waits.get_by_text("blue.png").wait_for(timeout=SHOWN)
        # The change is half a second on its way; what is asked next goes another one.
        page.evaluate("""() => {
          const send = WebSocket.prototype.send
          WebSocket.prototype.send = function (frame) {
            const late = String(frame).includes('"input_edit"') ? 500 : 0
            late ? setTimeout(() => send.call(this, frame), late) : send.call(this, frame)
          }
        }""")
        waits.get_by_role("button", name="Save").click()
        page.get_by_role("button", name="Send now (stops the current reply)").click()
        shows("One is red, one is blue.")
        both = [square("red"), square("blue")]
        assert was_read(server, "And in both?") == (both, [])

    def they_reply_to_an_answer():
        """It is quoted over the box and above the message, which stays so when it is changed."""
        answer = page.locator(".kt-answer-width", has_text="One is red, one is blue.")
        over_box = page.locator("[data-test=room-replying]:visible")
        for taken_off in (True, False):
            answer.hover()
            answer.locator("[data-test=reply-message]").click()
            over_box.get_by_text("One is red, one is blue.").wait_for(timeout=SHOWN)
            if taken_off:
                page.keyboard.press("Escape")
                over_box.wait_for(state="detached", timeout=SOON)
        say("Which is first?")
        shows("The red one is first.")
        assert not over_box.count()
        bubble = page.locator(".kt-conversation-user-bubble", has_text="Which is")
        quote = bubble.locator("[data-test=room-quote]")
        page.reload()
        quote.wait_for(timeout=SHOWN)
        bubble.hover()
        page.get_by_role("button", name="Edit and rerun message").last.click()
        page.locator(".message-edit-form textarea").fill("Which is last?")
        page.get_by_role("button", name="Save and rerun").click()
        shows("The blue one is last.")
        assert quote.inner_text().endswith("One is red, one is blue.")
        quote.click()
        page.locator(".room-row--flash", has_text="One is red").wait_for(timeout=SHOWN)
        page.locator("[data-test=room-pill-back]").click()
        page.locator(".room-row--flash", has_text="Which is last?").wait_for(
            timeout=SHOWN
        )

    def a_pearl_is_one_click_away(server):
        """Kept from an answer, found among all that the creatures made, opened by itself and where it is from."""
        say("Write the plan")
        page.locator(".code-pin-btn").last.click(timeout=SHOWN)
        drawn = page.locator("[data-test=pearl-doc]:visible")
        drawn.get_by_text("Minutes first.").wait_for(timeout=SHOWN)
        page.locator("[data-test=v2-side-close]:visible").click()
        drawn.wait_for(state="hidden", timeout=SOON)
        page.locator("[data-test=rail-nav-pearls]").click()
        plan = page.locator(".pearl-tile", has_text="Plan of the day")
        plan.wait_for(timeout=SHOWN)
        search = page.locator("[data-test=pearls-search]")
        search.fill("no such thing")
        page.locator("[data-test=pearls-empty]").wait_for(timeout=SHOWN)
        page.keyboard.press("Control+k")
        page.locator("[data-test=palette-input]").fill("plan of the")
        page.locator("[data-test=find-pearls]").get_by_text("Plan of the day").click()
        drawn.get_by_text("Minutes first.").wait_for(timeout=SHOWN)
        page.locator("[data-test=rail-nav-pearls]").click()
        search.fill("minutes first")
        plan.locator("mark", has_text="Minutes").wait_for(timeout=SHOWN)
        looks = plan.locator(".pearl-look .md-document")
        looks.get_by_text("Minutes first.").wait_for(timeout=SHOWN)
        search.fill("plan of")
        plan.click(timeout=SHOWN)
        drawn.get_by_text("Minutes first.").wait_for(timeout=SHOWN)

        # It has an address of its own, and a new version shows while it is open.
        address = page.url
        page.go_back()
        plan.wait_for(timeout=SHOWN)
        page.goto(address)
        drawn.get_by_text("Minutes first.").wait_for(timeout=SHOWN)
        kept = server.get("/api/pearls")["pearls"][0]
        one = f"/api/pearls/{kept['session']}/{kept['creature']}/{kept['pearl_id']}"
        runs = server.get(one)["running"]["session"]
        text = {"title": kept["title"], "content": "Minutes first, then lunch."}
        based = server.get(one)["pearl"]["versions"][-1]["version_id"]
        server.post(f"{one}/versions", {"based_on": based, **text})
        drawn.get_by_text("then lunch").wait_for(timeout=SHOWN)

        # Changed while its session is stopped, which starts nothing, and there afterwards.
        server.http.delete(f"/api/sessions/active/{runs}").raise_for_status()
        page.locator("[data-test=canvas-edit]:visible").click()
        page.locator("[data-test=pearl-edit-title]").fill("Plan of the week")
        page.locator(".monaco-editor:visible").click()
        page.keyboard.press("Control+End")
        page.keyboard.type(" Then home.")
        page.locator("[data-test=pearl-edit-save]").click()
        drawn.get_by_text("Then home.").wait_for(timeout=SHOWN)
        assert server.get(one)["running"] is None
        page.locator("[data-test=canvas-session]").click()
        page.locator("[data-test=canvas-title]", has_text="Plan of the week").wait_for(
            timeout=SHOWN
        )
        drawn.get_by_text("Then home.").wait_for(timeout=SHOWN)
        page.locator("[data-test=canvas-alone]:visible").click()
        page.wait_for_url(address, timeout=SHOWN)
        drawn.get_by_text("Then home.").wait_for(timeout=SHOWN)
        page.locator("[data-test=canvas-session]").click()
        page.locator("[data-test=v2-side-close]:visible").click()

        phone = browser.new_page(locale="en-US", **SCREENS[1][2])
        phone.on("pageerror", lambda error: errors.append(str(error)))
        plan = phone.locator(".pearl-tile", has_text="Plan of the week")
        phone.goto(f"{server.url}/?open=library/pearls")
        plan.wait_for(timeout=SHOWN)
        phone.locator("[data-test=touch-nav-saved-sessions]").tap()
        plan.wait_for(state="detached", timeout=SHOWN)
        phone.locator("[data-test=touch-nav-pearls]").tap()
        plan.tap(timeout=SHOWN)
        drawn = phone.locator("[data-test=pearl-doc]:visible")
        drawn.get_by_text("Then home.").wait_for(timeout=SHOWN)
        phone.go_back()
        plan.wait_for(timeout=SHOWN)
        phone.close()

        # Deleted, taken back, and deleted for good by a window that closes at once.
        window = browser.new_page(locale="en-US")
        window.on("pageerror", lambda error: errors.append(str(error)))
        window.goto(f"{server.url}/?open=pearls")
        plan = window.locator(".pearl-place", has_text="Plan of the week")
        plan.hover(timeout=SHOWN)
        plan.get_by_role("button", name="Delete").click()
        plan.wait_for(state="detached", timeout=SOON)
        window.locator("[data-test=toast-action]").click()
        plan.hover(timeout=SOON)
        assert server.get("/api/pearls")["total"] == 1
        plan.get_by_role("button", name="Delete").click()
        plan.wait_for(state="detached", timeout=SOON)
        window.goto("about:blank")
        wait_until_sync(
            lambda: server.get("/api/pearls")["total"] == 0, what="the deletion"
        )
        window.close()

    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        line = Line(page)

        # The first screen brings nothing of what is only opened later, and all it draws.
        assert opened_early(browser, server.url) == []

        # A new session, started the way a person does it.
        page.goto(server.url)
        page.locator("[data-test=rail-new-session]").click()
        page.locator("[data-test=new-config-path-input]").fill(str(creature))
        page.locator("[data-test=new-submit]").click()
        # In a new chat the message box stands in the middle; the stickers over it are whole.
        page.locator("[data-test=stickers-open]:visible").click(timeout=SHOWN)
        stickers = page.locator("[data-test=stickers]")
        stickers.wait_for(timeout=SHOWN)
        whole = """one => { const { left, top, width } = one.getBoundingClientRect()
            return one.contains(document.elementFromPoint(left + width / 2, top + 3)) }"""
        uncut = "the panel of the stickers not to be cut at the top"
        wait_until_sync(lambda: stickers.evaluate(whole), what=uncut)
        page.keyboard.press("Escape")
        stickers.wait_for(state="detached", timeout=SOON)
        Image.new("RGB", (40, 30), "orange").save(tmp_path / "plan.png")
        attach = page.locator("input[type=file][accept='image/*']").last
        attach.set_input_files(tmp_path / "plan.png")
        page.get_by_text("plan.png").first.wait_for(timeout=SHOWN)
        say("Which room is it?")
        shows("The meeting is in room 4.")

        # A new install asks before a change: Allow writes the file, Deny does not.
        say("Save the agenda")
        page.get_by_role("button", name="Allow once").wait_for(timeout=SHOWN)
        assert not (kt.work / "agenda.txt").exists(), "written before the answer"
        answer("Allow once")
        shows("That step is over.")
        assert (kt.work / "agenda.txt").read_text() == "written by the creature"
        say("Save the budget")
        answer("Deny")
        shows("That step is over.", times=2)
        assert not (kt.work / "budget.txt").exists(), "written although denied"

        # The figure of the creature leans on the input and covers no words.
        figure = page.locator("[data-test=edge-figure][data-up=true] img")
        figure.wait_for(timeout=SHOWN)
        said = page.get_by_text("That step is over.", exact=True).last

        def stands_free() -> bool:
            last, drawn = said.bounding_box(), figure.bounding_box()
            return last["y"] + last["height"] <= drawn["y"]

        wait_until_sync(stands_free, what="the last line to stand above the figure")

        # She stands beside the dock and beside a window that is open over the page.
        def stands_beside(*others) -> bool:
            her = figure.bounding_box()
            boxes = [page.locator(f"{name}:visible").bounding_box() for name in others]
            return her["width"] > 0 and all(
                box["x"] >= her["x"] + her["width"]
                or box["y"] + box["height"] <= her["y"]
                for box in boxes
            )

        whole = page.viewport_size
        for width in (1240, 1440, 1800):
            page.set_viewport_size({"width": width, "height": 760})
            alone = f"the figure to stand beside the dock at {width}"
            wait_until_sync(
                lambda: stands_beside("[data-test=v2-dock-slot]"), what=alone
            )
            page.locator("[data-test=v2-dock-more]").click()
            page.locator("[data-test=v2-more-agents]").click()
            names = ("[data-test=v2-dock-slot]", "section[data-test=v2-widget-agents]")
            both = f"the figure to stand beside the window at {width}"
            wait_until_sync(lambda: stands_beside(*names), what=both)
            page.locator("[data-test=v2-window-close]").click()
        page.set_viewport_size(whole)

        # Loading the page again shows the same conversation, nothing asked twice.
        assert talk() == WORDS
        page.reload()
        whole_talk_is(WORDS)
        shows_the_plan()

        # The connection ends with a message under way: the page sends it again.
        line.cut("before")
        say(CUT[0])
        shows(CUT[1])
        # The server had this one, and it waits for the turn: it still counts once.
        say(CUT_AT_WORK[0])
        page.get_by_text("I looked").wait_for(timeout=SHOWN)
        line.cut("after")
        say(CUT_AT_WORK[2])
        shows(CUT_AT_WORK[3])
        assert talk() == [*WORDS, *CUT, *CUT_AT_WORK]

    # The server was ended at once. A new one on the same port brings the session
    # back, and the page that stayed open goes on with it.
    kt.command = "tests.helpers.terminal.kt_seldom_looks"
    with kt.serve(port=server.port) as server:
        say(LATER[0])
        shows(LATER[1])
        shows_the_plan()
        assert talk() == [*WORDS, *CUT, *CUT_AT_WORK, *LATER]

        # The page closes before its connection opened: what was typed is still there.
        line.opens = False
        page.reload()
        say(KEPT[0])
        page.reload()
        line.opens = True
        unsent = page.locator("[data-test=queue-unsent]")
        unsent.wait_for(timeout=SHOWN)
        whole_talk_is([*WORDS, *CUT, *CUT_AT_WORK, *LATER, KEPT[0]])
        page.locator("[data-test=queue-send-unsent]").click()
        shows(KEPT[1])
        page.reload()
        whole_talk_is([*WORDS, *CUT, *CUT_AT_WORK, *LATER, *KEPT])
        assert not unsent.count()
        a_window_lies_over_the_text()
        they_change_what_they_sent(server)
        the_service_is_away(server)
        they_reply_to_an_answer()
        a_pearl_is_one_click_away(server)

        # In the workspace the letters of the files are too small: the tree gets
        # larger by its button, the open file by the wheel, the chat stays. Loaded
        # again the page still has them, and Settings lists the same sizes.
        def heights():
            """How high a row of the tree, a line of the file and one of the chat are."""
            return [
                page.locator(f"{place}:visible").first.bounding_box()["height"]
                for place in (
                    "[data-test=v2-file-tree] button",
                    ".monaco-editor .view-line",
                    "[data-test=v2-ws-chat] .md-content p",
                )
            ]

        page.locator("[data-test=v2-tab-workspace]").click()
        page.locator("[data-test=v2-file-tree]").get_by_text("agenda.txt").click()
        page.locator(".monaco-editor .view-line").first.wait_for(timeout=SHOWN)
        row_was, line_was, chat_was = heights()
        page.locator("[data-test=text-size-files]").click()
        for _ in range(3):
            page.locator("[data-test=text-size-larger]").click()
        page.keyboard.press("Escape")
        page.locator(".monaco-editor").first.hover()
        page.keyboard.down("Control")
        for _ in range(4):
            page.mouse.wheel(0, -100)
        page.keyboard.up("Control")

        def changed():
            row_is, line_is, chat_is = heights()
            grown = row_is > row_was * 1.2 and line_is > line_was * 1.25
            return grown and abs(chat_is - chat_was) < 1

        wait_until_sync(changed, what="larger files beside the same chat")
        larger = heights()
        page.reload()
        page.locator("[data-test=v2-file-tree]").get_by_text("agenda.txt").click()
        page.locator(".monaco-editor .view-line").first.wait_for(timeout=SHOWN)
        assert heights() == pytest.approx(larger, abs=1)
        page.locator("[data-test=rail-settings]").click()
        page.get_by_role("button", name="Appearance", exact=True).click()
        page.locator("[data-settings-fold]").click()
        sizes = page.locator("[data-place=text-size]")
        sizes.wait_for(timeout=SHOWN)
        assert page.evaluate(BLANK_ICONS) == []
        steps = sizes.locator("[data-test=text-size-steps-files]")
        steps.locator("[data-test=text-size-usual]").click()
        page.locator("[data-tab-id^='attach:']").click()
        page.locator("[data-test=v2-file-tree]").wait_for(timeout=SHOWN)
        row_is, line_is, _ = heights()
        assert row_is == pytest.approx(row_was, abs=1)
        assert line_is == pytest.approx(larger[1], abs=1)
        page.locator("[data-test=v2-tab-chat]").click()

        # What another session does shows at once in the lists of every page, though
        # none of them has it open.
        page.locator("[data-test=rail-nav-lab]").click()
        page.get_by_role("button", name="Running", exact=True).click()
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(clerk), "pwd": str(kt.work), "watched": True},
        )
        at = f"{made['session_id']}/creatures/{made['creatures'][0]['creature_id']}"
        title = f"/api/sessions/{made['session_id']}/title"
        server.http.put(title, json={"title": "The clerk"})

        def tell_clerk(text):
            body = {"content": text, "event_id": text}
            server.post(f"/api/sessions/{at}/input", body)

        phone = browser.new_page(locale="en-US", **SCREENS[1][2])
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(server.url)
        row = page.locator("[draggable]", has_text="clerk")
        card = phone.locator(f"[data-test=lab-session-{made['session_id']}]")
        for shown in (row, card):
            shown.wait_for(timeout=SHOWN)
        turn = row.locator("[data-test=rail-turn]")
        doing = card.locator("[data-test=lab-doing]")
        tell_clerk("Take your time.")
        turn.get_by_text("Running").wait_for(timeout=SOON)
        doing.wait_for(timeout=SOON)
        turn.get_by_text("Finished").wait_for(timeout=SOON)
        doing.wait_for(state="hidden", timeout=SOON)
        tell_clerk("Save the budget")
        row.locator("[data-test=waiting-line]").wait_for(timeout=SOON)
        card.locator("[data-test=lab-waits]").wait_for(timeout=SOON)
        # Answered on the phone, it is over on the desktop too.
        card.tap()
        allow = phone.locator("[data-test=prompt-allow]")
        allow.wait_for(timeout=SHOWN)

        def allowed():
            """A question that just appeared takes no tap for a moment."""
            allow.evaluate_all("buttons => buttons.forEach((one) => one.click())")
            return not allow.count()

        wait_until_sync(allowed, what="the answer on the phone", timeout=20)
        turn.get_by_text("Finished").wait_for(timeout=SOON)
        phone.close()

        # From the Lab the search finds the session by what was said in it.
        page.keyboard.press("Control+k")
        page.locator("[data-test=palette-input]").fill("room whi")
        found = page.locator("[data-test=find-sessions] [role=option]")
        found.first.wait_for(timeout=SHOWN)
        assert found.count() == 1
        page.keyboard.press("Enter")
        shows(LATER[1])

        # A session was left on another of its pages: "Chat" in the Lab shows the
        # conversation, and so does its name in a list that stands over Studio.
        clerks = page.get_by_text("Take your time.", exact=True).locator("visible=true")
        row.get_by_role("button", name="Open chat").click()
        surfaces = page.locator("[data-tab-id^='attach:']")
        surfaces.nth(1).wait_for(timeout=SHOWN)
        clerks.first.wait_for(timeout=SHOWN)
        page.locator("[data-test=v2-tab-status]:visible").click()
        wait_until_sync(lambda: not clerks.count(), what="the status page")
        page.locator("[data-test=rail-nav-lab]").click()
        tile = page.locator(".kt-lab-tile", has_text="clerk").locator("visible=true")
        tile.locator("[data-test=lab-tile-open]").first.click()
        clerks.first.wait_for(timeout=SHOWN)
        page.locator("[data-test=rail-app-studio]").click()
        wait_until_sync(lambda: not clerks.count(), what="Studio")
        page.keyboard.press("Control+k")
        page.locator("[data-test=palette-input]").fill("running creatures")
        page.keyboard.press("Enter")
        over = page.locator("[data-hud-session]", has_text="clerk")
        over.click(timeout=SHOWN)
        clerks.first.wait_for(timeout=SHOWN)
        page.locator("[data-test=overlay-close]").first.click()

        # Closed and opened again and again, a page that stays open all day does not
        # gather the chats that were closed.
        tab = page.locator(f"[data-tab-id*='{made['session_id']}']")
        for _ in range(4):
            page.evaluate(REMEMBER_CHATS)
            tab.click(button="middle")
            tab.wait_for(state="detached", timeout=SHOWN)
            row.get_by_role("button", name="Open chat").click()
            clerks.first.wait_for(timeout=SHOWN)
        memory = page.context.new_cdp_session(page)

        def given_back():
            memory.send("HeapProfiler.collectGarbage")
            return not page.evaluate(CLOSED_CHATS)

        wait_until_sync(given_back, what="the closed chats to leave the memory")

        # Both sessions become one while their tabs are in the background: one is left.
        page.locator("[data-test=rail-nav-lab]").click()
        (other,) = [
            one
            for one in server.get("/api/sessions/active")
            if one["session_id"] != made["session_id"]
        ]
        full = server.get(f"/api/sessions/active/{other['session_id']}")
        server.post(
            f"/api/sessions/topology/{other['session_id']}/connect",
            {
                "sender": full["creatures"][0]["creature_id"],
                "receiver": made["creatures"][0]["creature_id"],
                "channel": "plan",
            },
        )
        page.wait_for_function(
            "() => document.querySelectorAll(\"[data-tab-id^='attach:']\").length === 1",
            timeout=SOON,
        )

        # They answer what the clerk said in the channel of the two.
        [sid] = [one["session_id"] for one in server.get("/api/sessions/active")]
        made = server.get(f"/api/sessions/active/{sid}")["creatures"]
        ids = {one["name"]: one["creature_id"] for one in made}
        # A session started in the page gives its creature a name of its own.
        [first] = set(ids) - {"clerk"}
        for cid in ids.values():
            for way in ("listen", "send"):
                server.post(
                    f"/api/sessions/topology/{sid}/creatures/{cid}/wire",
                    {"channel": "plan", "direction": way, "enabled": True},
                )
        at = f"{sid}/creatures/{ids['clerk']}"
        tell_clerk("Tell the others")
        surfaces.click()
        page.locator("[data-test='switch-ch:plan']").click(timeout=SHOWN)
        minutes = page.locator("article.room-row", has_text="I take the minutes.")
        minutes.hover(timeout=SHOWN)
        minutes.locator("[data-test=room-reply]").click()
        say("Good, thank you.")
        quote = page.locator("[data-test=room-quote]:visible")
        quote.wait_for(timeout=SHOWN)
        whom = re.compile(r"clerk\s*I take the minutes\.")
        assert whom.fullmatch(quote.inner_text())
        page.locator(f"[data-test='switch-{first}']").click()
        # It names nobody but the clerk, so the other one reads it with its next turn.
        waits = page.locator("[data-testid=waiting-event]", has=quote)
        waits.get_by_text("Good, thank you.").wait_for(timeout=SHOWN)
        say("What else is there?")
        heard = page.locator("[data-testid=inbound-messages]", has=quote).last
        for again in (False, True):
            if again:
                page.reload()
            heard.get_by_text("Good, thank you.").wait_for(timeout=SHOWN)
            assert whom.fullmatch(heard.locator(quote).inner_text())
        # A click on the quote leads to the message in the channel.
        heard.locator(quote).click()
        lit = page.locator(".room-row--flash", has_text="I take the minutes.")
        lit.first.wait_for(timeout=SHOWN)

        # A sticker in the channel, then one to the creature, with a draft in the box.
        sends_a_sticker(".room-row--sticker .room-body", "hug")
        page.locator(f"[data-test='switch-{first}']").click()
        box = page.locator("textarea:visible").last
        box.fill("half a thought")
        box.focus()
        page.locator("[data-test=stickers-open]:visible").click()
        page.locator("[data-test=sticker-search]").wait_for(timeout=SHOWN)
        page.keyboard.press("Escape")
        page.locator("[data-test=stickers]").wait_for(state="detached", timeout=SOON)
        sends_a_sticker(".kt-conversation-user-bubble.is-sticker", "tired")
        # The panel gives the focus back, so the person goes on writing.
        page.keyboard.type("!")
        assert box.input_value() == "half a thought!"
        page.reload()
        shows_a_sticker(".kt-conversation-user-bubble.is-sticker")
        box.fill("")

        # A look at the channel beside the chat reads it though it was not opened yet.
        page.locator("[data-test=v2-dock-more]").click()
        page.locator("[data-test=v2-more-channels]").click()
        page.locator("[data-test=v2-channel-peek-plan]").click()
        beside = page.locator("[data-test=v2-side-peek]")
        beside.get_by_text("Good, thank you.").first.wait_for(timeout=SHOWN)
        page.locator("[data-test=v2-side-close]:visible").click()

        # What waits leads to the creature that asks, not to the one looked at last.
        page.locator(f"[data-test='switch-{first}']").click()
        page.locator("[data-test=v2-tab-status]:visible").click()
        page.locator("[data-test=rail-nav-lab]").click()
        tell_clerk("Save the minutes")
        page.locator("[data-test=rail-view-running]").click()
        page.locator("[data-test=waiting-line]").first.click(timeout=SHOWN)
        clerks.first.wait_for(timeout=SHOWN)
        answer("Deny")

        # One of them is called what an address reads as something else.
        known, first = first, "desk #1/2 50%?"
        ids[first] = ids.pop(known)
        renamed = f"/api/sessions/active/{sid}/creatures/{ids[first]}/rename"
        server.post(renamed, {"name": first})

        # A team has a name none of its creatures has: looked at from outside first,
        # its chat still opens with what its creatures said.
        server.http.put(f"/api/sessions/{sid}/title", json={"title": "Front desk"})
        # The page writes its tabs down when it is left, so it is gone before they are.
        at = page.url
        page.goto(f"{server.url}/healthz")
        page.evaluate("() => { localStorage.clear(); sessionStorage.clear() }")
        page.goto(at)
        page.locator("[data-test=rail-view-running]").click()
        team = page.locator("[draggable]", has_text="Front desk")
        team.get_by_role("button", name="Open inspector").click(timeout=SHOWN)
        page.get_by_text("Overview", exact=True).first.wait_for(timeout=SHOWN)
        team.get_by_role("button", name="Open chat").click()
        said = page.get_by_text(re.compile("^(Is this one lost|Take your time)"))
        said.locator("visible=true").first.wait_for(timeout=SHOWN)
        page.close()

        # Both read the name the clerk has for itself, and it knows its own words.
        for name, author in ((first, "clerk's"), ("clerk", "your")):
            of = f"/api/sessions/{sid}/creatures/{ids[name]}"
            line = f'(in reply to {author} message: "I take the minutes.")'
            wait_until_sync(
                lambda: json.dumps(line)[1:-1]
                in json.dumps(server.get(f"{of}/history")),
                what=f"{line} in what {name} read",
            )
            assert f"You are `{name}`" in str(server.get(f"{of}/system-prompt"))
        # Under another name it is told so, before anybody answers it again.
        clerk_at = f"{sid}/creatures/{ids['clerk']}"
        server.post(f"/api/sessions/active/{clerk_at}/rename", {"name": "scribe"})
        wait_until_sync(
            lambda: "You are `scribe`"
            in str(server.get(f"/api/sessions/{clerk_at}/system-prompt")),
            what="the new name in the clerk's prompt",
        )

        # Ended, it is read in the history: its end first, and one button leads back there.
        server.post(f"/api/sessions/active/{sid}/end", {})
        [saved] = server.get("/api/sessions")["sessions"]
        page = browser.new_page(viewport={"width": 1280, "height": 500}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=history/{saved['name']}")
        page.locator("button[title=Conversation]").click(timeout=SHOWN)
        reader = page.locator("[data-test=saved-conversation]")
        reader.get_by_role("tab", name=known).click(timeout=SHOWN)
        view = reader.locator(".kt-transcript-viewport")
        view.wait_for(timeout=SHOWN)
        left = "one => one.scrollHeight - one.scrollTop - one.clientHeight"
        wait_until_sync(lambda: view.evaluate(left) < 3, what="the end of it")
        view.hover()
        jump = reader.locator("[data-test=jump-to-latest]")
        page.mouse.wheel(0, -600)
        jump.click(timeout=SHOWN)
        wait_until_sync(lambda: view.evaluate(left) < 3, what="the end again")
        assert not reader.locator("textarea").count()
        page.close()
    assert errors == []


def test_an_open_chat_follows_a_replacement_with_the_same_name(tmp_path, browser):
    kt = Kt(
        tmp_path / "home",
        [
            {"match": "before removal", "response": "first reply"},
            {"match": "fresh question", "response": "second reply"},
        ],
    )
    config = tmp_path / "alice"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: alice\nsystem_prompt: You help.\ninput: {type: none}\n", encoding="utf-8"
    )
    team = tmp_path / "team"
    team.mkdir()
    (team / "terrarium.yaml").write_text(
        "terrarium:\n  name: team\n  creatures:\n    - {name: host}\n    - {name: bob}\n",
        encoding="utf-8",
    )
    with kt.serve() as server:
        made = server.post(
            "/api/sessions/active/terrariums", {"config_path": str(team)}
        )
        sid = made["terrarium_id"]
        members = f"/api/sessions/active/{sid}/creatures"
        add = {"name": "alice", "config_path": str(config)}
        first = server.post(members, add)["creature_id"]
        base = f"/api/sessions/{sid}/creatures/{first}"
        server.http.put(
            f"{base}/memory", json={"name": "project", "text": "old note"}
        ).raise_for_status()
        server.post(
            f"{base}/pearls",
            {"kind": "doc", "title": "old document", "content": "old content"},
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.locator("[data-test=rail-nav-lab]").click()
        page.locator(f"[data-test=lab-tile-{sid}] [data-test=lab-tile-open]").click()
        alice = page.locator("[data-test=switch-alice]")
        alice.click(timeout=SHOWN)
        composer = page.locator("textarea:visible").last
        send = page.get_by_role("button", name="Send message", exact=True)
        composer.fill("before removal")
        send.click()
        page.get_by_text("first reply", exact=True).wait_for(timeout=SHOWN)
        composer.fill("private draft")
        canvas = page.locator("[data-test=v2-dock-canvas]")
        canvas.wait_for(timeout=SHOWN)
        page.locator("[data-test=v2-dock-more]").click()
        page.locator("[data-test=v2-more-scratchpad]").click()
        note = page.get_by_text("old note", exact=True)
        note.wait_for(timeout=SHOWN)
        add_note = page.locator("[data-test=memory-add]")
        assert add_note.is_visible()

        server.http.delete(f"{members}/{first}").raise_for_status()
        alice.wait_for(state="detached", timeout=SHOWN)
        assert not add_note.is_visible()
        second = server.post(members, add)["creature_id"]
        assert second != first
        alice.click(timeout=SHOWN)
        add_note.wait_for(timeout=SHOWN)
        assert composer.input_value() == ""
        assert not note.is_visible()
        assert not canvas.is_visible()
        assert not page.get_by_text("first reply", exact=True).is_visible()
        composer.fill("fresh question")
        send.click()
        page.get_by_text("second reply", exact=True).wait_for(timeout=SHOWN)
        assert not page.get_by_text("before removal", exact=True).is_visible()
        assert not page.get_by_text("first reply", exact=True).is_visible()
        assert errors == []
        page.close()


def test_a_file_is_saved_compared_and_asked_about(tmp_path, browser):
    """Of two sessions with an open file, the keys save the one the user looks at.

    Beside the last commit stand that file and one the creature writes; a line that was
    there before is marked, and the creature is told which one. Without Git there is no list.
    A Markdown file as it looks is drawn with what KT brought, and nobody else is asked,
    until the user has its PlantUML diagrams drawn.
    Where the editor is narrow, the buttons at marked lines are still all in it.
    """
    script = [
        {"match": "Save the plan", "response": _writes("plan.txt")},
        {"match": "a change in line 1 of notes.txt", "response": "It said less."},
        {"response": "Noted."},
    ]
    kt = Kt(tmp_path / "home", script)
    config = tmp_path / "clerk"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\ninput: {type: none}\n"
        "tool_format: bracket\ntools: [{name: write, type: builtin}]\n",
        encoding="utf-8",
    )
    files, sessions = {}, {}
    with kt.serve() as server:
        for name in ("one", "two"):
            files[name] = tmp_path / name / "notes.txt"
            files[name].parent.mkdir()
            files[name].write_text(f"of {name}")
            if name == "one":
                Tree(files[name].parent).commit()
            body = {"config_path": str(config), "pwd": str(files[name].parent)}
            made = server.post("/api/sessions/active/creature", {**body, "name": name})
            sessions[name] = made["session_id"]
        (files["two"].parent / "drawn.md").write_text(DRAWN, encoding="utf-8")
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        asked = []
        page.on("request", lambda request: asked.append(request.url))
        page.goto(server.url)
        editor = page.locator(".monaco-editor:visible")

        def look_at(name):
            page.locator("[data-test=rail-nav-lab]").click()
            tile = f"[data-test=lab-tile-{sessions[name]}] [data-test=lab-tile-open]"
            page.locator(tile).click(timeout=SHOWN)
            page.locator("[data-test=v2-tab-workspace]:visible").click(timeout=SHOWN)

        for name in ("one", "two"):
            look_at(name)
            tree = page.locator("[data-test=v2-file-tree]:visible")
            tree.get_by_text("notes.txt").click(timeout=SHOWN)
            editor.get_by_text(f"of {name}").wait_for(timeout=SHOWN)
        look_at("one")
        editor.get_by_text("of one").click(timeout=SHOWN)
        page.keyboard.press("End")
        page.keyboard.type(" and more")
        page.keyboard.press("ControlOrMeta+s")

        def saved():
            # Windows refuses to open a file in the moment it is replaced.
            with contextlib.suppress(PermissionError):
                return files["one"].read_text() == "of one and more"

        wait_until_sync(saved, what="the saved file")
        assert files["two"].read_text() == "of two"

        def part(name):
            return page.locator(f"[data-test='{name}']:visible")

        part("ws-view-changes").click(timeout=SHOWN)
        part("ws-change-notes.txt").wait_for(timeout=SHOWN)
        composer = page.locator(".kt-chat-composer textarea:visible")
        composer.fill("Save the plan")
        page.keyboard.press("Enter")
        part("ws-change-plan.txt").wait_for(timeout=SHOWN)
        part("ws-change-notes.txt").click()
        diff = part("v2-diff-view")
        diff.locator(".editor.modified").get_by_text("and more").wait_for(timeout=SHOWN)
        part("ws-to-file").click()
        part("ws-to-diff").click(timeout=SHOWN)
        before = diff.locator(".editor.original .view-line", has_text="of one")
        before.click(click_count=3, timeout=SHOWN)
        part("ask-about").wait_for(timeout=SHOWN)
        page.keyboard.press("ControlOrMeta+i")
        page.keyboard.type("What was here?")
        page.keyboard.press("Enter")
        part("v2-ws-chat").get_by_text("It said less.").wait_for(timeout=SHOWN)
        look_at("two")
        part("v2-file-tree").get_by_text("notes.txt").wait_for(timeout=SHOWN)
        assert part("ws-view-changes").count() == 0

        part("v2-file-tree").get_by_text("drawn.md").click(timeout=SHOWN)
        page.get_by_role("button", name="Code", exact=True).click(timeout=SHOWN)
        drawn = page.locator(".vditor-ir__preview:visible")
        for what in (".katex", "[id^=kt-mermaid]", ".node", ".markmap .katex"):
            drawn.locator(what).first.wait_for(timeout=SHOWN)
        # The mind map came last, with libraries of its own for code and formulas.
        drawn.locator(".hljs-keyword").first.wait_for(timeout=SHOWN)
        sizes = "(all) => all.map((one) => parseFloat(getComputedStyle(one).fontSize))"

        def has_its_sizes() -> bool:
            whole, small = (
                page.locator(f".vditor-ir {part}").evaluate_all(sizes)
                for part in (".katex-html", ".mtight")
            )
            return max(small) < min(whole)

        wait_until_sync(has_its_sizes, what="small letters to be small")
        outside = [one for one in asked if re.match(r"https?://(?!127\.0\.0\.1)", one)]
        assert outside == []

        sent = []

        def drawn_there(route):
            sent.append(_read_by_plantuml(route.request.url))
            picture = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>'
            route.fulfill(body=picture, content_type="image/svg+xml")

        page.route("https://www.plantuml.com/**", drawn_there)
        drawn.get_by_text("Leaf -> Seed").wait_for(timeout=SHOWN)
        keys = drawn.get_by_role("button", name="Draw it")
        keys.nth(1).wait_for(timeout=SHOWN)
        assert (keys.count(), sent) == (2, [])
        keys.last.click()
        pictures = drawn.locator("img[alt*=Seed]")
        pictures.nth(1).wait_for(timeout=SHOWN)
        both = ["Leaf -> Seed", "Seed -> Leaf: grows für {n} days"]
        assert (sorted(sent), keys.count()) == (both, 0)
        # Another file and back: it is still open. What was pressed changed no text.
        part("v2-file-tree").get_by_text("notes.txt").click(timeout=SHOWN)
        editor.get_by_text("of two").wait_for(timeout=SHOWN)
        part("v2-file-tree").get_by_text("drawn.md").click(timeout=SHOWN)
        pictures.nth(1).wait_for(timeout=SHOWN)
        assert page.get_by_role("button", name="Save", exact=True).is_disabled()
        page.get_by_role("button", name="Rich", exact=True).click()
        part("v2-file-tree").get_by_text("notes.txt").click(timeout=SHOWN)

        page.set_viewport_size({"width": 1150, "height": 800})
        editor.get_by_text("of two").click(click_count=3, timeout=SHOWN)
        last = part("ask-explain")
        last.wait_for(timeout=SHOWN)
        ends = [one.bounding_box() for one in (last, editor)]
        button, whole = (box["x"] + box["width"] for box in ends)
        assert button <= whole
        page.close()


def test_each_lesson_to_a_model_finds_where_it_begins(tmp_path, browser):
    """The names in the page's lessons are those of the ways the server offers."""
    ways = {
        "codex": "codex",
        "claude": "program:claude-code",
        "agy": "program:agy",
        "openrouter": "key:openrouter",
        "own": "address",
    }
    show = "[data-test=setup-show]"
    begins = {}
    with Kt(tmp_path / "home", SCRIPT).serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.goto(f"{server.url}/?open=settings/providers")
        for lesson in ways:
            if page.locator(show).get_attribute("aria-expanded") != "true":
                page.locator(show).click()
            page.locator(f"[data-test=setup-pick-{lesson}]").click()
            page.locator("[data-test=point-note], [data-test=point-wait]").locator(
                "visible=true"
            ).first.wait_for(timeout=SHOWN)
            framed = page.locator("[data-pointed]")
            begins[lesson] = framed.count() and framed.get_attribute("data-control")
            page.keyboard.press("Escape")
        page.close()
    assert begins == {lesson: f"setup.way:{way}" for lesson, way in ways.items()}


KETTLE = "The kettle is on the stove."


@pytest.mark.parametrize("phone", [False, True], ids=["desktop", "phone"])
def test_a_place_far_back_is_found_and_kept(tmp_path, browser, phone):
    """They find what was said long ago, look at another tab, and read on where they were."""
    kt = Kt(tmp_path / "home", SCRIPT)
    folder = kt.home / "sessions"
    folder.mkdir(parents=True)
    store = SessionStore(str(folder / "old_1.kohakutr"))
    store.init_meta("old_1", "agent", "/p", str(tmp_path), ["alice"])
    for turn in range(1, 401):
        at = {"turn_index": turn, "branch_id": 1}
        asked = {20: "Where is the lantern?"}.get(turn, f"Question {turn}?")
        if turn == 200:
            woke = {"trigger_id": "evening round", "content": KETTLE}
            store.append_event("alice", "trigger_fired", woke, **at)
        if turn == 400:
            quote = quote_of("creature", "Answer 30.", 30)
            asked = [part_of_quote(quote), {"type": "text", "text": "Is that so?"}]
        store.append_event("alice", "user_input", {"content": asked}, **at)
        store.append_event("alice", "processing_start", {}, **at)
        store.append_event("alice", "text", {"content": f"Answer {turn}."}, **at)
        store.append_event("alice", "processing_end", {}, **at)
    store.close(update_status=False)

    size = {"width": 390, "height": 800} if phone else {"width": 1280, "height": 860}
    with kt.serve() as server:
        page = browser.new_page(
            viewport=size, has_touch=phone, is_mobile=phone, locale="en-US"
        )
        page.goto(f"{server.url}/sessions/old_1")

        def tab(name: str) -> None:
            page.get_by_role("button", name=name, exact=True).first.click(timeout=SHOWN)

        def top_of(text: str) -> float:
            place = page.get_by_text(text, exact=True).locator("visible=true").first
            place.wait_for(timeout=SHOWN)
            return place.bounding_box()["y"]

        def open_result(word: str) -> None:
            result = page.locator("[data-test=find-result]").filter(has_text=word)
            result.first.click(timeout=SHOWN)

        def find(word: str) -> None:
            tab("Find")
            words = page.locator("input[placeholder]:visible").last
            words.fill(word)
            words.press("Enter")
            open_result(word)

        # The newest message answers one that is not loaded yet; a press leads there.
        tab("Conversation")
        page.locator("[data-test=room-quote]").click(timeout=SHOWN)
        assert 0 < top_of("Answer 30.") < size["height"]
        find("lantern")
        # At once to what a timer brought, folded in under its name.
        find("kettle")
        assert 0 < top_of("evening round") < size["height"]
        find("lantern")
        # Again while the rows around it are still being drawn.
        for _ in range(3):
            top_of("Where is the lantern?")
            tab("Find")
            open_result("lantern")
        assert page.locator(".el-message").count() == 0
        assert 0 < top_of("Where is the lantern?") < size["height"]
        page.mouse.move(size["width"] * 0.7, size["height"] / 2)
        page.mouse.wheel(0, 900)
        wait_until_sync(
            lambda: not 0 < top_of("Where is the lantern?") < size["height"] / 2,
            what="the page to scroll",
        )
        shown = page.locator("[data-message-key]").locator("visible=true")
        read = shown.evaluate_all("""(rows) => {
              const row = rows.find((one) => one.getBoundingClientRect().top > 300)
              return row.innerText.trim().split("\\n").at(-1)
            }""")
        before = top_of(read)
        tab("Overview")
        shown.first.wait_for(state="detached", timeout=SHOWN)
        tab("Conversation")
        wait_until_sync(lambda: abs(top_of(read) - before) < 3, what="the same place")
        page.close()


def test_what_a_command_answered_stays_where_it_was_asked(tmp_path, browser):
    """They ask for the skills on a device that still reads the conversation; on another one
    it goes on."""
    creature = tmp_path / "potter"
    skill = creature / "prompts" / "skills" / "pour"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: pour\ndescription: Pour the tea.\n---\nSlowly.\n", encoding="utf-8"
    )
    (creature / "config.yaml").write_text(
        "name: potter\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    answers = ["The first cup.", "The second cup.", "The third cup."]
    kt = Kt(tmp_path / "home", [{"response": one} for one in answers])
    with kt.serve() as server:
        body = {"config_path": str(creature), "pwd": str(kt.work)}
        sid = server.post("/api/sessions/active/creature", body)["session_id"]

        def asks_elsewhere(text: str) -> None:
            body = {"content": text, "event_id": text}
            server.post(f"/api/sessions/{sid}/creatures/potter/input", body)

        asks_elsewhere("Pour one")
        page = browser.new_page(viewport={"width": 1280, "height": 1000})
        reads, is_held = [], True
        page.route(
            "**/history*",
            lambda read: reads.append(read) if is_held else read.continue_(),
        )
        page.goto(f"{server.url}/?open=session/{sid}")
        writes = page.locator("textarea:visible").last
        writes.fill("/skill", timeout=SHOWN)
        writes.press("Enter")
        page.get_by_text("Pour the tea").first.wait_for(timeout=SHOWN)
        is_held = False
        for read in reads:
            read.continue_()

        def shown() -> list[str]:
            """What stands in the conversation, from the top to the bottom."""
            rows = page.locator("[data-message-key]:visible").all_inner_texts()
            known = [answers[0], "Pour the tea", *answers[1:]]
            return [one for row in rows for one in known if one in row]

        order = [answers[0], "Pour the tea"]
        wait_until_sync(lambda: shown() == order, what=f"{order}")
        for number, answer in enumerate(answers[1:]):
            asks_elsewhere(f"One more, {number}")
            order.append(answer)
            wait_until_sync(lambda: answer in shown(), what=answer)
            # Once the turn is over the conversation is read again.
            page.wait_for_timeout(1000)
            assert shown() == order
        page.close()
