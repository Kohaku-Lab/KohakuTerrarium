"""E2E journey: a person lets another machine join, in the page.

A Gems leads them to the switch on the page Machines and frames it; it does not press it.
The person chooses "Only on this computer", turns it on, reads that a program has the port
and takes another one. They copy the command, and a second, real ``kt`` runs it as it is.
Its creature shows in the list. Switched off, the machine is away; switched on again on a phone, it is back in both.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import os
import platform
import re
import shlex
import socket
from contextlib import ExitStack

import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
STEPS = [{"control": "machine.switch", "text": "Turn this on when you want."}]
SCRIPT = [
    {
        "match": "use my other computer",
        "response": f"[/kt_point]\n@@steps={json.dumps(STEPS)}\n[kt_point/]",
    },
    {"response": "Nothing to do."},
]


def _creature(folder):
    folder.mkdir()
    (folder / "config.yaml").write_text(
        f"name: {folder.name}\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    return str(folder)


def _looks(page, name: str) -> None:
    """Keep pictures of the page for whoever wants to look, in every theme and width."""
    folder = os.environ.get("KT_TEST_PICTURES")
    if not folder:
        return
    for theme in ("dark", "light"):
        page.evaluate(
            "(dark) => document.documentElement.classList.toggle('dark', dark)",
            theme == "dark",
        )
        page.wait_for_timeout(400)
        page.screenshot(path=f"{folder}/{name}-{theme}.png")


def test_a_person_lets_another_machine_join(tmp_path, browser):
    kt, other = Kt(tmp_path / "home", SCRIPT), Kt(tmp_path / "other", ["Hello."])
    name, errors = platform.node().strip(), []
    taken = socket.create_server(("127.0.0.1", 0))
    with taken, kt.serve() as server, ExitStack() as running:
        busy = taken.getsockname()[1]
        switch = "/api/lab/joining"
        # On this computer alone from the first moment on.
        server.http.put(switch, json={"port": busy}).raise_for_status()
        ruby = _creature(tmp_path / "ruby")
        gem = server.post("/api/gems", {"name": "Ruby", "creature": ruby})
        diary = f"/api/gems/{gem['id']}"
        wait_until_sync(
            lambda: server.get(f"{diary}/diary")["entries"]
            and server.get(diary)["state"] != "working",
            what="the first wake to end",
            timeout=60,
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 860},
            locale="en-US",
            permissions=["clipboard-read", "clipboard-write"],
        )
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/sites/machines-join")
        toggle = page.locator("[data-control='machine.switch']:visible")
        group = page.locator("[data-test=join-switch]")
        toggle.wait_for(timeout=SHOWN)
        assert page.locator("[data-control='machine.add']").count() == 0
        page.locator("[data-control='machine.place:here']").click()
        page.locator("[data-control='machine.place:here'][aria-checked=true]").wait_for(
            timeout=SHOWN
        )
        _looks(page, "off")

        page.goto(f"{server.url}/?open=gems")
        page.locator("[data-test=gem-talk]").click(timeout=SHOWN)
        page.locator("textarea:visible").last.fill("How do I use my other computer?")
        page.get_by_role("button", name="Send message", exact=True).click()
        page.locator("[data-test=point-note]").get_by_text(STEPS[0]["text"]).wait_for(
            timeout=SHOWN
        )
        wait_until_sync(toggle.bounding_box, what="the switch in view")
        assert server.get(switch)["state"] == "closed", "only the person presses it"
        _looks(page, "framed")

        toggle.click()
        group.get_by_text(re.compile(f"another program uses port {busy}")).wait_for(
            timeout=SHOWN
        )
        _looks(page, "taken")
        page.locator("[data-test=join-more]").click()
        port = page.locator("[data-test=join-port] input")
        port.fill(str(free := free_port()))
        port.press("Enter")
        group.get_by_text(f"Open at ws://127.0.0.1:{free}").wait_for(timeout=SHOWN)
        own = page.locator("input[data-test=join-address]")
        own.fill("no address")
        own.press("Enter")
        group.get_by_text("That is no address", exact=False).wait_for(timeout=SHOWN)
        own.fill("")
        own.press("Enter")
        group.get_by_text(f"Open at ws://127.0.0.1:{free}").wait_for(timeout=SHOWN)
        _looks(page, "open")

        page.locator("[data-control='machine.add']").click()
        wait_until_sync(
            lambda: "kt client"
            in page.evaluate("() => navigator.clipboard.readText()"),
            what="the command on the clipboard",
        )
        command = page.evaluate("() => navigator.clipboard.readText()")
        program, *join = shlex.split(command)
        assert program == "kt"
        running.enter_context(other.start(*join))
        row = page.locator("tr", has_text=name)
        row.get_by_text("connected", exact=True).wait_for(timeout=90_000)
        bay = {"config_path": _creature(tmp_path / "bay"), "pwd": str(other.work)}
        server.post("/api/sessions/active/creature", {**bay, "on_node": name})
        said = page.locator("[data-test=join-running]")
        said.get_by_text(re.compile("^1 creature runs on other machines")).wait_for(
            timeout=SHOWN
        )
        assert "_host" not in page.evaluate("() => document.body.innerText")
        _looks(page, "joined")

        toggle.click()
        page.locator(f"[data-test='site-away-{name}']").wait_for(timeout=SHOWN)
        assert page.locator("[data-control='machine.add']").count() == 0
        _looks(page, "left")
        small = browser.new_page(viewport={"width": 390, "height": 844}, locale="en-US")
        small.on("pageerror", lambda error: errors.append(str(error)))
        small.goto(f"{server.url}/?open=settings/sites/machines-join")
        small.locator("[data-control='machine.switch']:visible").click(timeout=SHOWN)
        there = small.locator(f"[data-test='site-{name}']")
        there.wait_for(timeout=90_000)
        _looks(small, "phone")
        there.scroll_into_view_if_needed()
        _looks(small, "phone-list")
        small.locator("[data-control='machine.name']").click()
        small.locator("[data-control='machine.command']").wait_for(timeout=SHOWN)
        _looks(small, "phone-command")
        # The other window hears of it.
        row.get_by_text("connected", exact=True).wait_for(timeout=SHOWN)
    assert errors == []
