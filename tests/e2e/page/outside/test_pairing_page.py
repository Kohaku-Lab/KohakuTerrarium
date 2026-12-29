"""E2E journey: a person brings a computer of another network in, in the page at both ends.

The person opens a way for machines, and on the other computer pastes the command the host
shows into the page there. Both show one number; one press lets the computer in. The way
is closed and opened again: its address is a new one, which the page there takes over. Then
the computer is removed: the page there says so, and it leaves for good. It also knew the
pass code of the home network, so the host offers a new one at that moment. The computer
joins once more and leaves while the host is off: the page there says what is left to do.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import os

import pytest

from tests.e2e._kt import Kt, free_port
from tests.e2e.page.outside.test_machines_page import SHOWN, _looks
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

REMOTE = "/api/remote-access"
WIDTHS = (1440, 1000, 400)


def test_a_person_pairs_a_computer_of_another_network(tmp_path, browser):
    kt, desk = Kt(tmp_path / "home", ["Hello."]), Kt(tmp_path / "desk", ["Hello."])
    kt.command = desk.command = "tests.helpers.network.kt.tunnel"
    language = os.environ.get("KT_TEST_LANGUAGE", "en-US")
    errors = []

    def show(server, place: str, width: int):
        size = {"width": width, "height": 860}
        page = browser.new_page(viewport=size, locale=language)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/sites/{place}")
        return page

    def pictures(server, place: str, name: str) -> None:
        """Keep pictures in every width for whoever wants to look."""
        for width in WIDTHS if os.environ.get("KT_TEST_PICTURES") else ():
            page = show(server, place, width)
            on(page, f"[data-place={place}]").wait_for(timeout=SHOWN)
            page.wait_for_timeout(1500)
            _looks(page, f"{name}-{width}")
            page.close()

    def on(page, what: str):
        return page.locator(f"{what}:visible").first

    def joins_at_home(server) -> str:
        """The computer was a machine of the home network once, with this pass code."""
        joining = "/api/lab/joining"
        server.http.put(
            joining, json={"on": True, "place": "here", "port": free_port()}
        )
        at, token = (
            server.get(joining)["address"],
            server.get(f"{joining}/token")["token"],
        )
        with desk.start("client", "--host", at, "--token", token, "--name", "old"):
            wait_until_sync(
                lambda: server.get("/api/lab/status")["clients"], what="it", timeout=60
            )
        server.http.put(joining, json={"on": False})
        return token

    with kt.serve() as server, desk.serve() as there:
        try:
            token = joins_at_home(server)
            page = show(server, "machines-afar", 1280)
            opens = on(page, "[data-control='afar.open:cloudflare_quick']")
            opens.wait_for(timeout=SHOWN)
            pictures(server, "machines-afar", "host-1-closed")
            opens.click()
            command = on(page, "[data-test=pair-machine]").get_by_text("kt join")
            command.wait_for(timeout=SHOWN)
            pictures(server, "machines-pair", "host-2-code")

            other = show(there, "machines-joined", 400)
            on(other, "[data-control='joined.start']").click(timeout=SHOWN)
            _looks(other, "other-1-form-400")
            on(other, "[data-field=address]").fill(command.inner_text())
            on(other, "[data-action=ask]").click()
            number = on(other, "[data-number]")
            number.wait_for(timeout=SHOWN)
            shown = number.inner_text()
            pictures(there, "machines-joined", "other-2-number")
            asks = page.get_by_role("dialog").filter(has_text=shown)
            asks.wait_for(timeout=SHOWN)
            pictures(server, "machines-afar", "host-3-asks")
            asks.locator("[data-action=allow]").click()

            mine = on(other, "[data-joined]")
            mine.wait_for(timeout=60_000)
            paired = on(page, "[data-place=machines] [data-machine]")
            paired.wait_for(timeout=60_000)
            pictures(server, "machines", "host-4-paired")
            pictures(there, "machines-joined", "other-3-joined")

            on(page, "[data-action=close]").click()
            on(other, "[data-action=move]").wait_for(timeout=SHOWN)
            opens.click()
            moved = on(page, "[data-test=new-address]").get_by_text("kt join")
            moved.wait_for(timeout=SHOWN)
            pictures(server, "machines", "host-5-moved")
            on(other, "[data-action=move]").click()
            on(other, "[data-joined] [data-field=address]").fill(moved.inner_text())
            _looks(other, "other-4-moves-400")
            on(other, "[data-joined] button[type=submit]").click()
            moved.wait_for(state="detached", timeout=60_000)
            on(other, "[data-action=move]").wait_for(state="detached", timeout=SHOWN)

            paired.click()
            new_code = on(page, "[data-test=knows-code] [data-action=new-code]")
            new_code.wait_for(timeout=SHOWN)
            _looks(page, "host-6-knows-the-code-1280")
            new_code.click()
            new_code.wait_for(state="detached", timeout=SHOWN)
            server.http.put("/api/lab/joining", json={"on": True})
            assert server.get("/api/lab/joining/token")["token"] != token
            paired.wait_for(state="detached", timeout=SHOWN)
            wait_until_sync(
                lambda: there.get("/api/lab/joined")["hosts"][0]["state"] == "removed",
                what="the end of its pairing there",
            )
            pictures(there, "machines-joined", "other-5-removed")
            mine.locator("[data-action=leave]").click()
            mine.wait_for(state="detached", timeout=SHOWN)
            assert there.get("/api/lab/joined")["hosts"] == []

            # It joins again and leaves while the host is off, which has to be told there.
            code = server.post(f"{REMOTE}/machines/code", {})["machines"]["code"]
            joins = {"address": code["address"], "code": code["text"]}
            there.post("/api/lab/joined", joins)
            request = server.get(REMOTE)["request"]["id"]
            server.post(f"{REMOTE}/requests/{request}", {"allow": True})
            mine.wait_for(timeout=60_000)
            page.close()
            server.kill()
            mine.locator("[data-action=leave]").click()
            on(other, "[data-test=left-untold]").wait_for(timeout=SHOWN)
            _looks(other, "other-6-untold-400")
            mine.wait_for(state="detached", timeout=SHOWN)
        finally:
            desk.power_off()
    assert errors == []
