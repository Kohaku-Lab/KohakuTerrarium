"""A person has turns answered again, looks at other versions and goes on, in two windows.

Looking at another answer and back is no choice: afterwards both windows show every turn with
which the creature goes on, also when an earlier one is answered again in either of them, and
what is asked there reaches the model. A window that shows an older version keeps it while the
other goes on, with no turn in it that belongs elsewhere, until something is asked there.
"""

from operator import contains

import pytest
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 20_000
SCRIPT = [{"response": "An answer to {found}.", "find": r"(\w+)\?", "chunk_size": 4}]
# Notes every question that the page shows, also one that stays for a moment only.
WATCH = """() => {
  window.seen = new Set()
  const look = () => {
    for (const [, word] of document.body.innerText.matchAll(/answer to (\\w+)\\./g)) window.seen.add(word)
    requestAnimationFrame(look)
  }
  look()
}"""


class Window:
    """One window on the conversation."""

    def __init__(self, browser, url: str) -> None:
        self.page = browser.new_page(
            viewport={"width": 1100, "height": 1000}, locale="en-US"
        )
        self.page.goto(url)
        self.box = self.page.locator("textarea:visible").last
        self.box.wait_for(timeout=SHOWN)

    def ask(self, word: str) -> None:
        self.box.fill(f"{word}?")
        self.box.press("Enter")

    def press(self, word: str, button: str) -> None:
        """Press a button of the answer to ``word``."""
        row = self.page.locator(".group", has_text=f"An answer to {word}.").last
        row.hover()
        row.get_by_role("button", name=button, exact=True).click(timeout=SHOWN)

    def look_back_and_forth(self, word: str) -> None:
        self.press(word, "Previous version of the reply")
        self.press(word, "Next version of the reply")

    def shows(self, *words: str) -> None:
        answers = self.page.get_by_text("An answer to ")
        said = [f"An answer to {word}." for word in words]
        expect(answers).to_have_text(said, timeout=SHOWN)


def test_every_turn_stays_while_versions_are_looked_at(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    writer = tmp_path / "writer"
    writer.mkdir()
    (writer / "config.yaml").write_text(
        "name: writer\nsystem_prompt: You write.\n", encoding="utf-8"
    )
    with kt.serve() as server:
        body = {"config_path": str(writer), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", body)
        sid, creature = made["session_id"], made["creatures"][0]["creature_id"]
        url = f"{server.url}/?open=session/{sid}"
        one, other = Window(browser, url), Window(browser, url)

        def rests(*words: str) -> None:
            """The turn is over, and the model's conversation has these questions."""
            at = f"/api/sessions/{sid}/creatures/{creature}/history"

            def has_them() -> bool:
                told = server.get(at, paged=True, stream="snapshot")["messages"]
                asked = [str(row["content"]) for row in told if row["role"] == "user"]
                [row] = server.get(f"/api/sessions/active/{sid}")["creatures"]
                is_so = len(asked) == len(words) and all(map(contains, asked, words))
                return is_so and not row["is_processing"]

            wait_until_sync(has_them, what=f"a conversation of {words}", timeout=30)

        one.ask("amber")
        one.shows("amber")
        one.ask("birch")
        one.shows("amber", "birch")
        rests("amber", "birch")

        # An earlier turn is answered again in the window that looked at another version.
        one.press("birch", "Regenerate response")
        rests("amber", "birch")
        one.look_back_and_forth("birch")
        one.press("amber", "Regenerate response")
        rests("amber")
        one.shows("amber")
        one.ask("cedar")
        rests("amber", "cedar")
        one.shows("amber", "cedar")

        # And in the other one.
        one.look_back_and_forth("amber")
        other.shows("amber", "cedar")
        other.press("amber", "Regenerate response")
        rests("amber")
        other.ask("dahlia")
        rests("amber", "dahlia")
        for window in (other, one):
            window.shows("amber", "dahlia")

        # The first version stays where somebody reads it.
        one.press("amber", "Previous version of the reply")
        one.shows("amber", "cedar")
        one.page.evaluate(WATCH)
        other.ask("elder")
        rests("amber", "dahlia", "elder")
        other.shows("amber", "dahlia", "elder")
        one.page.wait_for_timeout(1000)
        assert sorted(one.page.evaluate("[...window.seen]")) == ["amber", "cedar"]
        one.ask("fern")
        rests("amber", "cedar", "fern")
        for window in (one, other):
            window.shows("amber", "cedar", "fern")
