"""KT on the home screen of a phone, reached through the guarded addresses.

On an iPhone the page there shares nothing with Safari, where a scanned code opens, so
its code is typed. Android installs the page with the pairing of its browser. A second
address opens beside the first one, and the phone uses both after one pairing.
The line of an iPhone's clock has the colour of the page below it, in both themes.
"""

import os

import pytest

from tests.e2e._kt import Kt
from tests.e2e.page.outside.test_machines_page import _looks
from tests.helpers.browser.top_edge import check_top_edge, expect_new_top_edge
from tests.helpers.network.kt.home_network import at_home
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
OUTSIDE = "/api/remote-access"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
)
PACKAGE = "kt-qa-words"
MANIFEST = f"""name: {PACKAGE}
version: 0.1.0
ui:
  sdk: ">=1.1,<2"
  entry: ui/index.js
  i18n: {{en: ui/en.json}}
  contributes:
    - {{kind: settings, id: words, label: QA words}}
"""
ENTRY = """export default (kt) => kt.registerSettingsSection("words", {
  template: `<p data-test="said">{{ said }}</p>`,
  setup: () => ({ said: kt.t("greeting") }),
})
"""
ON_HOME_SCREEN = "Object.defineProperty(navigator, 'standalone', { value: true })"


def test_kt_is_opened_from_the_home_screen(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Hello."}])
    at_home(kt)
    package = kt.home / "kt" / "packages" / PACKAGE / "ui"
    package.mkdir(parents=True)
    (package.parent / "kohaku.yaml").write_text(MANIFEST)
    (package / "index.js").write_text(ENTRY)
    (package / "en.json").write_text('{"greeting": "Good evening"}')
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
        page.get_by_role("textbox", name="Code").wait_for(timeout=SHOWN)
        check_top_edge(page)
        page.get_by_role("textbox", name="Code").fill(code["text"].lower())
        page.get_by_role("button", name="Connect").tap()
        request = outside("request")
        page.get_by_text(request["number"]).wait_for(timeout=SHOWN)
        server.post(f"{OUTSIDE}/requests/{request['id']}", {"allow": True})
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)
        check_top_edge(page)
        page.emulate_media(color_scheme="dark")
        expect_new_top_edge(page)
        check_top_edge(page)

        # A link to a session, as a notification opens it; Back leads to the first page.
        page.goto(f"{address}/?open=session/{made['session_id']}")
        page.locator(".kt-chat-composer textarea:visible").tap(timeout=SHOWN)
        check_top_edge(page)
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

        # What a package adds has its words there too.
        page.goto(f"{address}/?open=settings")
        page.get_by_text("QA words").locator("visible=true").first.tap(timeout=SHOWN)
        said = page.locator("[data-test=said]:visible")
        said.wait_for(timeout=SHOWN)
        assert said.inner_text() == "Good evening"

        # At the computer: the temporary address opens beside the home network.
        page_of_computer = f"{server.url}/?open=settings/remote"
        desk = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        desk.goto(page_of_computer)
        ways = desk.locator("[data-place=ways]:visible")
        ways.locator("[data-control='way.open:cloudflare_quick']").click(timeout=SHOWN)
        for way in ("home", "cloudflare_quick"):
            closes = ways.locator(f"[data-control='way.close:{way}']")
            closes.wait_for(timeout=SHOWN)
        link = desk.locator("[data-place=pairing] [data-link]")
        link.get_by_text("http://localhost").wait_for(timeout=SHOWN)
        desk.locator("[data-address-way=home]").click()
        link.get_by_text(address).wait_for(timeout=SHOWN)
        for width in (1440, 400) if os.environ.get("KT_TEST_PICTURES") else ():
            looks = {"width": width, "height": 1300}
            seen = browser.new_page(viewport=looks, locale="zh-TW")
            seen.goto(page_of_computer)
            seen.locator("[data-test=address-choice]:visible").wait_for(timeout=SHOWN)
            _looks(seen, f"two-open-{width}")
            seen.close()

        # On the phone: one tap leads to the other address, and nobody is asked.
        page.goto(f"{address}/?open=settings/remote")
        other = page.locator("[data-elsewhere=cloudflare_quick]:visible")
        other.wait_for(timeout=SHOWN)
        _looks(page, "phone-elsewhere")
        other.get_by_role("button").tap()
        page.wait_for_url("http://localhost:*/**", timeout=SHOWN)
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)
        assert len(server.get(OUTSIDE)["devices"]) == 2
        # The home network closes, and this address goes on.
        ways.locator("[data-control='way.close:home']").click()
        ways.locator("[data-control='way.open:home']").wait_for(timeout=SHOWN)
        page.reload()
        page.locator("[data-test=lab-headline]:visible").wait_for(timeout=SHOWN)
        ways.locator("[data-control='way.open:home']").click()
        closes = ways.locator("[data-control='way.close:home']")
        closes.wait_for(timeout=SHOWN)
        desk.close()
        wait_until_sync(
            lambda: [one["state"] for one in server.get(OUTSIDE)["openings"]]
            == ["open", "open"],
            what="both addresses",
            timeout=30,
        )

    # KT starts again: the phone gets in as before, until somebody closes the address.
    with kt.serve() as server:

        def state():
            return server.get(OUTSIDE)["state"]

        wait_until_sync(lambda: state() == "open", what="the address", timeout=60)
        assert [one["way"] for one in server.get(OUTSIDE)["openings"]] == ["home"]
        page.goto(f"{address}/?open=settings/remote")
        page.locator("[data-test=remote-device]:visible").wait_for(timeout=SHOWN)
        server.post(f"{OUTSIDE}/close", {})
        android.close()
    with kt.serve() as server:
        assert state() == "closed"
