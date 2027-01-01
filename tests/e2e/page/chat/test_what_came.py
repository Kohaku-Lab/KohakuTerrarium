"""A person reads all of what reached a creature, in the conversation of that creature.

Bob is woken by a timer, gets a direct message and the answer of Anna, and hears somebody in
a channel. Each text has sixty lines. One press on its row shows as much as the screen has
room for and a button, which opens all of it. So it is when it comes, after a reload, and in
the saved conversation after the server was ended.
"""

import pytest
import yaml
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
LAST = ("QUARTZ", "TOPAZ", "BERYL", "OPAL")


def text(last: str) -> str:
    lines = [
        f"{i}. The jar of {last.lower()} number {i} stands in its row."
        for i in range(60)
    ]
    return "\n".join([*lines, f"The last word is {last}."])


TIMER, DIRECT, WIRE, CHANNEL = map(text, LAST)
SCRIPT = [
    {
        "match": "Tell bob",
        "response": f"[/group_send]\n@@to=bob\n@@message={DIRECT}\n[group_send/]\n",
    },
    {"match": "direct_", "response": WIRE},
    {"response": "It is read."},
]
TIMER_OPTIONS = {"interval": 9999, "immediate": True}
KEEPER = {"system_prompt": "You keep jars.", "tool_format": "bracket"}
ANNA = {
    "name": "anna",
    "privileged": True,
    "output_wiring": ["bob"],
    "channels": {"can_send": ["hall"]},
}
BOB = {
    "name": "bob",
    "channels": {"listen": ["hall"]},
    "triggers": [{"type": "timer", "prompt": TIMER, "options": TIMER_OPTIONS}],
}
TEAM = {
    "terrarium": {
        "name": "team",
        "creatures": [{**KEEPER, **ANNA}, {**KEEPER, **BOB}],
        "channels": {"hall": {"type": "broadcast"}},
    }
}
BOX = "[data-test=arrived-box]"
OVERFLOWS = "(box) => box.scrollHeight > box.clientHeight + 1"


def reads_all(page) -> None:
    """Open what came, one after the other, as far as one press and the next one show it."""
    for last in LAST:
        words = last.lower()
        row = page.locator("[data-came]", has_text=f"jar of {words}")
        if last == "QUARTZ":
            row = page.locator("[data-came=trigger]").first
        head = row.get_by_role("button").first
        head.wait_for(timeout=SHOWN)
        head.press("Enter")
        box = row.locator(BOX)
        expect(box).to_contain_text(f"The last word is {last}.")
        assert box.bounding_box()["height"] > 400
        assert box.evaluate(OVERFLOWS)
        row.locator("[data-test=whole-open]").press("Enter")
        window = page.locator("[data-test=whole-window]")
        expect(window).to_contain_text(f"The last word is {last}.")
        page.keyboard.press("Escape")
        expect(window).to_have_count(0)
        head.press("Enter")
        expect(box).to_have_count(0)


def test_a_person_reads_all_of_what_reached_a_creature(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    recipe = tmp_path / "team"
    recipe.mkdir()
    (recipe / "terrarium.yaml").write_text(yaml.safe_dump(TEAM), encoding="utf-8")
    page = browser.new_page(viewport={"width": 1200, "height": 900}, locale="en-US")
    with kt.serve() as server:
        sid = server.post(
            "/api/sessions/active/terrarium",
            {"config_path": str(recipe), "pwd": str(kt.work)},
        )["session_id"]
        creatures = server.get(f"/api/sessions/active/{sid}")["creatures"]
        ids = {one["name"]: one["creature_id"] for one in creatures}

        def has_read(count: int) -> None:
            def is_read() -> bool:
                path = f"/api/sessions/{sid}/creatures/{ids['bob']}/history"
                events = server.get(path, paged="true", limit=400)["events"]
                return sum(e.get("type") == "inbound_message" for e in events) == count

            wait_until_sync(is_read, what=f"{count} texts at bob", timeout=60)

        has_read(1)
        page.goto(f"{server.url}/?open=session/{sid}")
        words = page.locator("textarea:visible").last
        words.fill("Tell bob")
        words.press("Enter")
        has_read(3)
        page.get_by_text("bob", exact=True).first.click()
        server.post(
            f"/api/sessions/topology/{sid}/channels/hall/send", {"content": CHANNEL}
        )
        has_read(4)
        reads_all(page)
        page.reload()
        page.get_by_text("bob", exact=True).first.click()
        reads_all(page)

    with kt.serve() as server:
        [saved] = server.get("/api/sessions")["sessions"]
        page.goto(f"{server.url}/?open=history/{saved['name']}")
        page.locator("button[title=Conversation]").click(timeout=SHOWN)
        page.get_by_text("bob", exact=True).first.click()
        reads_all(page)
