"""E2E journey: a creature hands in work, and a person says what to change on the page.

They look at the diff beside the chat, mark a line, get the next version with what is
new in it. An agent from outside that manages the KT leaves a remark on it, and the
person still says yes: the listed command runs without another question. A second
question is still in the list after the server was restarted, and is answered from there
on a phone, where its page opens each time and leaves with the answer. One that holds the
creature up is answered on the phone in the conversation itself.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import re

import httpx
import pytest

from tests.e2e._kt import Kt

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
DIFF = """diff --git a/menu.py b/menu.py
--- a/menu.py
+++ b/menu.py
@@ -1,2 +1,3 @@
 def open():
-    load()
+    if {test}:
+        load()
diff --git a/test_menu.py b/test_menu.py
--- a/test_menu.py
+++ b/test_menu.py
@@ -1 +1,2 @@
 import menu
+menu.open()
"""


def _ask(**args) -> str:
    said = (
        f"@@{k}={v if isinstance(v, str) else json.dumps(v)}" for k, v in args.items()
    )
    return "\n".join(["[/ask]", *said, "[ask/]"])


HAND_IN = {"show": ["menu.diff"], "then": ["git --version"], "yes": "Merge it"}
SCRIPT = [
    {"match": "Fix the menu", "response": _ask(title="Merge the menu?", **HAND_IN)},
    {
        "match": "say why",
        "find": r"(q_[0-9a-f]{6})",
        "response": _ask(id="{found}", title="Merge the menu now?", **HAND_IN),
    },
    {
        "match": "run without asking",
        "response": "[/bash]\n@@command=git --version\n[bash/]",
    },
    {
        "match": "Name it",
        "response": _ask(title="Which name?", options=["Fern", "Ivy"]),
    },
    {"match": 'picked "Ivy"', "response": "Ivy it is."},
    {"match": "git version", "response": "The menu is in."},
    {
        "match": "Pick a pot",
        "response": _ask(title="Which pot?", options=["Clay", "Tin"], wait=True),
    },
    {"match": 'picked "Clay"', "response": "Clay holds it."},
    {"response": "I am ready."},
]
CREATURE = """name: maple
system_prompt: You build.
tool_format: bracket
tools: [{name: ask, type: builtin}, {name: bash, type: builtin}]
plugins: [{name: permgate, options: {gated_tools: [bash]}}]
"""


def _manager_says(server, words: str) -> str:
    """An agent from outside writes to the open question; what it is told."""
    code = server.post("/api/symbionts/invitations", {})["code"]
    key = server.post("/api/link/join", {"code": code, "name": "claude"})["key"]

    def call(tool: str, **args) -> str:
        answer = httpx.post(
            f"{server.url}/api/link/call",
            json={"verb": "call", "body": {"tool": tool, "args": args}},
            headers={"X-KT-Link-Key": key},
            timeout=30,
        )
        assert answer.status_code == 200, answer.text
        return answer.json()["text"]

    asked = re.search(r"q_[0-9a-f]{6}-\d+", call("kt_look", at="waiting"))[0]
    return call("kt_send", to=asked, text=words)


def _press(button) -> None:
    """Press until it is gone; buttons do nothing for a moment after a page or a question came."""
    button.wait_for(timeout=SHOWN)
    while button.is_visible():
        button.click()
        button.page.wait_for_timeout(200)


def _answers_on_a_phone(page, url: str) -> None:
    """Answer the question in the list, then one that holds the creature up."""
    whole = page.locator("[data-test=phone-side]")
    waiting = page.locator("[data-test^=waiting-row]:visible").first
    back = page.locator("[data-test=touch-session-header] [data-test=touch-back]")
    page.goto(url)
    for _ in range(2):
        waiting.click(timeout=SHOWN)
        title = whole.locator("[data-test=touch-title]")
        title.wait_for(timeout=SHOWN)
        assert title.inner_text().startswith("maple ")
        assert whole.locator("[data-test=waiting-pill]").count() == 0
        _press(whole.locator("[data-test=touch-back]"))
        _press(back)
    waiting.click(timeout=SHOWN)
    _press(whole.locator("[data-test=question-option-2]"))
    page.get_by_text("Ivy it is.").first.wait_for(timeout=SHOWN)

    page.locator("[data-test=v2-composer-area] textarea").fill("Pick a pot")
    page.get_by_role("button", name="Send message").click()
    clay = page.locator("[data-test=question-option-1]:visible")
    clay.wait_for(timeout=SHOWN)
    _press(back)
    waiting.click(timeout=SHOWN)
    clay.wait_for(timeout=SHOWN)
    assert whole.count() == 0
    _press(clay)
    page.get_by_text("Clay holds it.").first.wait_for(timeout=SHOWN)


def test_a_person_changes_and_takes_what_a_creature_hands_in(tmp_path, browser):
    kt = Kt(tmp_path / "home", SCRIPT)
    creature = tmp_path / "maple"
    creature.mkdir()
    (creature / "config.yaml").write_text(CREATURE, encoding="utf-8")
    diff = kt.work / "menu.diff"
    diff.write_text(DIFF.format(test="not items"), encoding="utf-8")
    errors = []

    def look():
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page

    with kt.serve() as server:
        page = look()
        server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(kt.work)},
        )
        page.goto(server.url)
        page.get_by_role("button", name="Chat").first.click(timeout=SHOWN)
        composer = page.locator("[data-test=v2-composer-area] textarea")
        composer.fill("Fix the menu", timeout=SHOWN)
        composer.press("Enter")

        page.locator("[data-test=question-show-0]").click(timeout=SHOWN)
        whole = page.locator("[data-test=question-view]")
        added = whole.locator(".kt-diff__line--added")
        added.first.wait_for(timeout=SHOWN)
        assert added.count() == 3
        # The copy is what was handed in, whatever becomes of the file.
        diff.write_text(DIFF.format(test="stale()"), encoding="utf-8")
        added.first.click()
        whole.locator("[data-test=question-remark-words]").fill("say why")
        whole.locator("[data-test=question-remark-add]").click()
        whole.locator("[data-test=question-send]").click()

        # The open view goes on to the next version and can leave out what was there.
        whole.locator("[data-test=shown-since]").click(timeout=SHOWN)
        whole.get_by_text("menu.open()").wait_for(state="detached", timeout=SHOWN)
        whole.get_by_text("stale()").wait_for(timeout=SHOWN)
        page.get_by_text("say why").first.wait_for(timeout=SHOWN)
        assert "The user decides this one" in _manager_says(server, "Fine by me")
        whole.locator("[data-test=question-tab-text]").click()
        remark = whole.locator("[data-test=question-said]")
        remark.wait_for(timeout=SHOWN)
        assert remark.inner_text().split() == "claude says Fine by me".split()
        _press(whole.locator("[data-test=question-yes]"))
        # The command it listed runs, and nobody is asked for it.
        ran = page.get_by_role("button").filter(has_text="bash")
        ran.filter(has_text="git --version").first.wait_for(timeout=SHOWN)
        page.get_by_text("The menu is in.").first.wait_for(timeout=SHOWN)
        assert page.locator("[data-test=rail-nav-waiting]").count() == 0

        composer.fill("Name it")
        composer.press("Enter")
        page.locator("[data-test=rail-nav-waiting]").wait_for(timeout=SHOWN)
        page.get_by_text("I am ready.").nth(1).wait_for(timeout=SHOWN)
        port = server.port
        page.context.close()

    with kt.serve(port=port) as server:
        page = look()
        whole = page.locator("[data-test=question-view]")
        page.goto(f"{server.url}/?open=waiting")
        page.get_by_text("Which name?").first.click(timeout=SHOWN)
        whole.locator("[data-test=question-option-2]").wait_for(timeout=SHOWN)
        phone = browser.new_page(
            viewport={"width": 390, "height": 844},
            locale="en-US",
            has_touch=True,
            is_mobile=True,
        )
        phone.on("pageerror", lambda error: errors.append(str(error)))
        _answers_on_a_phone(phone, server.url)
        page.get_by_text("Clay holds it.").first.wait_for(timeout=SHOWN)
        page.locator("[data-test=rail-nav-waiting]").wait_for(
            state="detached", timeout=SHOWN
        )
        assert errors == []
