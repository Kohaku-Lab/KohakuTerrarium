"""E2E journey: a person connects creatures on the graph page with the mouse.

``kt serve`` runs a team of three. In a real Chromium the person pulls a line
from port to port, changes and cuts one on its card, talks to a creature inside
its node, sees on its card that it waits for an answer, moves it, zooms, loads the page again, does the same with a finger on
a small screen, talks on in the other views, makes the page larger and stops the session from the
canvas. After every step each line on the page ends in the middle of two ports,
and the server has exactly the connections the page draws. Then others join a team,
which keeps its name.

Needs what ``test_page.py`` needs.
"""

import json
import re

import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.browser.message_box import has_two_rows
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000

TEAM = """terrarium:
  name: writers
  creatures:
    - name: Mika
      base_config: ../creature
      channels: {listen: [], can_send: [plan]}
    - name: Otto
      base_config: ../creature
      output_wiring: [{to: Ren, prompt: Check this}]
      channels: {listen: [plan], can_send: []}
    - name: Ren
      base_config: ../creature
      channels: {listen: [plan], can_send: []}
  channels:
    plan: {description: What we do next}
"""

# For every line: the ports nearest to its two ends, and how far away they are on the screen.
LINES = """() => {
  const ports = [...document.querySelectorAll("[data-port]")].map((e) => {
    const r = e.getBoundingClientRect()
    const node = e.closest(".vue-flow__node").dataset.id.split(":").pop()
    return { node, port: e.dataset.port, x: r.x + r.width / 2, y: r.y + r.height / 2 }
  })
  return [...document.querySelectorAll(".vue-flow__edge-path")].map((path) => {
    const m = path.getScreenCTM()
    return [0, path.getTotalLength()].map((at) => {
      const p = path.getPointAtLength(at).matrixTransform(m)
      const away = (o) => Math.hypot(o.x - p.x, o.y - p.y)
      const near = ports.reduce((a, b) => (away(b) < away(a) ? b : a))
      return { node: near.node, port: near.port, away: away(near) }
    })
  })
}"""

# A point of the page in the middle of the line whose id has the given part.
ON_LINE = """(part) => {
  const line = [...document.querySelectorAll(".vue-flow__edge")].find((e) => e.dataset.id.includes(part))
  const path = line.querySelector(".vue-flow__edge-path")
  const p = path.getPointAtLength(path.getTotalLength() / 2).matrixTransform(path.getScreenCTM())
  return [p.x, p.y]
}"""

# A point of the page where two lines lie on each other, away from the nodes.
ON_TWO = """() => {
  const ways = [...document.querySelectorAll(".vue-flow__edge-path")].map((path) => {
    const at = (i) => path.getPointAtLength(i).matrixTransform(path.getScreenCTM())
    return Array.from({ length: path.getTotalLength() }, (_, i) => at(i))
  })
  for (const way of ways)
    for (const p of way) {
      const near = (o) => o !== way && o.some((q) => Math.hypot(q.x - p.x, q.y - p.y) < 0.3)
      const top = document.elementFromPoint(p.x, p.y)
      if (top?.closest(".vue-flow__edge") && ways.some(near)) return [p.x, p.y]
    }
}"""

PATHS = """() => [...document.querySelectorAll(".vue-flow__edge-path")].map((e) => e.getAttribute("d"))"""

# Height of a letter of a chat in a node, on the screen.
WORDS = """(e) => parseFloat(getComputedStyle(e).fontSize) * e.getBoundingClientRect().width / e.offsetWidth"""

WRITER = """name: writer
system_prompt: You write.
tool_format: bracket
tools: [{name: ask, type: builtin}, {name: canvas, type: builtin}]
"""

# How large an opened node is drawn, and whether it is in the picture and beside the zoom buttons.
OPENED = """() => {
  const node = document.querySelector("[data-test=graph-opened]").closest(".vue-flow__node")
  const [box, view, buttons] = [node, node.closest(".vue-flow"), document.querySelector(".vue-flow__controls")]
    .map((e) => e.getBoundingClientRect())
  const apart = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top
  const inside = box.left >= view.left && box.right <= view.right && box.top >= view.top && box.bottom <= view.bottom
  return { zoom: box.width / node.offsetWidth, inside, free: apart(box, buttons) }
}"""

JOINS = {"say": "in", "out": "hear", "give": "take"}

# The first line in the view of a conversation, and where it stands there in px of its own.
READS = """(chat) => {
  const view = chat.querySelector(".kt-transcript-viewport")
  const { top, width } = view.getBoundingClientRect()
  const line = [...view.querySelectorAll("p")].find((p) => p.getBoundingClientRect().top >= top)
  const px = width / view.offsetWidth
  return [line.textContent, Math.round((line.getBoundingClientRect().top - top) / px)]
}"""


def member(creature: str) -> tuple:
    """The one line of a creature in the channel, whether it speaks, hears or both."""
    return "plan", creature


def answer(source: str, target: str) -> tuple:
    return "answer", source, target


def _has(graph: dict) -> set:
    """The lines the connections of a session on the server come to."""
    names = {c["creature_id"]: c["name"] for c in graph["creatures"]}
    lines = {
        member(c["name"])
        for c in graph["creatures"]
        if "plan" in {*c["send_channels"], *c["listen_channels"]}
    }
    for wire in graph["output_edges"]:
        to = wire.get("to_creature_id") or wire["to"]
        lines.add(answer(names.get(wire["from"], wire["from"]), names.get(to, to)))
    return lines


def _middle(box: dict) -> tuple[float, float]:
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def test_a_person_connects_creatures_on_the_graph(tmp_path, browser):
    for name, text in {
        "creature/config.yaml": WRITER,
        "team/terrarium.yaml": TEAM,
    }.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text(text, encoding="utf-8")
    kt = Kt(
        tmp_path / "home",
        [
            {"match": "How long", "response": "One page is enough."},
            {
                "match": "Tell it all",
                "response": "\n\n".join(f"Part {n} of the story." for n in range(90)),
            },
            {
                "match": "Which colour",
                "response": "[/ask]\n@@title=Red or blue?\n@@wait=true\n[ask/]",
            },
            {
                "match": "Draw us a map",
                "response": "[/canvas]\n@@action=make\n@@kind=page\n@@title=Map\n"
                "@@content=<html><body>Here</body></html>\n[canvas/]",
            },
            {"response": "Blue it is."},
        ],
    )
    errors, chats, late = [], [], []
    beats = {"heard": True}

    def changes(ws):
        """The slow look for changes, which can be kept from the page."""
        up = ws.connect_to_server()

        def pass_on(frame):
            if beats["heard"] or json.loads(frame)["type"] != "changed":
                ws.send(frame)
            else:
                late.append(lambda: ws.send(frame))

        up.on_message(pass_on)

    def hear():
        """The page gets the changes that were kept from it, and those that come."""
        beats["heard"] = True
        while late:
            late.pop(0)()

    def graph():
        (only,) = server.get("/api/runtime/graph")["graphs"]
        return only

    def creature(name):
        graphs = server.get("/api/runtime/graph")["graphs"]
        return next(c for g in graphs for c in g["creatures"] if c["name"] == name)

    def node(name):
        return page.locator(f'.vue-flow__node[data-id$="{name}"]')

    def port(name, which):
        return _middle(node(name).locator(f"[data-port={which}]").bounding_box())

    def pull(start, end, *, drop=True):
        """Pull with the mouse; what the page says letting go will do."""
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(start[0] + 9, start[1] + 9, steps=3)
        page.mouse.move(*end, steps=6)
        said = page.locator("[data-test=graph-pull-words]")
        words = said.inner_text() if said.count() else ""
        if not drop:
            page.keyboard.press("Escape")
        page.mouse.up()
        return words

    def say(name, text):
        node(name).locator("textarea").fill(text)
        node(name).locator("textarea").press("Enter")

    def late_chat(ws):
        """The first connection of a chat takes a while to open."""
        if not chats:
            page.wait_for_timeout(2000)
        chats.append(ws)
        ws.connect_to_server()

    def drawn():
        """The lines on the page, every one between the middles of two ports that fit."""
        found = set()
        for start, end in page.evaluate(LINES):
            assert max(start["away"], end["away"]) < 1, (start, end)
            assert JOINS[start["port"]] in (end["port"], "in"), (start, end)
            nodes = start["node"], end["node"]
            if start["port"] == "give":
                found.add(answer(*nodes))
            else:
                found.add(member(next(n for n in nodes if n != "plan")))
        return found

    def shows(expected, step):
        def same():
            lines = page.locator(".vue-flow__edge").count()
            return lines == len(expected) and _has(graph()) == expected

        wait_until_sync(same, what=f"{step}: {expected}", timeout=20)
        page.wait_for_timeout(300)
        assert drawn() == expected, step

    def drag(start, by, step):
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(start[0] + by[0], start[1] + by[1], steps=6)
        shows(now, step)
        lines = page.evaluate(PATHS)
        page.mouse.up()
        page.wait_for_timeout(300)
        assert page.evaluate(PATHS) == lines, f"lines jump at the end: {step}"

    def start(kind, folder, **more):
        body = {"config_path": str(tmp_path / folder), "pwd": str(kt.work), **more}
        made = server.http.post(f"/api/sessions/active/{kind}", json=body)
        assert made.status_code < 300, made.text
        return made.json()

    # A server that other machines may join; none does.
    lab = ("--mode", "lab-host", "--lab-bind", f"127.0.0.1:{free_port()}")
    with kt.serve(*lab, "--lab-token", "for-this-test") as server:
        start("terrariums", "team")
        # Before anything is said the team has its own name, in the Lab, the list beside
        # it and its tab.
        look = browser.new_page(
            viewport={"width": 1440, "height": 900}, locale="en-US", color_scheme="dark"
        )
        look.on("pageerror", lambda error: errors.append(str(error)))
        look.goto(server.url)
        in_lab = look.locator("[data-test=lab-tile-name]")
        in_lab.wait_for(timeout=SHOWN)
        assert in_lab.inner_text() == "writers"
        look.locator("[data-test=rail-view-running]").click()
        in_rail = look.locator("[draggable]", has_text="writers")
        in_rail.get_by_text("writers", exact=True).wait_for(timeout=SHOWN)
        look.locator("[data-test=lab-tile-open]").click()
        its_tab = look.locator("[data-tab-id^='attach:']")
        its_tab.get_by_text("writers", exact=True).wait_for(timeout=SHOWN)

        # The browser's Back and Forward lead through what was opened, in that order, also
        # after a reload. A search that was opened and closed is no step.
        talk = look.locator("[data-test=v2-tab-status]:visible")
        settings = look.locator("[data-settings-nav]:visible")
        talk.wait_for(timeout=SHOWN)
        look.locator("[data-test=rail-settings]").click()
        settings.wait_for(timeout=SHOWN)
        look.keyboard.press("Control+k")
        look.locator("[data-test=palette-input]").wait_for(timeout=SHOWN)
        look.keyboard.press("Escape")
        look.locator("[data-test=palette-input]").wait_for(state="hidden")
        look.wait_for_timeout(300)
        for go, there in (
            (look.go_back, talk),
            (look.go_back, in_lab),
            (look.go_forward, talk),
            (look.reload, talk),
            (look.go_forward, settings),
            (look.go_back, talk),
            (look.go_back, in_lab),
        ):
            go()
            there.wait_for(timeout=SHOWN)
        assert look.evaluate("location.href").rstrip("/") == server.url.rstrip("/")

        # What lies over the conversation goes first, and a message not sent yet stays.
        # A pearl opens by itself, also one made before the page has read which there are.
        held = []
        look.route(re.compile(r"/pearls(\?|$)"), held.append)
        look.go_forward()
        talk.wait_for(timeout=SHOWN)
        box = look.locator(".kt-chat-composer textarea:visible")
        box.fill("Draw us a map")
        box.press("Enter")
        look.get_by_text("Blue it is.").first.wait_for(timeout=SHOWN)
        for asked in held:
            asked.continue_()
        look.unroute_all()
        look.locator("[data-test=pearl-viewer]:visible").wait_for(timeout=SHOWN)
        box.fill("not sent yet")
        look.locator("[data-test=canvas-more]:visible").click()
        look.locator("[data-test=canvas-fullscreen]").click()
        full = look.locator("[data-test=app-frame-exit]:visible")
        window = look.locator(".kt-v2-window")
        full.wait_for(timeout=SHOWN)
        look.go_back()
        full.wait_for(state="hidden")
        look.locator("[data-test=v2-dock-canvas]").click()
        window.wait_for(timeout=SHOWN)
        look.wait_for_timeout(300)
        look.go_back()
        window.wait_for(state="hidden")
        assert box.input_value() == "not sent yet"
        look.go_back()
        in_lab.wait_for(timeout=SHOWN)
        look.go_forward()
        box.wait_for(timeout=SHOWN)
        assert box.input_value() == "not sent yet"
        # One that was left open does not cut off the way forward.
        look.locator("[data-test=v2-dock-canvas]").click()
        window.wait_for(timeout=SHOWN)
        look.locator("[data-test=rail-settings]").click()
        settings.wait_for(timeout=SHOWN)
        look.wait_for_timeout(300)
        for go, there in ((look.go_back, box), (look.go_forward, settings)):
            go()
            there.wait_for(timeout=SHOWN)
            look.wait_for_timeout(300)

        # In the graph inside a session of the Lab, Esc in the chat of a node leaves the page
        # as it is, and a command written there opens its window in the session's own chat.
        for there in (box, in_lab):
            look.go_back()
            there.wait_for(timeout=SHOWN)
            look.wait_for_timeout(300)
        look.locator("[data-test=lab-tile-more]").click()
        look.get_by_role("menuitem", name="Look inside").click()
        inside = look.locator("[data-test=lab-focus]")
        inside.locator('.vue-flow__node[data-id$="mika" i] .kt-graph-head').click(
            position={"x": 30, "y": 10}, timeout=SHOWN
        )
        in_node = inside.locator("[data-test=graph-node-chat]")
        in_node.locator("textarea").wait_for(timeout=SHOWN)
        in_node.click(position={"x": 8, "y": 8})
        look.keyboard.press("Escape")
        look.wait_for_timeout(300)
        assert in_node.is_visible(), "Esc in a node's chat left the graph"
        in_node.locator("textarea").fill("/memory")
        in_node.get_by_role("option", name="/memory").first.wait_for(timeout=SHOWN)
        in_node.locator("textarea").press("Enter")
        window.wait_for(timeout=SHOWN)
        assert not inside.is_visible()
        look.wait_for_timeout(300)
        look.go_back()
        window.wait_for(state="hidden")
        assert box.is_visible(), "Back left the session, not the window"
        look.close()

        page = browser.new_page(viewport={"width": 1500, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route_web_socket(re.compile(r"/ws/changes"), changes)
        page.route_web_socket(re.compile(r"/ws/sessions/.*/chat"), late_chat)
        page.goto(server.url)
        page.locator("[data-test=lab-graph-all]").click(timeout=SHOWN)
        node("Mika").wait_for(timeout=SHOWN)
        now = {member("Mika"), member("Otto"), member("Ren"), answer("Otto", "Ren")}
        shows(now, "opened")
        # What was said first is its name now, here as in the lists.
        picked = page.locator("#graph-scope option:nth-child(2)")
        wait_until_sync(lambda: picked.inner_text().startswith("Draw us a map "))
        places = {name: node(name).bounding_box() for name in ("Mika", "Otto", "Ren")}

        # Onto a card, which has one port that fits.
        words = pull(port("Mika", "give"), _middle(node("Otto").bounding_box()))
        assert "Mika" in words and "Otto" in words, words
        now.add(answer("Mika", "Otto"))
        shows(now, "dropped on a card")

        # A port that does not fit takes nothing, and Esc lets go.
        assert pull(port("Otto", "give"), port("plan", "out")) == ""
        assert pull(port("Ren", "give"), port("Mika", "take"), drop=False)
        shows(now, "nothing dropped")

        # One port clicked, then the other: who hears a channel now speaks there too.
        page.mouse.click(*port("Ren", "say"))
        page.mouse.click(*port("plan", "in"))
        wait_until_sync(
            lambda: "plan" in creature("Ren")["send_channels"],
            what="Ren speaks in the channel",
            timeout=20,
        )
        assert "plan" in creature("Ren")["listen_channels"]
        shows(now, "clicked")
        kept = {name: node(name).bounding_box() for name in places}
        assert kept == places, "connecting moved a card"

        # Lines that lie on each other are taken one after the other.
        card = page.locator("[data-test=graph-place-card]")
        both, taken = page.evaluate(ON_TWO), []
        for _ in range(2):
            page.mouse.click(*both)
            taken.append(card.inner_text())
        assert taken[0] != taken[1], "only the line on top can be clicked"
        page.keyboard.press("Escape")
        card.wait_for(state="hidden", timeout=SHOWN)

        # A line opens its card, which stays while the line is changed, and cuts it.
        page.mouse.click(*page.evaluate(ON_LINE, ":Otto:wire"))
        card.get_by_role("button", name="ping").click()
        wait_until_sync(
            lambda: [
                (w["with_content"], w["prompt"])
                for w in graph()["output_edges"]
                if w["from"] == creature("Otto")["creature_id"]
            ]
            == [(False, "Check this")],
            what="the line only pings and keeps its prompt",
            timeout=20,
        )
        page.wait_for_timeout(1500)
        card.get_by_role("button", name="Disconnect").click()
        now.remove(answer("Otto", "Ren"))
        shows(now, "disconnected")
        card.wait_for(state="hidden", timeout=SHOWN)

        # A creature opens where it is, is talked to there, and shows its details.
        # A hand slips a little while it clicks.
        x, y = _middle(node("Otto").locator(".kt-graph-head").bounding_box())
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 3, y)
        page.mouse.up()
        say("Otto", "How long should it be?")
        assert not chats, "said after the chat was connected"
        node("Otto").get_by_text("One page is enough.").wait_for(timeout=SHOWN)
        shows(now, "opened a creature")
        assert node("Otto").bounding_box()["height"] > places["Otto"]["height"] * 2
        node("Otto").locator("[data-test=graph-opened-details]").click()
        node("Otto").get_by_role("button", name="Remove creature").wait_for()
        node("Otto").locator("[data-test=graph-opened-chat]").click()

        # Its card says at once that it waits for an answer, and that it has one.
        head = node("Otto").locator(".kt-graph-head")
        head.get_by_text("idle").wait_for(timeout=SHOWN)
        beats["heard"] = False
        say("Otto", "Which colour?")
        head.get_by_text("waits for you").wait_for(timeout=SHOWN)
        # Closed again, it is found by the count of those that wait, which the server tells.
        hear()
        node("Otto").locator("[data-test=graph-opened-close]").click()
        page.locator("[data-test=graph-asks-next]").click()
        beats["heard"] = False
        reply = node("Otto").locator("[data-test=question-words]")
        reply.fill("Blue")
        reply.press("Enter")
        node("Otto").get_by_text("Blue it is.").wait_for(timeout=SHOWN)
        head.get_by_text("idle").wait_for(timeout=SHOWN)
        page.locator("[data-test=graph-asks-next]").wait_for(state="hidden")
        hear()
        shows(now, "answered a question")

        drag(
            _middle(node("Otto").locator("[data-test=graph-node-size]").bounding_box()),
            (50, -40),
            "while sizing",
        )
        # Text that is selected neither keeps the node large nor a line in its port.
        chat = node("Otto").locator(".kt-graph-chat")
        page.evaluate("getSelection().selectAllChildren(document.body)")
        large = node("Otto").bounding_box()
        drag(
            _middle(node("Otto").locator("[data-test=graph-node-size]").bounding_box()),
            (-120, -90),
            "while sizing with text selected",
        )
        small = node("Otto").bounding_box()
        assert large["width"] - small["width"] > 100, "the node stays large"
        assert large["height"] - small["height"] > 70, "the node stays large"

        # A chat that is read far up keeps its line and what is attached to its draft while
        # the other views, the Lab and another chat of the session are looked at.
        say("Otto", "Tell it all")
        node("Otto").get_by_text("Part 89 of the story.").wait_for(timeout=SHOWN)
        page.locator(".vue-flow__controls-fitview").click()
        page.wait_for_timeout(500)
        node("Mika").locator(".kt-graph-head").click(position={"x": 30, "y": 10})
        node("Mika").locator("textarea").wait_for(timeout=SHOWN)
        chat.locator("input[type=file]").last.set_input_files(
            {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"Blue"}
        )
        kept = page.locator(".vue-flow__node").get_by_text("notes.txt")
        kept.wait_for(timeout=SHOWN)
        node("Mika").locator("[data-test=graph-opened-close]").click()
        page.locator(".vue-flow__controls-fitview").click()
        page.wait_for_timeout(500)
        chat.locator(".kt-transcript-viewport").hover()
        page.mouse.wheel(0, -900)
        page.wait_for_timeout(1500)
        at = chat.evaluate(READS)
        assert at[0] != "Part 89 of the story.", at
        for view in ("Flow", "Network") * 2:
            page.get_by_role("radio", name=view).click()
            node("Otto").locator(".kt-graph-chat").wait_for(timeout=SHOWN)
            page.wait_for_timeout(500)
            page.evaluate("getSelection().selectAllChildren(document.body)")
            x, y = port("Otto", "give")
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 60, y + 40, steps=8)
            pulled = page.locator(".vue-flow__connection, [data-test=graph-pull-words]")
            assert pulled.count(), f"no line from a port in {view}"
            page.mouse.move(x, y, steps=4)
            page.mouse.up()
            page.keyboard.press("Escape")
        to_lab = page.locator("[data-test=lab-graph-all]")
        tile = page.locator("[data-test=lab-tile-open]").first
        focused = "tile => { tile.focus(); return document.activeElement === tile }"
        assert not tile.evaluate(focused), "the keys reach what lies under the graph"
        to_lab.click()
        page.locator("[data-test=lab-graph]").wait_for(state="hidden")
        assert tile.evaluate(focused)
        to_lab.click()
        kept.wait_for(timeout=SHOWN)
        page.wait_for_timeout(1500)
        where = chat.evaluate(READS)
        assert where[0] == at[0] and abs(where[1] - at[1]) <= 3, (at, where)
        node("Otto").get_by_role("button", name="Remove notes.txt").click()

        # The page loaded again shows the same line, in the node and in the Chat tab.
        def reads_on(shown, line):
            page.reload()
            shown.get_by_text("Part 89 of the story.").wait_for(state="attached")
            page.wait_for_timeout(1500)
            there = shown.evaluate(READS)
            assert there[0] == line[0] and abs(there[1] - line[1]) <= 3, (line, there)

        reads_on(chat, chat.evaluate(READS))
        to_lab.click()
        tile.click()
        whole = page.locator("[data-test=v2-chat-column-host]")
        rail = page.locator("[data-test=conversation-rail]:visible")
        rail.locator("[data-test^=switch-]").filter(has_text="Otto").click()
        whole.get_by_text("Part 89 of the story.").wait_for(timeout=SHOWN)
        whole.locator(".kt-transcript-viewport").hover()
        page.mouse.wheel(0, -700)
        page.wait_for_timeout(1500)
        reads_on(whole, whole.evaluate(READS))
        page.locator("[data-test=rail-nav-lab]").click()
        to_lab.click()
        node("Otto").locator(".kt-graph-chat").wait_for(timeout=SHOWN)
        chat.locator(".kt-transcript-viewport").evaluate("view => (view.scrollTop = 0)")

        # Chats in nodes have a size of their own, smaller than that of the Chat tab.
        words = chat.get_by_text("One page is enough.")
        first = words.evaluate(WORDS)
        node("Otto").locator("[data-test=text-size-graphChat]").click()
        page.locator("[data-test=text-size-larger]").click()
        assert words.evaluate(WORDS) > first
        for _ in range(2):
            page.locator("[data-test=text-size-smaller]").click()
        page.keyboard.press("Escape")
        assert words.evaluate(WORDS) < first
        tab = page.locator("[data-test=graph-opened-chat]")
        share = words.evaluate(WORDS) / tab.evaluate(WORDS)
        shows(now, "sized the text")
        drag(
            _middle(node("Mika").locator(".kt-graph-head").bounding_box()),
            (90, 30),
            "while moving",
        )
        page.mouse.move(places["Mika"]["x"] - 200, places["Mika"]["y"])
        page.mouse.wheel(0, 240)
        page.wait_for_timeout(400)
        shows(now, "zoomed")
        search = page.locator("#graph-search")
        search.fill("ren")
        search.press("Enter")
        page.locator(".vue-flow__node.selected").get_by_text("Ren").wait_for()
        search.press("Escape")
        assert search.input_value() == ""
        assert not search.evaluate("box => box === document.activeElement")

        # The session that was picked is still picked after a reload, and a
        # conversation that was open in its node is open again.
        scope = page.locator("#graph-scope")
        scope.select_option(index=1)
        page.reload()
        chat = node("Otto").locator("[data-test=graph-node-chat] textarea")
        chat.wait_for(timeout=SHOWN)
        assert not chat.evaluate("box => box === document.activeElement")
        node("Otto").locator("[data-test=graph-opened-close]").click()
        shows(now, "loaded again")
        label = scope.evaluate("box => box.selectedOptions[0].text")
        assert label.startswith("Draw us a map "), label
        scope.select_option(index=0)
        shows(now, "all sessions again")

        # A finger on a small screen, with the desktop layout: it pulls a line,
        # and what it opens is as wide as the screen can show.
        desk = page
        phone = browser.new_page(
            viewport={"width": 390, "height": 844}, locale="en-US", has_touch=True
        )
        phone.goto(server.url)
        its_row = phone.locator("[data-test=lab-headline]")
        its_row.wait_for(timeout=SHOWN)
        assert its_row.inner_text() == "Draw us a map"
        # Its own drawing of the graph: a tap on a creature leads to its connections and its chat.
        phone.on("pageerror", lambda error: errors.append(str(error)))

        def tap(name):
            phone.locator(f"[data-test={name}]:visible").tap(timeout=SHOWN)

        def linked():
            """Whether Ren listens in the channel, and all connections there are."""
            return "plan" in creature("Ren")["listen_channels"], _has(graph())

        for name in (
            "lab-headline",
            "touch-session-title",
            "inside-graph",
            "graph-creature-Ren",
        ):
            tap(name)
        assert phone.locator("[data-test^=graph-creature-]:visible").count() == 3
        assert "Ren" in phone.locator("[data-test=graph-picked]").inner_text()
        tap("graph-links")
        with_answer = {*now, answer("Ren", "Mika")}
        for name, expected in (
            ("links-listen-plan", (False, now)),
            ("links-listen-plan", (True, now)),
            ("links-wire-Mika", (True, with_answer)),
            ("links-wire-Mika", (True, now)),
        ):
            tap(name)
            wait_until_sync(
                lambda: linked() == expected, what=f"{name}: {expected}", timeout=20
            )
        phone.go_back()
        tap("graph-view-list")
        assert "Mika → Otto" in phone.locator("[data-test=graph-words]").inner_text()
        tap("graph-view-map")
        tap("graph-chat")
        field = phone.locator("[data-test=touch-main] textarea:visible")
        field.wait_for(timeout=SHOWN)
        opened = phone.locator("[data-test=touch-session-state]")
        assert "Ren" in opened.inner_text()
        # The box of a team has two rows too; the others are in its folder.
        has_two_rows(phone)
        tap("chat-folder")
        phone.locator("[data-test^=folder-tab-]", has_text="Mika").tap(timeout=SHOWN)
        opened.get_by_text("Mika").wait_for(timeout=SHOWN)
        phone.close()
        # A tablet has room for the graph itself: a tap opens a creature's own chat in it,
        # whose model button is about that creature.
        tablet = browser.new_context(
            viewport={"width": 1270, "height": 627},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
        )
        page = tablet.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.locator("[data-test=lab-graph]:visible").tap(timeout=SHOWN)
        node("Otto").locator(".kt-graph-head").tap(timeout=SHOWN)
        model = node("Otto").locator("[data-test=phone-model-chip]")
        model.wait_for(timeout=SHOWN)
        assert "Otto" in model.inner_text()
        shows(now, "opened on a tablet")
        wait_until_sync(
            lambda: page.evaluate(OPENED)["free"],
            what="the chat beside the zoom buttons",
        )
        node("Otto").get_by_title("More actions").first.tap()
        page.get_by_role("menuitem", name="Make a creature of this").wait_for()
        tablet.close()
        small = browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
        )
        small.add_init_script(
            "localStorage.setItem('kt.density.override', 'desktop');"
            "localStorage.setItem('kt.rail.collapsed', '1')"
        )
        page = small.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)
        page.locator("[data-test=lab-graph-all]").tap(timeout=SHOWN)
        node("Mika").wait_for(timeout=SHOWN)
        shows(now, "opened on a small screen")
        screen = small.new_cdp_session(page)

        def fingers(*ways):
            """Each comes down at the first place of its way, slides over the others and lifts."""
            kinds = ["touchStart"] + ["touchMove"] * (len(ways[0]) - 1)
            for kind, places in zip(kinds, zip(*ways)):
                touches = [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(places)]
                screen.send(
                    "Input.dispatchTouchEvent", {"type": kind, "touchPoints": touches}
                )
            screen.send(
                "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}
            )

        # It comes down beside the port, which is much smaller than a finger.
        (x, y), end = port("Ren", "give"), port("Mika", "take")
        side = node("Ren").locator("[data-port=give]").get_attribute("data-side")
        x, y = (x, y + 22) if side == "bottom" else (x + 22, y)
        fingers([(x, y), ((x + end[0]) / 2, (y + end[1]) / 2), end])
        now.add(answer("Ren", "Mika"))
        shows(now, "pulled with a finger")
        # A finger never lifts exactly where it came down.
        head = node("Otto").locator(".kt-graph-head").bounding_box()
        x, y = head["x"] + 40, head["y"] + 12
        fingers([(x, y), (x + 0.3, y)])
        node("Otto").locator("textarea").wait_for(timeout=SHOWN)
        shows(now, "opened with a finger")
        opened = node("Otto").bounding_box()
        assert opened["x"] >= 0 and opened["x"] + opened["width"] <= 390, opened
        zoom_buttons = page.locator(".vue-flow__controls")
        assert not zoom_buttons.is_visible(), "the zoom buttons lie over the chat"
        words_px = page.evaluate(
            """() => { const e = document.querySelector(".kt-graph-opened textarea")
            const m = e.getBoundingClientRect().width / e.offsetWidth
            return parseFloat(getComputedStyle(e).fontSize) * m }"""
        )
        assert words_px > 11, "the chat is too small to read"
        node("Otto").locator("[data-test=graph-opened-close]").tap()
        zoom_buttons.wait_for(timeout=SHOWN)
        # A finger takes a creature by its place on the card, and it stays there.
        page.get_by_title("Fit to view").tap()
        page.wait_for_timeout(400)
        before = node("Otto").bounding_box()
        x, y = _middle(before)
        fingers([(x + 5 * i, y + 5 * i) for i in range(9)])
        page.wait_for_timeout(300)
        after = node("Otto").bounding_box()
        gone = (after["x"] - before["x"], after["y"] - before["y"])
        assert all(abs(way - 40) < 3 for way in gone), f"it trails the finger: {gone}"
        # Two fingers zoom the graph, also when both come down on creatures.
        before = after
        (ax, ay), (bx, by) = _middle(before), _middle(node("Mika").bounding_box())
        dx, dy = (ax - bx) / 6, (ay - by) / 6
        apart = [(ax + dx * i, ay + dy * i) for i in range(3)]
        fingers(apart, [(bx - dx * i, by - dy * i) for i in range(3)])
        page.wait_for_timeout(300)
        after = node("Otto").bounding_box()
        assert after["width"] > before["width"] * 1.3, "two fingers do not zoom"
        assert not page.locator("[data-test=graph-opened]").count()
        shows(now, "zoomed with two fingers")
        # Dropped partly on another, a creature lies on top and takes its own taps, whichever it is.
        page.get_by_title("Fit to view").tap()
        page.wait_for_timeout(400)
        for name, other in (("Otto", "Mika"), ("Mika", "Otto")):
            was, lies = node(name).bounding_box(), node(other).bounding_box()
            x, y = was["x"] + was["width"] / 8, was["y"] + was["height"] / 4
            dx, dy = lies["x"] - was["x"], lies["y"] - was["y"] + lies["height"] / 1.5
            fingers([(x + dx * i / 8, y + dy * i / 8) for i in range(9)])
            page.wait_for_timeout(300)
            gone = node(name).bounding_box()
            assert abs(gone["y"] - was["y"] - dy) < 3, f"{name} was not taken"
            on_top = """(e) => { const r = e.getBoundingClientRect()
                return [0.25, 0.5, 0.75].every((part) => e.contains(document.elementFromPoint(
                    r.x + r.width * part, r.y + r.height / 5))) }"""
            assert node(name).evaluate(on_top), f"{name} was dropped under {other}"
        # A group opens under the finger, and nothing in it is left faint.
        page.locator("#graph-group-by").select_option("session")
        page.get_by_title("Collapse group").first.wait_for(timeout=SHOWN)
        page.wait_for_timeout(400)
        page.get_by_title("Fit to view").tap()
        page.wait_for_timeout(400)
        page.get_by_title("Collapse group").first.tap()
        page.get_by_title("Expand group").tap()
        page.get_by_title("Expand group").wait_for(state="detached")
        page.wait_for_timeout(400)
        assert not page.locator(".kt-graph-creature.opacity-25").count()
        page.locator("#graph-group-by").select_option("auto")
        small.close()
        page = desk
        shows(now, "back on the desktop")

        # A button that has nothing to do says so.
        page.get_by_title("Fit to view").click()
        page.wait_for_timeout(400)
        page.get_by_title("Fit to view").click()
        page.get_by_text("The view is fitted already").wait_for(timeout=SHOWN)

        # The picture the network view is left with is there again after the others.
        moved = "() => getComputedStyle(document.querySelector('%s')).transform"
        moved %= ".vue-flow__transformationpane"
        page.locator(".vue-flow__controls-zoomin").click()
        page.wait_for_timeout(500)
        left = page.evaluate(moved)

        # In every other view a click opens the same conversation below the head
        # of the creature, which stays as it is, and a line opens its card.
        for view, place, line in (
            ("Flow", '.vue-flow__node[data-id$="Otto"]', None),
            (
                "Spawn tree",
                '.vue-flow__node[data-id$="Otto"]',
                ".kt-graph-chiplet--wire",
            ),
            ("Bus", '[data-node$="Otto"]', ".kt-bus-wirechip"),
        ):
            page.get_by_role("radio", name=view).click()
            head = page.locator(place).locator(".kt-graph-head")
            head.wait_for(timeout=SHOWN)
            page.wait_for_timeout(500)
            if view == "Flow":
                # Its lines run from port to port as well, whichever way work goes.
                runs = page.evaluate(LINES)
                assert runs and max(end["away"] for ends in runs for end in ends) <= 2
                joined = {tuple(end["port"] for end in ends) for ends in runs}
                assert joined == {("say", "hear"), ("give", "take")}, runs
            closed = head.bounding_box()
            head.dblclick(position={"x": 40, "y": 12})
            words = page.locator(place).get_by_text("One page is enough.")
            words.wait_for(timeout=SHOWN)
            page.wait_for_timeout(300)
            kept = words.evaluate(WORDS) / tab.evaluate(WORDS)
            assert abs(kept - share) < 0.03, f"the size of the text is lost in {view}"
            opened = head.bounding_box()
            zoom = page.locator(place).evaluate(
                "e => e.getBoundingClientRect().width / e.offsetWidth"
            )
            assert opened["height"] <= closed["height"] * max(zoom, 1) + 1, view
            # The pointer rests on the open chat; the other creatures stay readable.
            page.locator("[data-test=graph-opened]").hover()
            page.wait_for_timeout(300)
            assert page.evaluate(
                """() => [...document.querySelectorAll('.kt-graph-creature')]
                    .every((e) => getComputedStyle(e).opacity === '1')"""
            ), view
            if line:
                page.locator(line).first.click()
                card.get_by_role("button", name="Disconnect").wait_for(timeout=SHOWN)
            close = page.locator("[data-test=graph-opened-close]")
            close.click()
            if view == "Flow":
                # The keys belong to the canvas again.
                page.keyboard.press("Enter")
                close.click(timeout=SHOWN)

        page.get_by_role("radio", name="Network").click()
        node("Otto").wait_for(timeout=SHOWN)
        page.wait_for_timeout(700)
        assert page.evaluate(moved) == left, "the picture was moved"
        page.get_by_title("Fit to view").click()
        page.wait_for_timeout(400)
        shows(now, "back in the network view")

        # In a page made larger the creature stays under the pointer, and so does a line.
        resize = "(zoom) => localStorage.setItem('kt-desktop-zoom', zoom)"
        for zoom in (1.5, 1):
            page.evaluate(resize, zoom)
            page.reload()
            node("Otto").wait_for(timeout=SHOWN)
            page.get_by_title("Fit to view").click()
            page.wait_for_timeout(500)
            assert page.evaluate("document.documentElement.currentCSSZoom") == zoom
            head = node("Mika").locator(".kt-graph-head")
            was, (x, y) = node("Mika").bounding_box(), _middle(head.bounding_box())
            pull((x, y), (x + 40, y + 30))
            page.wait_for_timeout(300)
            now_at = node("Mika").bounding_box()
            moved_by = (now_at["x"] - was["x"], now_at["y"] - was["y"])
            assert moved_by == pytest.approx((40, 30), abs=2.5), zoom
            said = pull(port("Otto", "give"), port("Ren", "take"), drop=False)
            assert "Ren" in said, zoom
            shows(now, f"at the size {zoom}")

        # A click in the Bus puts a creature of another session on the channel, as a
        # line pulled to it does.
        page.get_by_role("radio", name="Bus").click()
        alone = server.http.post(
            "/api/sessions/active/agents",
            json={"config_path": str(tmp_path / "creature"), "pwd": str(kt.work)},
        )
        assert alone.status_code < 300, alone.text
        cell = page.locator('.kt-bus-cell[title^="writer · plan: not a member"]')
        assert "become one session" in cell.get_attribute("title", timeout=SHOWN)
        cell.click()
        wait_until_sync(
            lambda: len(server.get("/api/runtime/graph")["graphs"]) == 1
            and "plan" in creature("writer")["listen_channels"],
            what="the two sessions are one and the creature hears the channel",
            timeout=20,
        )
        page.get_by_role("radio", name="Network").click()
        node("Otto").wait_for(timeout=SHOWN)

        # The session is stopped from the empty canvas, at once: no creature works.
        canvas = page.locator(".kt-graph-canvas").bounding_box()
        page.mouse.click(canvas["x"] + 40, canvas["y"] + 40, button="right")
        page.get_by_role("menuitem", name="Stop session").click()
        wait_until_sync(
            lambda: not server.get("/api/runtime/graph")["graphs"],
            what="the session is stopped",
            timeout=20,
        )

        # Who joins a session by a line to somebody in it does not rename it, unless a
        # person named the one and not the other.
        start("terrariums", "team")
        page.goto(server.url)
        # The Lab opens in the view used last; the tiles lie under its graph.
        page.locator("[data-test=lab-graph-all]").click()
        page.locator("[data-test=lab-graph]").wait_for(state="hidden", timeout=SHOWN)
        its_name = page.locator("[data-test=lab-tile-name]")
        for more, called in (
            ({}, "writers"),
            ({"name": "scribe-2", "name_suggested": True}, "writers"),
            ({"name": "Night shift"}, "Night shift"),
            ({"name": "Day shift"}, "Night shift"),
        ):
            alone = start("agents", "creature", **more)
            wait_until_sync(lambda: its_name.count() == 2, what="both in the Lab")
            joined = server.http.post(
                f"/api/sessions/topology/{alone['session_id']}/connect",
                json={
                    "sender": alone["agent_id"],
                    "receiver": creature("Mika")["creature_id"],
                },
            )
            assert joined.status_code < 300, joined.text
            wait_until_sync(lambda: its_name.count() == 1, what="one in the Lab")
            wait_until_sync(
                lambda: its_name.inner_text() == called, what=f"it is {called}"
            )
            (row,) = server.get("/api/sessions/active")
            assert (row["name"], graph()["name"]) == (called, called)

    assert errors == []


def test_a_team_grows_while_two_of_its_chats_are_open(tmp_path, browser):
    for name, text in {
        "creature/config.yaml": WRITER,
        "team/terrarium.yaml": TEAM,
    }.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text(text, encoding="utf-8")
    kt = Kt(tmp_path / "home", [{"response": "Fine."}])
    errors = []
    with kt.serve() as server:
        team = {"config_path": str(tmp_path / "team"), "pwd": str(kt.work)}
        server.post("/api/sessions/active/terrariums", team)
        (row,) = server.get("/api/sessions/active")
        page = browser.new_page(viewport={"width": 1500, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(server.url)

        def node(name):
            return page.locator(f'.vue-flow__node[data-id$="{name}"]')

        def opens(name):
            node(name).wait_for(timeout=SHOWN)
            page.wait_for_timeout(500)
            node(name).locator(".kt-graph-head").click(position={"x": 30, "y": 10})
            node(name).locator("textarea").wait_for(timeout=SHOWN)

        # The chat opened last is the one in the picture, wherever its node is drawn.
        page.locator("[data-test=lab-graph-all]").click(timeout=SHOWN)
        opens("Otto")
        page.locator(".vue-flow__controls-fitview").click()
        opens("Mika")
        page.wait_for_timeout(1500)
        shown = node("Mika").bounding_box()
        canvas = page.locator(".kt-graph-canvas").bounding_box()
        assert shown["y"] >= canvas["y"], (shown, canvas)
        assert shown["y"] + shown["height"] <= canvas["y"] + canvas["height"]
        # Of the other one the head is still there, which closes it too.
        node("Otto").locator(".kt-graph-head").click(position={"x": 30, "y": 10})
        node("Otto").locator("textarea").wait_for(state="detached", timeout=SHOWN)

        # It stays where it can be read while others join the team.
        for more in ("Ada", "Ben", "Cleo", "Dora", "Edda", "Finn"):
            server.post(
                f"/api/sessions/active/{row['session_id']}/creatures",
                {"name": more, "config_path": str(tmp_path / "creature")},
            )
            joined = page.locator(".vue-flow__node", has_text=more)
            joined.wait_for(state="attached", timeout=SHOWN)
        page.wait_for_timeout(1500)
        opened = page.evaluate(OPENED)
        assert opened["zoom"] > 0.84 and opened["inside"], opened

        # A creature and an open channel get other names from their menus, and stay open.
        def rename(name, to):
            node(name).get_by_title("More actions").first.click()
            page.get_by_role("menuitem", name="Rename").click()
            page.locator(".el-message-box input").fill(to)
            page.get_by_role("button", name="Save").click()

        rename("Mika", "Mira")
        node("Mika").locator(".kt-graph-head").get_by_text("Mira").wait_for()
        assert node("Mika").locator("textarea").is_visible()
        opens("plan")
        node("plan").locator("textarea").fill("Who is here?")
        node("plan").locator("textarea").press("Enter")
        node("plan").get_by_text("Who is here?").wait_for(timeout=SHOWN)
        rename("plan", "ideas")
        node("ideas").get_by_text("Who is here?").wait_for(timeout=SHOWN)
        (graph,) = server.get("/api/runtime/graph")["graphs"]
        channels = {one["name"] for one in graph["channels"]}
        assert "ideas" in channels and "plan" not in channels, channels

    assert errors == []
