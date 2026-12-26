"""A person presses the rows of a turn while it still runs.

A helper's row opens by itself with its first call. Somebody who presses it at that moment
wanted it open, and it is; the next press closes it, and it stays closed. A call they
opened stays open when it becomes one of several under one head.
"""

import pytest

from tests.e2e._kt import Kt

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
SLOW = {"delay_per_chunk": 0.1, "chunk_size": 8}
GLOB = "[/glob]\n@@pattern={0}*\n[glob/]\n"
GAP = "." * 60 + "\n"
SCRIPT = [
    {
        "match": "Send somebody",
        "response": "[/explore]\nfind the jar\n[explore/]\n" + GAP * 3,
        **SLOW,
    },
    {"match": "find the jar", "response": GLOB.format("a")},
    {
        "match": "Look yourself",
        "response": "\n".join(GLOB.format(one) + " " * 60 for one in "abc"),
        **SLOW,
    },
    {"response": "It is done."},
]

# Presses the row of the helper in the picture in which it opened, and says how it is then.
AT_ONCE = """() => new Promise((done) => {
  const look = () => {
    const button = document.querySelector("[data-calls] [data-testid=tool-toggle]")
    if (button?.getAttribute("aria-expanded") !== "true") return requestAnimationFrame(look)
    button.click()
    setTimeout(() => done(button.getAttribute("aria-expanded")), 300)
  }
  look()
})"""


def test_a_press_on_a_row_that_just_came_counts(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    writer = tmp_path / "writer"
    writer.mkdir()
    (writer / "config.yaml").write_text(
        "name: writer\nsystem_prompt: You write.\ntool_format: bracket\n"
        "tools: [glob]\nsubagents: [explore]\n",
        encoding="utf-8",
    )
    with kt.serve() as server:
        sid = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(writer), "pwd": str(kt.work)},
        )["session_id"]
        page = browser.new_page(viewport={"width": 1200, "height": 900}, locale="en-US")
        page.goto(f"{server.url}/?open=session/{sid}")
        words = page.locator("textarea:visible").last
        words.fill("Send somebody")
        words.press("Enter")
        assert page.evaluate(AT_ONCE) == "true"
        helper = page.locator("[data-calls] [data-testid=tool-toggle]").first
        helper.press("Enter")
        page.get_by_text("It is done.").first.wait_for(timeout=SHOWN)
        assert helper.get_attribute("aria-expanded") == "false"

        words.fill("Look yourself")
        words.press("Enter")
        first = page.locator("[data-calls] [data-testid=tool-toggle]").nth(1)
        first.wait_for(timeout=SHOWN)
        first.press("Enter")
        # The third call puts all of them under one head.
        head = page.locator("[data-calls*='\\a ']")
        head.wait_for(timeout=SHOWN)
        opened = head.locator("[data-testid=tool-toggle][aria-expanded=true]")
        opened.wait_for(timeout=SHOWN)
        assert opened.count() == 1
