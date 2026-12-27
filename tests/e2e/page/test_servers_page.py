"""E2E journey: a person gives one creature other MCP servers than the rest.

A server from Settings is for every creature. In the settings of a conversation they turn
it off for this creature, and paste one with a key for it alone: first with a program that
is not there, which says so, then the right one. A message later, on a page that is loaded
again and on a phone, the creature has the one and not the other. A second session has the
server for everyone; one that is added there for the whole project comes to the first,
where it is made one of that conversation alone, and one more is added in the menu of the
project and removed again. Needs what ``test_page.py`` needs.
"""

import json
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.network import odd_mcp_server

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
KEY = "Key-Of-The-Notes"
PROGRAM = [str(Path(odd_mcp_server.__file__))]
MODULES = "localStorage.setItem('kt.v2.settings.section', 'modules')"


def test_a_creature_has_a_server_of_its_own_and_leaves_one_out(tmp_path, browser):
    folder = tmp_path / "clerk"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    errors = []

    def new_page(width: int, height: int, **more):
        page = browser.new_page(
            viewport={"width": width, "height": height}, locale="en-US", **more
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(MODULES)
        return page

    def servers(page):
        """Go to the servers of the creature; returns how to find the row of one."""
        page.locator("[data-test=v2-tab-settings]:visible").click(timeout=SHOWN)
        page.get_by_text("MCP servers", exact=True).first.click(timeout=SHOWN)
        return lambda name: page.locator(f"[data-server={name}]:visible")

    kt = Kt(tmp_path / "home", ["Hello.", "Hello again."])
    with kt.serve() as server:
        calendar = {"name": "calendar", "command": sys.executable, "args": PROGRAM}
        server.post("/api/settings/mcp", calendar)
        work = tmp_path / "harbour"
        work.mkdir()
        body = {"config_path": str(folder), "name": "clerk", "pwd": str(work)}
        session = server.post("/api/sessions/active/agents", body)
        at = f"{server.url}/?open=session/{session['session_id']}"

        page = new_page(1280, 860)
        page.goto(at)
        row = servers(page)
        expect(row("calendar")).to_contain_text("for every creature")
        expect(row("calendar")).to_contain_text("84 tools", timeout=SHOWN)
        row("calendar").locator(".el-switch").click()
        expect(row("calendar")).not_to_contain_text("84 tools")

        notes = {"command": "no-such-program", "args": PROGRAM, "env": {"NOTES": KEY}}
        page.locator("[data-test=add-for-one-open]").click()
        text = page.locator("[data-test=add-for-one] textarea")
        add = page.locator("[data-test=add-for-one]").get_by_role("button", name="Add")
        text.fill(json.dumps({"mcpServers": {"notes": notes}}))
        add.click()
        expect(row("notes")).to_contain_text("no-such-program", timeout=SHOWN)
        page.locator("[data-test=add-for-one-open]").click()
        text.fill(json.dumps({"notes": notes | {"command": sys.executable}}))
        add.click()
        page.get_by_text("Already there and replaced: notes").wait_for(timeout=SHOWN)
        add.click()
        expect(row("notes")).to_contain_text("only this one")
        expect(row("notes")).to_contain_text("84 tools", timeout=SHOWN)
        server.post(
            f"/api/sessions/{session['session_id']}/creatures/{session['agent_id']}/chat",
            {"message": "Hi"},
        )
        page.close()

        phone = new_page(390, 844, has_touch=True, is_mobile=True)
        phone.goto(at)
        phone.locator("[data-test=touch-session-title]:visible").tap(timeout=SHOWN)
        phone.locator("[data-test=inside-tool-plugins]").tap(timeout=SHOWN)
        expect(phone.locator("[data-server=notes]:visible")).to_contain_text("84 tools")
        calendar = phone.locator("[data-server=calendar]:visible").get_by_role("switch")
        expect(calendar).not_to_be_checked()
        phone.close()
        phone = new_page(390, 844, has_touch=True, is_mobile=True)
        phone.goto(server.url)
        phone.locator("[data-test=lab-projects]:visible").tap(timeout=SHOWN)
        project = phone.locator("[data-test=project-row]:visible", has_text="harbour")
        project.locator("[data-test=project-more]").tap(timeout=SHOWN)
        phone.locator("[data-test=project-action-servers]").tap(timeout=SHOWN)
        window = phone.locator("[data-test=project-servers]")
        window.locator("[data-test=project-server-add]").tap(timeout=SHOWN)
        window.locator("textarea").tap(timeout=SHOWN)
        phone.close()

        other = server.post("/api/sessions/active/agents", body)
        page = new_page(1280, 860)
        page.goto(f"{server.url}/?open=session/{other['session_id']}")
        row = servers(page)
        expect(row("calendar")).to_contain_text("84 tools", timeout=SHOWN)
        expect(row("notes")).to_have_count(0)
        page.locator("[data-test=add-for-one-open]").click()
        plans = {"plans": {"command": sys.executable, "args": PROGRAM}}
        page.locator("[data-test=add-for-one] textarea").fill(json.dumps(plans))
        page.get_by_label("Every conversation of this project").check()
        page.locator("[data-test=add-for-one]").get_by_role(
            "button", name="Add"
        ).click()
        expect(row("plans")).to_contain_text("84 tools", timeout=SHOWN)
        page.goto(at)
        row = servers(page)
        expect(row("plans")).to_contain_text("this project", timeout=SHOWN)
        row("plans").locator("[data-test=server-whose]").click()
        page.locator("[data-test=server-for-session]:visible").click()
        expect(row("plans")).to_contain_text("this conversation", timeout=SHOWN)

        project = page.locator("[data-test=project-row]", has_text="harbour")
        project.hover()
        project.locator("[data-test=project-more]").click()
        page.locator("[data-test=project-action-servers]").click()
        window = page.locator("[data-test=project-servers]")
        calendar = window.locator("[data-server=calendar]")
        expect(calendar).to_contain_text("for every creature", timeout=SHOWN)
        calendar.locator(".el-switch").click()
        expect(calendar.get_by_role("switch")).not_to_be_checked(timeout=SHOWN)
        window.locator("[data-test=project-server-add]").click()
        window.locator("textarea").fill(json.dumps(plans))
        window.get_by_role("button", name="Add", exact=True).click()
        window.locator("[data-server=plans]").wait_for(timeout=SHOWN)
        window.locator("[data-test=project-server-remove]").click()
        expect(window.locator("[data-server=plans]")).to_have_count(0, timeout=SHOWN)
        page.close()
    assert errors == []
    saved = [*kt.home.rglob("*.kohakutr")]
    assert saved
    assert not [file.name for file in saved if KEY.encode() in file.read_bytes()]
