"""KT on the home screen of a phone, reached through the guarded address.

On an iPhone the page there shares nothing with Safari, where a scanned code opens, so
its code is typed. Android installs the page with the pairing of its browser.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
OUTSIDE = "/api/remote-access"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
)
ON_HOME_SCREEN = "Object.defineProperty(navigator, 'standalone', { value: true })"


def test_kt_is_opened_from_the_home_screen(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Hello."}])
    kt.command = "tests.helpers.network.kt.home_network"
    creature = tmp_path / "probe"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: probe\nsystem_prompt: hi\n")
    phone = {"width": 390, "height": 844}
    touch = {"viewport": phone, "has_touch": True, "is_mobile": True, "locale": "en-US"}
    with kt.serve() as server:

        def outside(name: str):
            return wait_until_sync(
                lambda: server.get(OUTSIDE)[name], what=name, timeout=30
            )

        server.post("/api/setup/approvals", {"choice": "free"})
        made = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(tmp_path), "name": "Tea"},
        )
        server.post(f"{OUTSIDE}/open", {"way": "home"})
        code = outside("code")
        address = code["link"].partition("/#")[0]

        iphone = browser.new_context(**touch, user_agent=IPHONE)
        iphone.add_init_script(ON_HOME_SCREEN)
        page = iphone.new_page()
        page.goto(address)
        page.get_by_role("textbox", name="Code").fill(code["text"].lower())
        page.get_by_role("button", name="Connect").tap()
        request = outside("request")
        page.get_by_text(request["number"]).wait_for(timeout=SHOWN)
        server.post(f"{OUTSIDE}/requests/{request['id']}", {"allow": True})
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)

        # A link to a session, as a notification opens it; Back leads to the first page.
        page.goto(f"{address}/?open=session/{made['session_id']}")
        page.locator(".kt-chat-composer textarea:visible").tap(timeout=SHOWN)
        page.wait_for_timeout(100)
        page.go_back()
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)
        iphone.close()

        # Android: with the pairing, everything Chrome needs to install the page is there.
        server.post(f"{OUTSIDE}/code", {})
        code = outside("code")
        android = browser.new_context(**touch)
        page = android.new_page()
        page.goto(code["link"])
        request = outside("request")
        server.post(f"{OUTSIDE}/requests/{request['id']}", {"allow": True})
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)
        chrome = android.new_cdp_session(page)
        assert chrome.send("Page.getAppManifest")["errors"] == []
        errors = chrome.send("Page.getInstallabilityErrors")["installabilityErrors"]
        assert {error["errorId"] for error in errors} <= {"in-incognito"}

    # KT starts again: the phone gets in as before, until somebody closes the address.
    with kt.serve() as server:

        def state():
            return server.get(OUTSIDE)["state"]

        wait_until_sync(lambda: state() == "open", what="the address", timeout=60)
        page.goto(address)
        page.get_by_text("Tea").first.wait_for(timeout=SHOWN)
        server.post(f"{OUTSIDE}/close", {})
        android.close()
    with kt.serve() as server:
        assert state() == "closed"
