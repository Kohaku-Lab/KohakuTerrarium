"""E2E journey: a person uses KT in the browser, against a real server.

``kt serve`` runs as its own process on a new home; the only seam is the model
(``KT_TEST_LLM_SCRIPT``). In a real Chromium the person starts a session, gets
an answer, allows one change to a file and denies another, loads the page
again, and goes on after the server was killed and started once more.

Needs the built page (``npm run build``), Playwright and a Chromium; skips
without them, and fails instead under ``KT_TEST_REQUIRE_BROWSER=1``.
"""

import os
import re

import pytest

from kohakuterrarium.serving.web import WEB_DIST_DIR
from tests.e2e._kt import Kt
from tests.helpers.browser_site import PAGE_NOT_BUILT, browsers_env

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000


def _writes(name: str) -> str:
    return f"[/write]\n@@path={name}\nwritten by the creature\n[write/]"


SCRIPT = [
    {"match": "Which room", "response": "The meeting is in room 4."},
    {"match": "Save the agenda", "response": _writes("agenda.txt")},
    {"match": "Save the budget", "response": _writes("budget.txt")},
    {"match": "Are you there", "response": "Yes, still here."},
    {"response": "That step is over."},
]

# What the person and the creature said and answered, as the page shows it.
WORDS = [
    "Which room is it?",
    "The meeting is in room 4.",
    "Save the agenda",
    "→ Allow once",
    "That step is over.",
    "Save the budget",
    "→ Deny",
    "That step is over.",
]
LATER = ["Are you there?", "Yes, still here."]


@pytest.fixture
def browser(monkeypatch):
    sync_api = pytest.importorskip("playwright.sync_api")
    if not (WEB_DIST_DIR / "index.html").is_file():
        pytest.skip(PAGE_NOT_BUILT)
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    with sync_api.sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch(
                executable_path=os.environ.get("KT_CHROMIUM_PATH") or None
            )
        except sync_api.Error as e:
            pytest.skip(f"no Chromium for Playwright: {e}")
        yield chromium
        chromium.close()


def test_a_person_works_in_the_page(tmp_path, browser):
    creature = tmp_path / "secretary"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: secretary\nsystem_prompt: You help.\ntool_format: bracket\n"
        "tools:\n  - { name: write, type: builtin }\n",
        encoding="utf-8",
    )
    kt = Kt(tmp_path / "home", SCRIPT)
    errors = []

    def say(text):
        page.locator("textarea:visible").last.fill(text)
        page.get_by_role("button", name="Send message", exact=True).click(timeout=SHOWN)

    def shows(text, times=1):
        page.get_by_text(text, exact=True).nth(times - 1).wait_for(timeout=SHOWN)

    def answer(choice):
        page.get_by_role("button", name=choice, exact=True).click(timeout=SHOWN)

    def talk():
        """What the conversation shows of the words that matter, in order."""
        found = page.evaluate("() => document.body.innerText")
        return re.findall("|".join(map(re.escape, [*WORDS, *LATER])), found)

    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))

        # A new session, started the way a person does it.
        page.goto(server.url)
        page.locator("[data-test=rail-new-session]").click()
        page.locator("[data-test=new-config-path-input]").fill(str(creature))
        page.locator("[data-test=new-submit]").click()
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

        # Loading the page again shows the same conversation, nothing asked twice.
        assert talk() == WORDS
        page.reload()
        shows("That step is over.", times=2)
        assert talk() == WORDS

    # The server was ended at once. A new one on the same port brings the session
    # back, and the page that stayed open goes on with it.
    with kt.serve(port=server.port):
        page.get_by_text("Disconnected").wait_for(state="hidden", timeout=SHOWN)
        say(LATER[0])
        shows(LATER[1])
        assert talk() == [*WORDS, *LATER]
        page.close()
    assert errors == []
