"""One conversation on a page: opened while it is written, and read again once it is saved.

A creature reads, looks for a file that is not there, writes one, shows a picture and hands over a pearl. What the
person opened stays open when the turn ends, the view stays at the end, and the saved
session shows the same: the picture, the changed file, the pearl, what a command
answered, under its own name.
"""

import re

import pytest
from PIL import Image

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
CONFIG = """name: moss
system_prompt: You keep jars.
input: {type: none}
tools:
  - {name: read, type: builtin}
  - {name: write, type: builtin}
  - {name: canvas, type: builtin}
"""
LONG = "\n\n".join(f"Paragraph {n}. " + "Moss grows slowly. " * 12 for n in range(50))
ANSWER = (
    f"{LONG}\n\n| Jar | Day |\n|---|---|\n| one | 2026-12-11 |\n\n![shelf](shelf.png)"
)
SCRIPT = [
    {
        "match": "Sort the jars",
        "response": "I look first.",
        "calls": [
            ["read", {"path": "jars.txt"}],
            ["read", {"path": "lost.txt"}],
        ],
    },
    {
        "match": "Sort the jars",
        "response": "Now the plan.",
        "calls": [
            ["write", {"path": "plan.txt", "content": "Monday\nThursday\n"}],
            [
                "canvas",
                {
                    "action": "make",
                    "kind": "doc",
                    "title": "Week plan",
                    "content": "# Water on Monday",
                },
            ],
        ],
    },
    {
        "match": "Sort the jars",
        "response": ANSWER,
        "chunk_size": 40,
        "delay_per_chunk": 0.02,
    },
    {"response": "Done."},
]
# The answer of the command, wherever it stands in a page.
STATUS = ".kt-command-answer:has(code:text-is('/status'))"
LEFT = "one => one.scrollHeight - one.scrollTop - one.clientHeight"


def test_a_conversation_is_the_same_while_written_and_when_read_again(
    tmp_path, browser
):
    kt = Kt(tmp_path / "home", SCRIPT)
    folder = tmp_path / "moss"
    folder.mkdir()
    (folder / "config.yaml").write_text(CONFIG, encoding="utf-8")
    (kt.work / "jars.txt").write_text("three jars\n", encoding="utf-8")
    Image.new("RGB", (40, 30), "green").save(kt.work / "shelf.png")
    errors = []

    with kt.serve() as server:
        server.post("/api/setup/approvals", {"choice": "free"})
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(folder), "pwd": str(kt.work)},
        )
        sid = made["session_id"]
        server.http.put(f"/api/sessions/{sid}/title", json={"title": "Jars"})
        page = browser.new_page(viewport={"width": 1280, "height": 700}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=session/{sid}")
        box = page.locator("textarea:visible").last
        box.fill("Sort the jars")
        page.keyboard.press("Enter")

        # The calls of a round are one line, which says what went wrong. Opened while the
        # answer is written, they are the same element at the end.
        page.get_by_text("Paragraph 1.").first.wait_for(timeout=SHOWN)
        view = page.locator(".kt-transcript-viewport:visible").last
        call = view.locator("[data-calls]", has_text="lost.txt is not there").first
        call.locator("[data-testid=tool-toggle]").press("Enter")
        call.locator("[data-calls]", has_text="jars.txt").get_by_text(
            "read", exact=True
        ).click()
        call.get_by_text("three jars").first.wait_for(timeout=SHOWN)
        call.evaluate("one => { one.dataset.seen = 'yes' }")
        # The wheel turned to the end of an answer that grows is a reader who follows again.
        view.hover()
        page.mouse.wheel(0, -300)
        page.locator("[data-test=jump-to-latest]").wait_for(timeout=SHOWN)
        page.mouse.wheel(0, 5000)
        page.locator("[data-test=jump-to-latest]").wait_for(
            state="hidden", timeout=SHOWN
        )
        # So is one who writes on meanwhile, in a field that grows with the lines.
        box.fill("\n".join(["I look at the shelf."] * 4))
        box.press_sequentially(" The third jar is mine." * 6)
        assert not page.locator("[data-test=turn-changes]").count(), "still written"
        assert not page.locator("[data-test=jump-to-latest]:visible").count()
        changed = view.locator("[data-test=turn-changes]")
        changed.wait_for(timeout=SHOWN)
        assert view.locator("[data-seen=yes]").get_by_text("three jars").count()
        wait_until_sync(lambda: view.evaluate(LEFT) < 3, what="the end of the answer")

        def is_whole(reader):
            shelf = reader.locator("img[alt=shelf]")
            wait_until_sync(
                lambda: shelf.evaluate("one => one.naturalWidth") == 40,
                what="the picture",
            )
            reader.get_by_text("Water on Monday").or_(
                reader.get_by_text("Week plan")
            ).first.wait_for(timeout=SHOWN)
            lines = reader.locator("td", has_text="2026-12-11")
            assert lines.evaluate("one => getComputedStyle(one).whiteSpace") == "nowrap"

        # KT says in the words of the page why a call failed, above what the tool said.
        lost = view.locator("[data-calls]", has_text="lost.txt").last
        assert "lost.txt is not there" in lost.inner_text()
        lost.get_by_text("read", exact=True).first.click()
        lost.get_by_text("File not found: lost.txt").wait_for(timeout=SHOWN)
        assert "lost.txt is not there" in lost.locator("p").first.inner_text()

        is_whole(view)
        # A second window that is open beside it has the answer without reading again.
        other = browser.new_page(
            viewport={"width": 1280, "height": 700}, locale="en-US"
        )
        other.goto(f"{server.url}/?open=session/{sid}")
        other.locator("img[alt=shelf]").wait_for(timeout=SHOWN)
        box.fill("/status")
        page.keyboard.press("Enter")
        answered = view.locator(STATUS)
        answered.get_by_text("Messages").first.wait_for(timeout=SHOWN)
        beside = other.locator(STATUS)
        beside.get_by_text("Messages").first.wait_for(timeout=SHOWN)
        assert (answered.count(), beside.count()) == (1, 1)
        other.close()
        page.reload()
        answered.get_by_text("Messages").first.wait_for(timeout=SHOWN)
        assert answered.count() == 1
        page.close()

        # Ended, the history shows the same, under the name of the session.
        server.post(f"/api/sessions/active/{sid}/end", {})
        [saved] = server.get("/api/sessions")["sessions"]
        page = browser.new_page(viewport={"width": 1280, "height": 700}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=history/{saved['name']}")
        page.locator("button[title=Conversation]").click(timeout=SHOWN)
        reader = page.locator("[data-test=saved-conversation]")
        reader.locator("img[alt=shelf]").wait_for(timeout=SHOWN)
        is_whole(reader)
        reader.locator("[data-test=turn-changes-toggle]").click()
        named = reader.locator("[data-test=turn-changes-list]")
        assert named.inner_text().split()[0] == "plan.txt"
        assert not named.locator("button").count(), "nothing is opened or undone here"
        page.locator("[data-tab-id]", has_text=re.compile("^Jars$")).wait_for(
            timeout=SHOWN
        )
        assert reader.locator(STATUS).count() == 1
        reader.get_by_text("Week plan").first.click()
        page.get_by_role("heading", name="Water on Monday").wait_for(timeout=SHOWN)
        page.close()
    assert errors == []
