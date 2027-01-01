"""E2E journey: a person lets another machine join, in the page.

A Gems leads them to the switch on the page Machines and frames it; it does not press it.
The person chooses "Only on this computer", turns it on, reads that a program has the port
and takes another one. They copy the command, and a second, real ``kt`` runs it as it is.
Its creature shows in the list. Switched off, the machine is away; switched on again on a phone, it is back in both.

In the second journey a creature here gets one there to help it. The session stays in the
project of this computer, the page shows who works where, asks for the one there in the
name of its machine, and looks into the folders of that machine. That one freezes while
its creature asks: the person answers all the same, and once it runs again the work goes on.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import os
import platform
import re
import shlex
import socket
from contextlib import ExitStack

import psutil
import pytest
from PIL import Image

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


def test_a_session_whose_helper_works_on_another_machine(tmp_path, browser):
    bay = tmp_path / "bay"
    spawn = {"config_path": bay, "name": "bay", "machine": "desk", "task": "Tidy up."}
    asked = "\n".join(f"@@{name}={value}" for name, value in spawn.items())
    call = f"[/group_add_node]\n{asked}\n[group_add_node/]"
    kt = Kt(
        tmp_path / "home", [{"match": "Get help", "response": call}, "Bay is on it."]
    )
    tidy = "[/bash]\n@@command=echo tidy\n[bash/]"
    other = Kt(
        tmp_path / "other", [{"match": "Tidy up", "response": tidy}, "It is tidy."]
    )
    lead = _creature(tmp_path / "river")
    with open(_creature(bay) + "/config.yaml", "a", encoding="utf-8") as config:
        config.write(
            "tools:\n  - name: bash\n"
            "plugins:\n  - name: permgate\n    options:\n      gated_tools: [bash]\n"
        )
    Image.new("RGB", (320, 200), "teal").save(kt.work / "map.png")
    (other.work / "only-there").mkdir()
    door, errors = f"127.0.0.1:{free_port()}", []
    lab = ("--mode", "lab-host", "--lab-token", "for-this-test", "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", "for-this-test", "--name", "desk")
    with kt.serve(*lab) as server, other.start("lab-client", *join) as desk:
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"],
            what="the other machine",
            timeout=90,
        )
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": lead, "pwd": str(kt.work), "on_node": "_host"},
        )
        sid = made["session_id"]
        server.post(
            f"/api/sessions/{sid}/creatures/river/input",
            {"content": "Get help", "event_id": "help"},
        )

        def rows() -> list:
            return server.get("/api/sessions/open")

        wait_until_sync(
            lambda: [row.get("waiting") for row in rows()] == [["bay"]],
            what="the helper to ask",
            timeout=60,
        )
        wait_until_sync(
            lambda: [
                (one["path"], one["node"])
                for one in server.get("/api/projects")["projects"]
            ]
            == [(str(kt.work), None)],
            what="the session to be in one project",
        )
        [row] = rows()
        assert (row["node_id"], row["pwd"]) == ("_host", str(kt.work))
        assert all(one["look"] for one in row["creatures"]), "each has its picture"
        assert row["also_in"] == []
        far = server.post("/api/projects", {"path": str(other.work), "node": "desk"})
        assert rows()[0]["also_in"] == [far["id"]]

        for name, size in (("wide", (1280, 860)), ("phone", (390, 844))):
            page = browser.new_page(
                viewport=dict(zip(("width", "height"), size)), locale="en-US"
            )
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"{server.url}/?open=history")
            line = page.locator("[data-test^='history-row-']:visible")
            line.get_by_text("also on desk").wait_for(timeout=SHOWN)
            assert line.count() == 1
            _looks(page, f"team-{name}-history")
            walk = _team_on_a_phone if name == "phone" else _team_in_a_window
            walk(page, str(other.work), far["id"])
            page.close()

        def calls() -> int:
            counters = server.get("/api/metrics/snapshot")["counters"]
            return sum(counters.get("llm_calls_total", {}).values())

        assert calls() == 3, "two of river here, one of bay there"
        there = psutil.Process(desk.process.pid)
        there = [there, *there.children(recursive=True)]
        for process in there:
            process.suspend()
        try:
            wait_until_sync(
                lambda: server.get("/api/lab/status")["away"],
                what="the machine to count as away",
                timeout=60,
            )
            page = browser.new_page(
                viewport={"width": 1280, "height": 860}, locale="en-US"
            )
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"{server.url}/?tabs=stats")
            page.locator("[data-test=stats-not-counted]").wait_for(timeout=SHOWN)
            _looks(page, "away-stats")
            small = browser.new_page(
                viewport={"width": 390, "height": 844}, locale="en-US"
            )
            _answers_while_it_is_away(page, small, server)
        finally:
            for process in there:
                process.resume()
        page.get_by_text("It is tidy.").first.wait_for(timeout=60_000)
        # The page asks from time to time what the server still holds.
        page.locator("[data-test=answer-awaits]:visible").wait_for(
            state="hidden", timeout=SHOWN
        )
        # One more of bay there, and one of river, which hears that bay is done.
        wait_until_sync(lambda: calls() == 5, what="the call there to count")
        _looks(page, "away-back")
        small = browser.new_page(viewport={"width": 390, "height": 844}, locale="en-US")
        _removed_and_read(page, small, server, sid)
    assert errors == []


def _removed_and_read(page, small, server, sid: str) -> None:
    """The user removes bay: the team stays one row, and what bay did can be read in it."""
    [row] = server.get("/api/sessions/open")
    bay = next(one for one in row["creatures"] if one["name"] == "bay")
    path = f"/api/sessions/active/{sid}/creatures/{bay['creature_id']}"
    server.http.delete(path).raise_for_status()
    page.goto(f"{server.url}/?open=history")
    row = page.locator("[data-test^='history-row-']:visible")
    row.get_by_role("button", name="Open", exact=True).click(timeout=SHOWN)
    left = page.locator("[data-test=status-left]:visible")
    page.locator("[data-test=v2-tab-status]:visible").first.click(timeout=SHOWN)
    left.locator("summary").click(timeout=SHOWN)
    left.get_by_text("desk").wait_for(timeout=SHOWN)
    _looks(page, "removed-status")
    left.get_by_role("button", name="bay").click()
    page.get_by_text("It is tidy.").first.wait_for(timeout=SHOWN)
    _looks(page, "removed-read")
    for one in (page, small):
        one.goto(f"{server.url}/?open=history")
        rows = one.locator("[data-test^='history-row-']:visible")
        rows.first.wait_for(timeout=SHOWN)
        assert rows.count() == 1
    _looks(small, "removed-phone-history")


def _answers_while_it_is_away(page, small, server) -> None:
    """Find in every list what bay asks and allow it in ``page``; the phone hears of it."""
    later = re.compile("desk gets the answer once it is back")

    def asked() -> list:
        [row] = server.get("/api/sessions/open")
        return [row["to_decide"], *(one["away_at"] for one in row["questions"])]

    wait_until_sync(lambda: asked() == [1, "desk"], what="the question in the list")
    small.goto(f"{server.url}/?tabs=waiting")
    small.locator("[data-test=waiting-later]:visible").get_by_text(later).wait_for(
        timeout=SHOWN
    )
    _looks(small, "away-phone-list")
    small.goto(f"{server.url}/?open=history")
    small.locator("[data-test=history-waits]:visible").wait_for(timeout=SHOWN)
    small.locator("[data-test^='history-row-']:visible").click(timeout=SHOWN)
    small.get_by_text("bay", exact=True).last.click(timeout=SHOWN)
    small.locator("[data-test=prompt-later]:visible").get_by_text(later).wait_for(
        timeout=SHOWN
    )
    _looks(small, "away-phone-question")

    page.goto(f"{server.url}/?open=history")
    _open_helper(page)
    page.locator("[data-test=answer-later]:visible").get_by_text(later).wait_for(
        timeout=SHOWN
    )
    _looks(page, "away-question")
    page.get_by_role("button", name="Allow once").click()
    waits = page.locator("[data-test=answer-awaits]:visible", has_text="desk").first
    waits.wait_for(timeout=SHOWN)
    told = page.locator("[data-test=said-status]").get_by_text(
        re.compile("Allow once.*desk")
    )
    told.first.wait_for(state="attached", timeout=SHOWN)
    page.reload()
    waits.wait_for(timeout=SHOWN)
    _looks(page, "away-answered")
    small.get_by_text(later).first.wait_for(state="hidden", timeout=SHOWN)
    _looks(small, "away-phone-answered")
    assert asked() == [0]
    small.close()


def _open_helper(page) -> None:
    page.locator("[data-test=project-row]:visible", has_not_text="desk").click(
        timeout=SHOWN
    )
    inside = page.locator("[data-test=project-sessions]:visible")
    inside.locator("div[data-test^='project-session-']").click(timeout=SHOWN)
    helper = page.locator("[data-test='switch-bay']:visible").first
    helper.get_by_text("desk").wait_for(timeout=SHOWN)
    helper.click()


def _team_in_a_window(page, there: str, far: str) -> None:
    """Read the helper's question and a picture, and look for a folder on its machine."""

    def part(name: str):
        return page.locator(f"[data-test='{name}']:visible").first

    _open_helper(page)
    part(f"project-{far}").locator("[data-test=project-name]").click()
    team = part(f"project-{far}").locator("[data-test=teams-here] button")
    team.wait_for(timeout=SHOWN)
    assert page.locator("[data-test=project-sessions-empty]").count() == 0
    _looks(page, "team-wide-project")
    part("confirm-machine").get_by_text("desk").wait_for(timeout=SHOWN)
    assert part("conversation-rail").locator("[data-look]").count() == 2
    _looks(page, "team-wide-chat")

    part("v2-tab-workspace").click()
    part("v2-file-tree").get_by_text("map.png").click(timeout=SHOWN)
    wait_until_sync(
        lambda: page.evaluate(
            "() => [...document.querySelectorAll('[data-test=v2-editor-column] img')]"
            ".some((one) => one.naturalWidth === 320)"
        ),
        what="the picture",
    )
    _looks(page, "team-wide-picture")

    part("rail-new-session").click()
    part("works-at-open").click()
    part("place-desk").click()
    wait_until_sync(
        lambda: part("new-pwd-input").input_value().endswith("other"),
        what="the first folder of that machine",
    )
    part("new-pwd-input").fill(there)
    part("new-pwd-browse").click()
    page.locator("[data-testid=entry-name]", has_text="only-there").wait_for(
        timeout=SHOWN
    )
    page.get_by_role("dialog").get_by_text("· desk").wait_for(timeout=SHOWN)
    _looks(page, "team-wide-folders")


def _team_on_a_phone(page, there: str, far: str) -> None:
    """Read the question and look for a folder on that machine with a finger."""

    def part(name: str):
        return page.locator(f"[data-test='{name}']:visible").first

    part("waiting-pill").click()
    part("prompt-machine").get_by_text("desk").wait_for(timeout=SHOWN)
    _looks(page, "team-phone-question")
    page.clock.install()
    page.reload()
    part("touch-back").click(timeout=SHOWN)
    part("touch-nav-dashboard").click(timeout=SHOWN)
    part(f"lab-project-{far}").locator("[data-test=lab-project-open]").click()
    part("teams-here").wait_for(timeout=SHOWN)
    assert page.locator("[data-test=history-empty]").count() == 0
    _looks(page, "team-phone-project")
    part("touch-nav-dashboard").click(timeout=SHOWN)
    part("lab-new").click(timeout=SHOWN)
    # A new sheet drops what still belongs to the double tap that opened it.
    page.clock.fast_forward(600)
    part("works-at-open").click()
    part("place-desk").click()
    part("new-where-more").click()
    part("new-folder-path").fill(there)
    part("new-folder-path").press("Enter")
    part("new-dir-only-there").wait_for(timeout=SHOWN)
    part("new-folder-sheet").get_by_text("· desk").wait_for(timeout=SHOWN)
    _looks(page, "team-phone-folders")
