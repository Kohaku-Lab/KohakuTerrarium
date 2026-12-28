"""A person asks a creature to show them something, and it does so in their window.

Two windows have the same conversation open. The one that asks gets the graph beside the
chat, and a line with Undo; then the record with only the errors. The other one stays as it
was. A window that is closed while the creature works is not looked for elsewhere: nothing
changes, and the creature is told. A window as narrow as a phone gets what a phone has.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
CONFIG = """name: moss
system_prompt: You keep jars.
input: {type: none}
tools:
  - {name: read, type: builtin}
"""


def _shows(ask: str, *changes: tuple[str, str], says: str) -> list[dict]:
    """A turn that begins with ``ask``, makes ``changes`` one after the other and ``says`` it."""
    steps = [
        {"match": ask, "calls": [["adjust_view", {"change": name, "to": to}]]}
        for name, to in changes
    ]
    return [*steps, {"match": ask, "response": says}]


SCRIPT = [
    {"match": "Read the lost jar", "calls": [["read", {"path": "lost.txt"}]]},
    {"match": "Read the lost jar", "response": "It is not there."},
    *_shows("the graph beside", ("beside_chat", "graph"), says="There it is."),
    *_shows(
        "only the errors",
        ("record", "trace"),
        ("trace_errors_only", "on"),
        says="Only errors now.",
    ),
    # Slow enough for the window to be closed before the call is made.
    {
        "match": "the status, please",
        "response": "Let me see what there is to show you.",
        "chunk_size": 2,
        "delay_per_chunk": 0.15,
        "calls": [["adjust_view", {"change": "tab", "to": "status"}]],
    },
    {"match": "the status, please", "response": "You were gone."},
    *_shows("my small screen", ("tab", "status"), says="On your phone."),
    "Done.",
]


def test_a_creature_shows_it_in_the_window_that_asked(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    folder = tmp_path / "moss"
    folder.mkdir()
    (folder / "config.yaml").write_text(CONFIG, encoding="utf-8")
    errors = []

    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "free"})
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(folder), "pwd": str(kt.work)},
        )
        sid, cid = made["session_id"], made["creatures"][0]["creature_id"]
        chat = f"/api/sessions/{sid}/creatures/{cid}"
        server.post(f"{chat}/chat", {"message": "Read the lost jar"})

        def window(**screen):
            page = browser.new_context(locale="en-US", **screen).new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"{server.url}/?open=session/{sid}")
            page.get_by_text("It is not there.").first.wait_for(timeout=SHOWN)
            return page

        def say(page, text):
            box = page.locator("textarea:visible").last
            box.fill(text)
            page.get_by_role("button", name="Send message", exact=True).last.click()

        def results():
            """What the creature read of its calls, the newest last."""
            events = server.get(f"{chat}/history")["events"]
            return [
                str(one.get("output") or one.get("content") or one)
                for one in events
                if one.get("type") == "tool_result"
                and "adjust_view" in str(one.get("name") or one)
            ]

        wide = {"viewport": {"width": 1440, "height": 900}}
        mine, other = window(**wide), window(**wide)
        line = mine.locator("[data-test=view-change]")
        side = mine.locator("[data-test=v2-side]")

        say(mine, "Show me the graph beside this, please")
        mine.get_by_text("There it is.").first.wait_for(timeout=SHOWN)
        side.wait_for(timeout=SHOWN)
        assert line.is_visible()
        # The other window has read the answer, and looks as before.
        other.get_by_text("There it is.").first.wait_for(timeout=SHOWN)
        assert other.locator("[data-test=v2-side]").count() == 0
        assert other.locator("[data-test=view-change]").count() == 0
        mine.locator("[data-test=view-change-undo]").click()
        side.wait_for(state="hidden", timeout=SHOWN)
        assert line.count() == 0

        # The record opens, and only what failed is in it: two changes, one after the other.
        say(mine, "Now show me only the errors")
        mine.get_by_text("Only errors now.").first.wait_for(timeout=SHOWN)
        turns = mine.locator("[data-test=trace-turn]")
        turns.first.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: turns.count() == 1, what="only the turn that failed", timeout=20
        )
        assert line.count() == 2
        assert other.locator("[data-test=trace-turn]").count() == 0
        # The chat was drawn anew in its half of the window, and still takes it back.
        line.filter(has_text="record").locator("[data-test=view-change-undo]").click()
        turns.first.wait_for(state="hidden", timeout=SHOWN)
        mine.get_by_text("Only errors now.").first.wait_for(timeout=SHOWN)
        assert line.count() == 0

        # The window that asks is closed before the creature comes to it.
        say(mine, "Show me the status, please")
        mine.get_by_text("Let me").first.wait_for(timeout=SHOWN)
        mine.context.close()
        other.get_by_text("You were gone.").first.wait_for(timeout=SHOWN)
        assert "did not answer" in results()[-1]
        status = other.locator("[data-test=v2-tab-status]:visible")
        assert status.get_attribute("aria-selected") == "false"
        assert other.locator("[data-test=view-change]").count() == 0

        phone = window(
            viewport={"width": 400, "height": 860}, is_mobile=True, has_touch=True
        )
        say(phone, "The status on my small screen")
        undo = phone.locator("[data-test=view-change-undo]")
        undo.wait_for(timeout=SHOWN)
        assert "Done: tab is status." in results()[-1]
        undo.tap()
        phone.get_by_text("On your phone.").first.wait_for(timeout=SHOWN)
        assert other.locator("[data-test=view-change]").count() == 0
    assert errors == []
