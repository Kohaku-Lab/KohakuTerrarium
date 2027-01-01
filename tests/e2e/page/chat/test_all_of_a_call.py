"""A person reads all of what creatures say to each other and to their tools.

Anna writes a long letter to Bob and runs a command that prints five megabytes. The opened
call shows how the letter begins; **Show all** opens it to its last word, and so it is where
Bob got it. The list of the command comes whole from the file that the tool kept. The same
stands there in the saved conversation after the server was ended, and a helper's call, of
which the chat has one line, opens whole.
"""

import json

import pytest
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
LETTER = (
    "\n".join(f"{i}. Jar {i} has {i * 3} snails." for i in range(1, 60)) + "\nQUARTZ"
)
PRINTS = (
    "[print(f'line {i} of a long list with some more words') for i in range(100000)]"
)
PATTERN = "a jar with a lid, " * 10 + "GARNET"
TASK = "Find the jar. " * 20 + "TOPAZ"


def bash(code: str) -> str:
    return f'[/bash]\n@@command=python -c "{code}"\n[bash/]\n'


SCRIPT = [
    {
        "match": "Write to bob",
        "response": f"[/group_send]\n@@to=bob\n@@message={json.dumps(LETTER)}\n[group_send/]\n",
    },
    {"match": "Print the list", "response": bash(f"{PRINTS}; print('LAST LINE')")},
    {"match": "Send somebody", "response": f"[/explore]\n{TASK}\n[explore/]\n"},
    {"match": "TOPAZ", "response": f"[/grep]\n@@pattern={PATTERN}\n[grep/]\n"},
    {"response": "It is done."},
]
WINDOW = "[data-test=whole-window]"


def rests(server, sid: str) -> None:
    def is_quiet() -> bool:
        row = server.get(f"/api/sessions/active/{sid}")
        return not any(one["is_processing"] for one in row["creatures"])

    wait_until_sync(is_quiet, what="the end of the turn", timeout=60)


def open_call(page, name: str):
    """The call of ``name``, opened."""
    call = page.locator("[data-calls]", has_text=name).last
    line = call.locator("[data-testid=tool-toggle]").first
    line.wait_for(timeout=SHOWN)
    if line.get_attribute("aria-expanded") == "false":
        line.press("Enter")
    return call


def reads_all(page, place, *words: str) -> None:
    """Open the window of ``place`` by key, find ``words`` in it and close it by the same key."""
    place.locator("[data-test=whole-open]").last.press("Enter")
    window = page.locator(WINDOW)
    for word in words:
        expect(window).to_contain_text(word, timeout=SHOWN)
    page.keyboard.press("Enter")
    expect(window).to_have_count(0)


def reads_the_calls(page) -> None:
    letter = open_call(page, "group_send")
    expect(letter.locator("[data-test=call-arguments]")).to_contain_text("Jar 2 has")
    expect(letter.locator("[data-test=call-arguments]")).not_to_contain_text("QUARTZ")
    reads_all(page, letter, "QUARTZ")
    reads_all(page, open_call(page, "bash"), "line 50000 of", "LAST LINE")


def test_a_person_reads_all_of_a_call_and_of_a_message(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    configs = {}
    for name in ("anna", "bob"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You keep jars.\ntool_format: bracket\n"
            "tools: [bash, grep]\nsubagents: [explore]\n",
            encoding="utf-8",
        )
        configs[name] = str(folder)
    page = browser.new_page(viewport={"width": 1200, "height": 900}, locale="en-US")
    with kt.serve() as server:
        sid = server.post(
            "/api/sessions/active/creature",
            {"config_path": configs["anna"], "pwd": str(kt.work)},
        )["session_id"]
        server.post(
            f"/api/sessions/active/{sid}/creatures",
            {"name": "bob", "config_path": configs["bob"]},
        )

        def say(text: str) -> None:
            done = page.get_by_text("It is done.")
            before = done.count()
            words = page.locator("textarea:visible").last
            words.fill(text)
            words.press("Enter")
            done.nth(before).wait_for(timeout=SHOWN)
            rests(server, sid)

        page.goto(f"{server.url}/?open=session/{sid}")
        for text in ("Write to bob", "Print the list"):
            say(text)
        reads_the_calls(page)

        say("Send somebody")
        page.get_by_text("sub-agent result delivered").wait_for(timeout=SHOWN)
        rests(server, sid)
        open_call(page, "explore")
        inner = open_call(page, "grep")
        # Of a helper's call the chat has the beginning; the rest comes when it is opened.
        expect(inner.locator("[data-test=call-arguments]")).to_contain_text("GARNET")

        page.get_by_text("bob", exact=True).first.click()
        got = page.locator("[data-testid=inbound-messages]").first
        got.locator("[role=button]").first.press("Enter")
        reads_all(page, got, "Jar 2 has", "QUARTZ")

    with kt.serve() as server:
        [saved] = server.get("/api/sessions")["sessions"]
        page.goto(f"{server.url}/?open=history/{saved['name']}")
        page.locator("button[title=Conversation]").click(timeout=SHOWN)
        reads_the_calls(page)
