"""E2E journey: an agent from outside manages KT for a person who has the page open.

It changes the model of a creature, has it ask before it changes something and stops the
session; its page tells that in the words of the page. It hands in work, which the person
remarks on and then takes. Asked to delete two sessions, it
frames one menu after the other in History, where the person deletes them.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import re
import subprocess
import sys

import pytest

from tests.e2e._kt import Kt
from tests.helpers.outside_agent import CLIENT, Machine
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000


def test_an_outside_agent_changes_a_session_and_shows_how_to_delete(tmp_path, browser):
    creature = tmp_path / "helper"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: helper\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    kt = Kt(tmp_path / "home", ["Done."])
    agent, errors = Machine(tmp_path / "agent"), []

    def kt_link(*words: str) -> str:
        done = subprocess.run(
            [sys.executable, CLIENT, *words],
            cwd=agent.folder,
            env=agent.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            timeout=60,
        )
        assert done.returncode == 0, done.stdout
        return done.stdout

    with kt.serve() as server:
        server.http.post("/api/setup/approvals", json={"choice": "free"})
        for title in ("Notes", "Drafts"):
            body = {"config_path": str(creature), "pwd": str(kt.work), "name": title}
            server.post("/api/sessions/active/creature", body)
        invited = server.post("/api/symbionts/invitations", {"at": server.url})
        [join] = re.findall(r"kt-link (join .*)", invited["text"])
        kt_link(*join.split(), "--name", "Ada")
        running = kt_link("call", "kt_look")
        notes, drafts = (
            re.search(rf'^(\S+) "{title}"', running, re.M)[1]
            for title in ("Notes", "Drafts")
        )

        page = browser.new_page(
            viewport={"width": 1280, "height": 860}, locale="en-US", color_scheme="dark"
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=symbionts")
        page.locator("[data-test='invite-open-Ada']").click(timeout=SHOWN)

        change = ("call", "kt_change", f"at={notes}")
        kt_link(*change, "action=switch", "args.name=permgate")
        for one in (notes, drafts):
            kt_link("call", "kt_change", f"at={one}", "action=stop")
        for words in (
            "has Notes ask before it changes something",
            "Notes · stopped this session; it is saved",
        ):
            wait_until_sync(
                lambda: words
                in " ".join(page.locator("main, body").first.inner_text().split()),
                what=f"the page to say: {words}",
            )

        diff = agent.folder / "fix.diff"
        diff.write_text("--- a/x\n+++ b/x\n@@ -1 +1 @@\n-one\n+two\n")
        said = kt_link(
            *("ask", "user", "The fix is ready", "--show", "fix.diff"),
            *("--yes", "I merge it"),
        )
        [fix_id] = re.findall(r"q_[0-9a-f]{6}", said)
        page.locator("[data-test=rail-nav-waiting]").click(timeout=SHOWN)
        whole = page.locator("[data-test=symbiont-question]")
        page.locator("[data-test=question-show-0]").first.click(timeout=SHOWN)
        added = whole.locator(".kt-diff__line--added")
        added.first.click(timeout=SHOWN)
        whole.locator("[data-test=question-remark-words]").fill("say why")
        whole.locator("[data-test=question-remark-add]").click()
        whole.locator("[data-test=question-send]").click()
        assert "say why" in kt_link("wait", "--for", "30")
        diff.write_text("--- a/x\n+++ b/x\n@@ -1 +1 @@\n-one\n+three\n")
        kt_link("ask", "user", "--id", fix_id, "--show", "fix.diff")
        added.get_by_text("three").wait_for(timeout=SHOWN)
        yes = whole.locator("[data-test=question-yes]")
        while yes.is_visible():
            yes.click()
            page.wait_for_timeout(200)
        assert "yes" in kt_link("wait", "--for", "30")
        page.locator("[data-test=rail-nav-waiting]").wait_for(
            state="detached", timeout=SHOWN
        )
        whole.locator("[data-test=symbiont-question-close]").click()

        steps = [
            step
            for one in (notes, drafts)
            for step in (
                (f"history.more:{one}", f"Open the menu of {one}."),
                ("history.delete", f"Delete {one} here."),
            )
        ]
        given = [
            f"steps.{number}.{key}={value}"
            for number, step in enumerate(steps, 1)
            for key, value in zip(("control", "text"), step)
        ]
        wait_until_sync(
            lambda: "It is shown now" in kt_link("call", "kt_point", *given),
            what="the page to be the one in front",
        )
        note = page.locator("[data-test=point-note]")
        for number, (control, text) in enumerate(steps):
            note.get_by_text(text, exact=True).wait_for(timeout=SHOWN)
            page.locator(f"[data-control='{control}']:visible").click()
            if control == "history.delete":
                note.wait_for(state="hidden", timeout=SHOWN)
                page.locator(".el-message-box__btns .el-button--primary").click()
        note.wait_for(state="hidden", timeout=SHOWN)
        wait_until_sync(
            lambda: kt_link("call", "kt_look", "at=recent").strip()
            == "No saved session fits.",
            what="both sessions to be gone",
        )
    assert errors == []
