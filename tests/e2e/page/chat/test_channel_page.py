"""E2E journey: a person reads a channel in the chat, with its members beside it.

The dock at the bottom right belongs to the conversation: it stays left of the list
of members at every width, and is back in its corner when the list is closed. An open
window still covers the list first. A dock that gets wider and reaches over the message box
is lifted onto it, and no message moves; the room it needs comes when the person makes the
page narrower. What a creature says to the person stands out, and
the model that wrote it is beside its name, also once the creature has another one.
On a phone the channel has one line at each side, the person chooses where the faces stand,
and a long name of the session ends before the number of members.

Needs what ``test_page.py`` needs.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(120)

TEAM = """terrarium:
  name: writers
  creatures:
    - {name: Mika, base_config: ../creature, channels: {listen: [plan], can_send: [plan]}}
    - {name: Otto, base_config: ../creature, channels: {listen: [plan], can_send: [plan]}}
  channels:
    plan: {description: What we do next}
"""


WRITER = """name: writer
system_prompt: You write.
tool_format: bracket
tools: [{name: send_channel, type: builtin}]
"""

SAID = "[/send_channel]\n@@channel=plan\n@@message=%s\n[send_channel/]"
ANSWERS = [
    SAID % "@Otto I start with the sign.",
    SAID % "@human the sign is ready. Red or blue?",
    "Done.",
]

OTHER_MODEL = "openai/gpt-5.4-nano"

# Where things of a channel stand on a phone, in px: the edges of the message box and of the
# line of the day, where the text and the face of the first creature begin, and the room
# between its message and the one before, and between its name and its text.
PLACES = """() => {
  const seen = (one) => one.offsetWidth
  const all = (what) => [...document.querySelectorAll(what)].filter(seen)
  const box = (one) => one.getBoundingClientRect()
  const sides = (one) => [Math.round(box(one).left), Math.round(box(one).right)]
  const rows = all(".room-row")
  const at = rows.findIndex((row) => row.querySelector(".room-name"))
  const [name, said] = [".room-name", ".md-content"].map((what) => rows[at].querySelector(what))
  return {
    composer: sides(all(".room-composer__box")[0]),
    day: sides(all(".room-day")[0]),
    text: Math.round(box(said).left),
    face: Math.round(box(name.querySelector(".room-name-face")).left),
    speakers: Math.round(box(name).top - box(rows[at - 1].querySelector(".room-box")).bottom),
    within: Math.round(box(said).top - box(name).bottom),
  }
}"""


# What the inside of a button gets from Safari and from older Chromium.
FORMER_BUTTONS = "@layer browser { button { align-items: flex-start } }"


# What lies around a message and hides what does not fit, and was scrolled all the same.
MOVED_FRAMES = """(row) => {
  const moved = []
  for (let at = row.parentElement; at; at = at.parentElement)
    if (at.scrollTop && getComputedStyle(at).overflowY !== "auto") moved.push(at.className)
  return moved
}"""


def test_the_dock_stands_beside_the_members_of_a_channel(tmp_path, browser):
    for name, file, text in (
        ("creature", "config.yaml", WRITER),
        ("team", "terrarium.yaml", TEAM),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / file).write_text(text, encoding="utf-8")
    kt = Kt(tmp_path / "home", ANSWERS)
    with kt.serve() as server:
        session = server.post(
            "/api/sessions/active/terrarium",
            {"config_path": str(tmp_path / "team"), "pwd": str(kt.work)},
        )
        page = browser.new_page(
            viewport={"width": 1440, "height": 860}, locale="en-US", color_scheme="dark"
        )
        page.goto(f"{server.url}/?tabs=attach:{session['session_id']}&active=0")

        def box(name: str) -> dict:
            return page.locator(f"[data-test={name}]:visible").bounding_box()

        page.locator("[data-test='switch-ch:plan']:visible").click(timeout=30_000)
        page.locator("[data-test=channel-members]:visible").wait_for()

        def apart() -> bool:
            dock, members = box("v2-dock-slot"), box("channel-members")
            return 0 <= members["x"] - dock["x"] - dock["width"] < 200

        for width in (1000, 1240, 1440, 1900):
            page.set_viewport_size({"width": width, "height": 860})
            wait_until_sync(apart, what=f"the dock left of the members at {width}")

        page.locator("[data-test=v2-dock-more]").click()
        page.locator("[data-test=v2-more-agents]").click()

        def covers() -> bool:
            window = page.locator("section[data-test=v2-widget-agents]").bounding_box()
            members = box("channel-members")
            return window["x"] + window["width"] > members["x"] + 50

        wait_until_sync(covers, what="the window over the members")
        page.locator("[data-test=v2-window-close]").click()

        page.locator("[data-test=channel-members-hide]").click()
        wait_until_sync(
            lambda: 1900 - box("v2-dock-slot")["x"] - box("v2-dock-slot")["width"] < 40,
            what="the dock in the corner",
        )

        page.locator("[data-test=room-composer] textarea, textarea").last.fill(
            "@Mika we need a sign."
        )
        page.keyboard.press("Enter")
        to_you = page.locator(".room-row", has=page.locator(".kt-mention--me"))
        to_you.first.wait_for(timeout=30_000)
        # Each of them says it once, before they get another model.
        wait_until_sync(lambda: to_you.count() == 2, what="the words of both")
        assert all("Red or blue?" in said for said in to_you.all_text_contents())

        def edges() -> dict:
            """Of the last message, the message box and the dock; each a box on the screen."""
            page.wait_for_timeout(400)
            composer = page.locator("[data-test=v2-composer-area]:visible > div")
            return {
                "last": page.locator(".room-row:visible").last.bounding_box(),
                "composer": composer.bounding_box(),
                "dock": box("v2-dock-slot"),
            }

        page.set_viewport_size({"width": 1900, "height": 420})
        before = edges()
        free = (
            before["dock"]["x"] - before["composer"]["x"] - before["composer"]["width"]
        )
        assert free > 0
        dock = page.locator("[data-test=v2-dock-slot]:visible")
        for wider in (free - 1, free + 1, free + 60, free - 1):
            width = before["dock"]["width"] + wider
            dock.evaluate("(dock, width) => (dock.style.width = `${width}px`)", width)
            after = edges()
            assert after["last"] == before["last"], wider
        foot = after["dock"]["y"] + after["dock"]["height"]
        assert 0 <= after["composer"]["y"] - foot < 8
        dock.evaluate("(dock) => (dock.style.width = '')")
        page.set_viewport_size({"width": 1240, "height": 420})
        rests = edges()
        assert rests["last"]["y"] + rests["last"]["height"] <= rests["dock"]["y"]
        # The list of creatures is longer than the window: going to a message moves only the messages.
        page.set_viewport_size({"width": 1240, "height": 260})
        last = page.locator(".room-row:visible").last
        last.evaluate("(row) => row.scrollIntoView({ block: 'start' })")
        assert last.evaluate(MOVED_FRAMES) == []
        page.set_viewport_size({"width": 1900, "height": 860})
        members = f"/api/sessions/{session['session_id']}/creatures"
        [team] = server.get("/api/runtime/graph")["graphs"]
        wrote = {one["name"]: one["llm_name"] for one in team["creatures"]}

        def models_beside_names(page) -> list[str]:
            shown = page.locator("[data-test=room-model]:visible")
            return shown.evaluate_all("all => all.map((one) => one.title)")

        said_by = page.locator(".room-name:visible .room-name-button").all_inner_texts()
        assert models_beside_names(page) == [wrote[name] for name in said_by]
        for name in wrote:
            server.post(f"{members}/{name}/model", {"model": OTHER_MODEL})
        page.close()

        # The same channel on a phone.
        phone = browser.new_context(
            viewport={"width": 360, "height": 740},
            locale="en-US",
            has_touch=True,
            is_mobile=True,
        )
        page = phone.new_page()
        at = f"{server.url}/?tabs=attach:{session['session_id']}&active=0"

        def opens_the_channel() -> dict:
            page.goto(at)
            page.locator("[data-test=chat-folder]:visible").tap(timeout=30_000)
            page.get_by_role("button", name="plan").last.tap()
            page.locator(".room-row", has_text="Red or blue?").last.wait_for()
            return page.evaluate(PLACES)

        beside = opens_the_channel()
        assert set(models_beside_names(page)) == set(wrote.values()) != {OTHER_MODEL}
        assert beside["composer"] == beside["day"] == [20, 340]
        assert beside["text"] == beside["face"] == 20
        assert beside["speakers"] >= 32 > 8 >= beside["within"]
        page.goto(f"{server.url}/?open=settings/appearance")
        page.locator("[data-test=settings-room] button").last.tap(timeout=30_000)
        column = opens_the_channel()
        assert column["face"] == 20 and column["text"] > 20 + 32
        assert column["speakers"] == beside["speakers"]
        name = "[attachment: PXL_20261228_050101.jpg] and what came after it"
        at_session = f"/api/sessions/active/terrariums/{session['session_id']}"
        server.post(f"{at_session}/rename", {"name": name})
        opens_the_channel()
        page.add_style_tag(content=FORMER_BUTTONS)
        title = page.locator("[data-test=touch-title]:visible", has_text=name)
        title.wait_for(timeout=30_000)
        room = title.bounding_box()
        assert room["x"] + room["width"] <= box("touch-room-members")["x"]
        # Held, a message opens what can be done with it.
        message = page.locator(".room-row", has_text="Red or blue?").last
        message.dispatch_event("pointerdown", {"isPrimary": True, "button": 0})
        page.locator("[data-test=room-act-reply]").tap(timeout=30_000)
        page.locator(".room-composer__reply:visible").wait_for()
        phone.close()
