"""E2E journey: a creature hands in work, and a person says what to change on the page.

They look at the diff beside the chat, mark a line, get the next version with what is
new in it. An agent from outside that manages the KT leaves a remark on it, and the
person still says yes: the listed command runs without another question. A second
question is still in the list after the server was restarted, and is answered from there
on a phone, where its page opens each time and leaves with the answer. One that holds the
creature up is answered on the phone in the conversation itself; the answer to another
counts although the turn is stopped while it is on its way.

Another person comes back to a list of old proposals: it says which are out of date, and
each is ended from there, also one whose session does not run.

A set of pictures comes from a creature on another machine, a letter from one here. The
person leaves a picture out, the machine goes away, its question stays in the list, and it
comes back before they say yes; then they mark a paragraph of the letter.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import re

import httpx
import pytest

from tests.e2e._kt import Kt
from tests.e2e.machines.test_comes_back import _two_machines
from tests.helpers.browser.driver import noise_image
from tests.helpers.packages.git_tree import Tree
from tests.helpers.waiting import wait_until_sync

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
    {
        "match": "Pick a lid",
        "response": _ask(title="Which lid?", options=["Cork", "Glass"], wait=True),
    },
    {"match": 'picked "Cork"', "response": "Cork fits."},
    {"match": "Call the pot", "response": _ask(title="What name?", wait=True)},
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


# The first time the page takes an entry of the history back, a busy browser is late with it.
LATE_BACK = """(() => {
  let late = 0
  const slowly = (go) => (...args) => {
    if (late++) return go(...args)
    let way
    const done = new Promise((over) => setTimeout(() => {
      way = go(...args)
      over(way?.finished)
    }, 1300))
    return { committed: done, finished: done }
  }
  history.go = slowly(history.go.bind(history))
  if (window.navigation) navigation.traverseTo = slowly(navigation.traverseTo.bind(navigation))
})()"""


# An answer is half a second on its way; what is asked next goes another one.
LATE_ANSWER = """() => {
  const send = WebSocket.prototype.send
  WebSocket.prototype.send = function (frame) {
    if (String(frame).includes('"widget_msg"')) setTimeout(() => send.call(this, frame), 500)
    else send.call(this, frame)
  }
}"""


def _answers_on_a_phone(page, url: str) -> None:
    """Answer the question in the list, then one that holds the creature up."""
    page.add_init_script(LATE_BACK)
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
    words = page.locator("[data-test=question-words]:visible").bounding_box()
    send = page.locator("[data-test=question-send]:visible").bounding_box()
    assert send["y"] < words["y"] + words["height"], "Send stands beside the field"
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
        assert "2" in whole.locator("[data-test=shown-number]").inner_text()
        assert "The user decides this one" in _manager_says(server, "Fine by me")
        whole.locator("[data-test=question-tab-text]").click()
        remark = whole.locator("[data-test=question-said]")
        remark.wait_for(timeout=SHOWN)
        assert remark.inner_text().split() == "claude says Fine by me".split()
        _press(whole.locator("[data-test=question-yes]"))
        # The command it listed runs, and nobody is asked for it.
        ran = page.locator("[data-calls]").filter(has_text="bash")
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
        # What a notification opens: that very question. The tab says how many there are.
        [row] = [row for row in server.get("/api/sessions/open") if row["to_decide"]]
        [asked] = row["questions"]
        page.goto(f"{server.url}/?open=waiting/{asked['id']}/{row['id']}")
        whole.locator("[data-test=question-option-2]").wait_for(timeout=SHOWN)
        titled = lambda: page.title().partition(")")[0]  # noqa: E731
        assert (row["to_decide"], titled()) == (1, "(?1")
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
        assert "?" not in titled() and "!" not in titled()

        # Stopped while the answer is on its way, the creature has it all the same.
        composer = page.locator("[data-test=v2-composer-area] textarea")
        composer.fill("Call the pot something")
        composer.press("Enter")
        words = page.locator("[data-test=question-words]:visible")
        words.fill("Old Tom", timeout=SHOWN)
        page.evaluate(LATE_ANSWER)
        page.locator("[data-test=question-send]:visible").click()
        page.get_by_role("button", name="Stop generation").first.dispatch_event("click")
        [one] = server.get("/api/sessions/active")
        [maple] = server.get(f"/api/sessions/active/{one['session_id']}/creatures")
        history = (
            f"/api/sessions/{one['session_id']}/creatures"
            f"/{maple['creature_id']}/history"
        )
        wait_until_sync(
            lambda: "Old Tom" in str(server.get(history)["events"]),
            what="the answer in the conversation",
        )

        # One that holds the creature up is led to where the conversation asks it, once.
        composer.fill("Pick a lid")
        composer.press("Enter")
        page.locator("[data-test=rail-nav-lab]").click()
        page.locator("[data-test=rail-nav-waiting]").click(timeout=SHOWN)
        cork = page.locator("[data-test=question-option-1]:visible")
        cork.wait_for(timeout=SHOWN)
        assert cork.count() == 1
        _press(cork)
        page.get_by_text("Cork fits.").first.wait_for(timeout=SHOWN)
        assert errors == []


MERGE = {"then": ["git merge lamp"], "yes": "It is in main."}
OLD = [
    {"match": "or not now", "response": "Then I leave the lamp."},
    {
        "match": "the lamp",
        "response": _ask(
            title="Merge the lamp?", show=["git diff main...lamp"], **MERGE
        ),
    },
    {
        "match": "the paper",
        "response": _ask(title="Is the paper ready?", show=["paper.md"], yes="Send it"),
    },
    {"match": "the name", "response": _ask(title="Which name?")},
    {"response": "I am ready."},
]


def _says(server, session: str, text: str) -> str:
    [creature] = server.get(f"/api/sessions/active/{session}/creatures")
    chat = f"/api/sessions/{session}/creatures/{creature['creature_id']}/chat"
    return server.post(chat, {"message": text})["response"]


def test_old_proposals_are_ended_from_the_list(tmp_path, browser):
    kt = Kt(tmp_path / "home", OLD)
    creature = tmp_path / "maple"
    creature.mkdir()
    (creature / "config.yaml").write_text(CREATURE, encoding="utf-8")
    tree = Tree(kt.work)
    tree.commit(**{"lamp.txt": "dim\n"})
    tree.git("switch", "-q", "-c", "lamp")
    tree.commit(**{"lamp.txt": "bright\n"})
    tree.git("switch", "-q", "main")
    tree.write("paper.md", "All about lamps.\n")
    errors = []

    with kt.serve() as server:
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(kt.work)},
        )
        active = f"/api/sessions/active/{made['session_id']}"
        for said in ("the lamp", "the paper", "the name"):
            _says(server, made["session_id"], said)
        name = kt.sessions(".kohakutr")[0].name.partition(".")[0]
        tree.git("merge", "-q", "--squash", "lamp")
        tree.git("commit", "-q", "-m", "by hand")
        (kt.work / "paper.md").unlink()

        page = browser.new_page(locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=waiting")
        rows = page.locator("[data-test^=waiting-row-]")
        row = lambda title: rows.filter(has_text=title)  # noqa: E731
        row("Merge the lamp?").get_by_text("Already in main").wait_for(timeout=SHOWN)
        row("Is the paper ready?").get_by_text("paper.md is gone").wait_for()
        assert row("Which name?").locator("[data-test=waiting-now]").count() == 0

        def end(title: str) -> None:
            key = row(title).get_attribute("data-test").removeprefix("waiting-row-")
            _press(page.locator(f"[data-test=waiting-decline-{key}]"))

        end("Is the paper ready?")
        assert server.get(active)["creatures"]
        assert rows.count() == 2
        assert server.http.delete(active).is_success
        # It sleeps now, and is not started for an answer that asks for nothing.
        page.reload()
        row("Merge the lamp?").get_by_text("Already in main").wait_for(timeout=SHOWN)
        end("Merge the lamp?")
        page.reload()
        row("Which name?").wait_for(timeout=SHOWN)
        assert rows.count() == 1
        end("Which name?")
        rows.first.wait_for(state="detached", timeout=SHOWN)
        assert server.get("/api/sessions/active") == []
        left = server.http.post(f"/api/sessions/{name}/questions/q_000000-1/decline")
        assert left.status_code == 404

        # Once it is used again the creature reads what the user said.
        back = server.post(f"/api/sessions/{name}/resume", {})
        assert "leave the lamp" in _says(server, back["instance_id"], "what now?")
        assert errors == []


LETTER = "# New windows\n\nDear Ms. Berg,\n\nThe **kitchen** is wet.\n"
PICTURES = _ask(
    title="Use these covers?",
    show=["dawn.png", "moss.png"],
    then=["git --version"],
    yes="Both go into the site",
)
SEND_IT = _ask(title="Send this letter?", show=["letter.md"], yes="I send it")


def _told(server, session: str) -> str:
    """The last message the creature of ``session`` got."""
    [creature] = server.get(f"/api/sessions/active/{session}/creatures")
    path = f"/api/sessions/{session}/creatures/{creature['creature_id']}/history"
    events = server.get(path)["events"]
    return [str(e["content"]) for e in events if e.get("type") == "user_message"][-1]


def test_a_person_leaves_a_picture_out_and_marks_a_letter(tmp_path, browser):
    host = Kt(
        tmp_path / "host", [SEND_IT, "Handed in.", _ask(title="Which stamp?"), "Fine."]
    )
    desk = Kt(tmp_path / "desk", [PICTURES, "Handed in."])
    for name in ("dawn.png", "moss.png"):
        (desk.work / name).write_bytes(noise_image(32, 24))
    (host.work / "letter.md").write_text(LETTER, encoding="utf-8")
    errors = []

    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)
        made = {}
        for kt, node in ((host, "_host"), (desk, "desk")):
            folder = kt.home / "maple"
            folder.mkdir()
            (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
            body = {"config_path": str(folder), "pwd": str(kt.work), "on_node": node}
            made[node] = server.post("/api/sessions/active/creature", body)
            _says(server, made[node]["session_id"], "go")

        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        rows = page.locator("[data-test^=waiting-row-]")
        whole = page.locator("[data-test=question-view]")
        page.goto(f"{server.url}/?open=waiting")
        rows.filter(has_text="Use these covers?").click(timeout=SHOWN)
        whole.locator("[data-test='question-leave-moss.png']").click(timeout=SHOWN)

        # The view says that a machine that is away gets it later; what was said stays.
        both.worker.kill()
        whole.locator("[data-test=question-later]").wait_for(timeout=SHOWN)
        waiting = lambda: {  # noqa: E731
            one["text"]: one.get("away_at")
            for row in server.get("/api/sessions/open")
            for one in row["questions"]
        }
        asked = {"Use these covers?": "desk", "Send this letter?": None}
        wait_until_sync(lambda: waiting() == asked, what="both, one of them away")
        both.worker = desk.start(*both._join)
        asked["Use these covers?"] = None
        wait_until_sync(lambda: waiting() == asked, what="both here", timeout=90)
        later = whole.locator("[data-test=question-later]")
        later.wait_for(state="hidden", timeout=SHOWN)
        _press(whole.locator("[data-test=question-yes]"))
        there = made["desk"]["session_id"]
        wait_until_sync(
            lambda: "- moss.png: Leave this out" in _told(server, there), what="the yes"
        )
        assert "dawn.png" not in _told(server, there)

        page.goto(f"{server.url}/?open=waiting")
        rows.filter(has_text="Send this letter?").click(timeout=SHOWN)
        whole.locator("[data-test=question-tab-0]").click(timeout=SHOWN)
        whole.get_by_text("kitchen").click(timeout=SHOWN)
        whole.locator("[data-test=question-remark-words]").fill("and the hall")
        whole.locator("[data-test=question-remark-add]").click()
        whole.locator("[data-test=question-send]").click()
        here = made["_host"]["session_id"]
        said = "- letter.md:5 `The kitchen is wet.`: and the hall"
        wait_until_sync(lambda: said in _told(server, here), what="the remark")
        # The view goes on to what the creature asks next.
        whole.locator("[data-test=question-next]").click(timeout=SHOWN)
        whole.get_by_text("Which stamp?").first.wait_for(timeout=SHOWN)
        assert errors == []
