"""KT asks, and its user has it open in four places: the graph on the desk, a chat, a phone, a window behind others.

Whatever waits is shown in all of them, and wherever it ends, all of them drop it: answered on
the phone, answered in the chat, let through for ever, taken away with its creature, and
answered after KT was started again. The window that nobody sees counts in its title.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import re

import httpx
import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

SHOWN = 30_000
# Sooner than the next look of a page that is told nothing.
KNOWN = 5_000

CREATURE = """name: {name}
system_prompt: You keep a garden.
tool_format: bracket
tools: [{{name: ask, type: builtin}}, {{name: bash, type: builtin}}]
plugins: [{{name: permgate, options: {{gated_tools: [bash]}}}}]
"""
COLOUR = "[/ask]\n@@question=Which colour?\n@@wait=true\n[ask/]"
SCRIPT = [
    {"match": "Paint", "response": COLOUR},
    {"match": "Sweep", "response": "[/bash]\n@@command=echo swept\n[bash/]"},
    {"match": "Plant", "response": "[/ask]\n@@question=Which seed?\n[ask/]"},
    {"response": "Done."},
]
BEHIND = """
  let hidden = false
  Object.defineProperty(document, "hidden", { get: () => hidden })
  Object.defineProperty(document, "visibilityState", { get: () => hidden ? "hidden" : "visible" })
  window.goBehind = () => {
    hidden = true
    document.dispatchEvent(new Event("visibilitychange"))
  }
"""
# How much waits, as each window shows it.
RAIL = """() => {
  const shown = document.querySelector("[data-test=rail-waiting-count]")
  return shown ? Number(shown.textContent) : 0
}"""
PILL = """() => {
  const shown = document.querySelector("[data-test=waiting-pill]")
  return shown ? Number(shown.textContent.match(/\\d+/)[0]) : 0
}"""
TITLE = "() => Number(document.title.match(/[!?](\\d+)/)?.[1] || 0)"
CARDS = """() => document.querySelectorAll("[data-test=graph-asks]").length"""


def test_what_ends_in_one_place_ends_in_all(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    errors, made = [], {}
    for name in ("fern", "moss"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "config.yaml").write_text(CREATURE.format(name=name))

    def start(server, name: str) -> None:
        body = {"config_path": str(tmp_path / name), "pwd": str(tmp_path)}
        session = server.post("/api/sessions/active/creature", body)
        [creature] = session["creatures"]
        path = f"/api/sessions/{session['session_id']}/creatures"
        made[name] = session["session_id"], f"{path}/{creature['creature_id']}"

    def say(server, name: str, words: str) -> None:
        said = {"content": words, "event_id": f"{name} {words}"}
        server.post(f"{made[name][1]}/input", said)

    def window(url: str, place: str, width=1440, height=900, **options):
        context = browser.new_context(
            viewport={"width": width, "height": height},
            locale="en-US",
            color_scheme="dark",
            **options,
        )
        page = context.new_page()
        page.add_init_script(BEHIND)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{url}/?open={place}")
        return page

    def part(page, name: str):
        return page.locator(f'[data-test="{name}"]:visible').first

    def press(button) -> None:
        """Press until it is gone; a button does nothing for a moment after it came."""
        button.wait_for(timeout=SHOWN)
        while button.is_visible():
            button.click()
            button.page.wait_for_timeout(100)

    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "ask"})
        for name in ("fern", "moss"):
            start(server, name)
        graph = window(server.url, "graph")
        chat = window(server.url, f"session/{made['moss'][0]}")
        phone = window(server.url, "lab", 390, 844, has_touch=True, is_mobile=True)
        behind = window(server.url, "lab")
        part(phone, "lab-headline").wait_for(timeout=SHOWN)
        for page in (graph, chat, behind):
            part(page, "rail-settings").wait_for(timeout=SHOWN)
        behind.evaluate("goBehind()")
        places = ((graph, RAIL), (chat, RAIL), (phone, PILL), (behind, TITLE))

        def option(name):
            """A choice of the permission in the chat."""
            return chat.get_by_role("button", name=name).last

        def all_show(count: int, *, asking: int, within: int = KNOWN) -> None:
            for page, read in places:
                page.wait_for_function(
                    f"(n) => ({read})() === n", arg=count, timeout=within
                )
            graph.wait_for_function(
                f"(n) => ({CARDS})() === n", arg=asking, timeout=within
            )

        # Two creatures ask: one is answered on the phone, the other in its chat.
        say(server, "fern", "Paint")
        say(server, "moss", "Sweep")
        all_show(2, asking=2, within=SHOWN)
        phone.goto(f"{server.url}/?open=session/{made['fern'][0]}")
        part(phone, "question-words").fill("Green")
        press(part(phone, "question-send"))
        phone.goto(f"{server.url}/?open=lab")
        all_show(1, asking=1)
        press(option("Allow once"))
        all_show(0, asking=0)

        # "Never ask again" in the chat of one lets the other through as well.
        for name in ("fern", "moss"):
            say(server, name, "Sweep")
        all_show(2, asking=2, within=SHOWN)
        press(option(re.compile("never ask again")))
        all_show(0, asking=0)

        # The creature goes while it waits.
        say(server, "fern", "Paint")
        all_show(1, asking=1, within=SHOWN)
        ended = server.http.delete(f"/api/sessions/active/{made['fern'][0]}")
        ended.raise_for_status()
        all_show(0, asking=0)

        # Nobody stands still for this one, and it outlives the server.
        say(server, "moss", "Plant")
        all_show(1, asking=0, within=SHOWN)
        port = server.port

    def is_free() -> bool:
        try:
            httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=1)
        except httpx.HTTPError:
            return not kt._processes()
        return False

    wait_until_sync(is_free, what="the end of KT", timeout=30)
    with kt.serve(port=port) as server:
        all_show(1, asking=0, within=60_000)
        part(chat, "question-words").fill("Peas")
        press(part(chat, "question-send"))
        all_show(0, asking=0)
    assert errors == []
