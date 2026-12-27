"""The record of a session, open beside its chat while the creature works.

The person opens it from the tab Debug before the creature begins. While it works
without a pause they see its turns come, with what is done in them, and what they opened
stays open. A filter finds what stands at the end of a long turn. While the process of the
creatures stands still the conversation stays as it is and goes on afterwards, and while
the server cannot be reached the page says so and reads again by itself.
"""

import re
from contextlib import contextmanager

import psutil
import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
EARLIER = 18
STEPS = 45
CONFIG = """name: moss
system_prompt: You keep jars.
input: {type: none}
tools:
  - {name: read, type: builtin}
"""


def walk(task: str, last: str) -> list[dict]:
    """A turn of many steps, each with something new to see in less than a second."""
    paths = [*(f"jar{n}.txt" for n in range(STEPS)), last]
    slow = {"match": task, "chunk_size": 4, "delay_per_chunk": 0.08}
    steps = [
        {**slow, "response": f"I look at {path}.", "calls": [["read", {"path": path}]]}
        for path in paths
    ]
    return [*steps, {**slow, "response": f"{task}: all is well."}]


SCRIPT = [*walk("Count the jars", "lost.txt"), *walk("Water them", "jar0.txt"), "Done."]


@contextmanager
def standing_still(kt: Kt):
    """The process of the creatures does nothing until the end of the block."""
    (node,) = (
        one
        for one in map(psutil.Process, kt._processes())
        if "kohakuterrarium.serving.node" in one.cmdline()
    )
    node.suspend()
    try:
        yield
    finally:
        node.resume()


def test_a_person_watches_the_record_of_a_session_at_work(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    folder = tmp_path / "moss"
    folder.mkdir()
    (folder / "config.yaml").write_text(CONFIG, encoding="utf-8")
    for n in range(STEPS):
        (kt.work / f"jar{n}.txt").write_text("moss\n", encoding="utf-8")
    errors = []

    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "free"})
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(folder), "pwd": str(kt.work)},
        )
        sid, cid = made["session_id"], made["creatures"][0]["creature_id"]
        for n in range(EARLIER):
            chat = f"/api/sessions/{sid}/creatures/{cid}/chat"
            server.post(chat, {"message": f"Note {n}"})
        page = browser.new_page(viewport={"width": 1700, "height": 800}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=session/{sid}")
        page.locator("[data-test=v2-tab-debug]:visible").click(timeout=SHOWN)
        page.locator("[data-test=v2-debug-record]").click(timeout=SHOWN)
        page.locator("[data-test=v2-tab-chat]:visible").click()

        def tab(name):
            page.get_by_role("button", name=name, exact=True).last.click(timeout=SHOWN)

        def say(text):
            box = page.locator("textarea:visible").last
            box.fill(text)
            page.keyboard.press("Enter")

        def works():
            (row,) = server.get("/api/sessions/open")
            return (row.get("turn") or {}).get("state") == "running"

        # All turns are there, the first one on top.
        tab("Trace")
        turns = page.locator("[data-test=trace-turn]")
        turns.filter(has_text=re.compile(r"^\s*#1\D")).wait_for(timeout=SHOWN)
        assert page.locator("[data-test=trace-empty]").count() == 0

        # The one that begins now comes while the creature is in the midst of it.
        say("Count the jars")
        now = turns.filter(has_text=f"#{EARLIER + 1}")
        list_end = "one => one.closest('.overflow-y-auto').scrollTo(0, 1e6)"

        def came():
            turns.last.evaluate(list_end)
            return now.count()

        wait_until_sync(came, what="the turn that runs", timeout=20)
        assert works(), "it came only once the creature had stopped"
        now.click()
        group = page.locator(".card", has=now)
        events = group.locator("[data-event-id]")
        events.first.wait_for(timeout=SHOWN)
        before = events.count()
        wait_until_sync(
            lambda: events.count() > before + 5, what="what it did since", timeout=20
        )
        assert works() and now.get_attribute("aria-expanded") == "true"

        # Who comes back finds what failed at the end of the long turn they had open.
        wait_until_sync(lambda: not works(), what="the end of the turn", timeout=60)
        tab("Overview")
        tab("Trace")
        page.get_by_role("button", name="Errors only").click()
        group.locator("[data-event-id]", has_text="tool_result").wait_for(timeout=SHOWN)
        page.get_by_role("button", name="Errors only").click()

        # What was read of the conversation stays, whoever answers for it.
        tab("Conversation")
        record = page.locator("[data-test=saved-conversation]:visible")
        said = record.get_by_text("Count the jars: all is well.")
        said.wait_for(timeout=SHOWN)
        said.evaluate("one => { one.dataset.seen = 'yes' }")
        seen = record.locator("[data-seen=yes]")
        say("Water them")
        record.get_by_text("Water them", exact=True).first.wait_for(timeout=SHOWN)

        told = set()

        def is_read():
            with page.expect_response(
                lambda one: "/history/moss" in one.url and one.ok, timeout=SHOWN
            ) as heard:
                pass
            told.add(heard.value.json()["history_page"]["history_id"])
            page.wait_for_timeout(200)
            assert seen.is_visible()

        with standing_still(kt):
            is_read()
            is_read()
        is_read()
        is_read()
        assert len(told) == 1, "the page had to begin anew"

        # Without an answer the page says so, and it reads again by itself.
        away = "**/api/sessions/*/history**"
        page.route(away, lambda route: route.abort())
        behind = page.locator("[data-test=record-behind]")
        behind.wait_for(timeout=SHOWN)
        assert seen.is_visible()
        page.unroute(away)
        behind.wait_for(state="hidden", timeout=SHOWN)
        record.get_by_text("Water them: all is well.").wait_for(timeout=60_000)
        assert seen.is_visible()
    assert errors == []
