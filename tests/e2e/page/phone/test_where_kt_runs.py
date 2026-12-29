"""The app of a phone: it asks where KT runs, leads to a computer and back.

The Java of the app is played here: it tells the page where it is, and what the page asks
of it by an address of its own is done by the test. Real is everything in the page, the KT
of the phone and the one of the computer.
"""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.e2e._kt import Kt
from tests.e2e.page.outside.test_machines_page import _looks
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
OUTSIDE = "/api/remote-access"
SIZES = "/?open=settings/appearance/display"
JAVA = """
const place = %s
window.KohakuBridge = {
  place: () => JSON.stringify(place),
  nameComputer: (name) => window.tellJava("name", name),
  forgetComputer: (url) => window.tellJava("forget", url),
}
"""
# An app that keeps several addresses of a computer, or the list of the computers.
HANDS = """
const { known, listed, phone } = %s
window.KohakuBridge.hand = (what, json) => {
  const given = JSON.parse(json || "{}")
  if (what === "can")
    return JSON.stringify({ addresses: Boolean(known), computers: listed?.length })
  if (what === "computers" && location.origin === phone)
    return JSON.stringify({ computers: listed })
  if (what === "openNow")
    return JSON.stringify({ missing: given.open.filter((one) => !known.includes(one)) })
  if (["enter", "reach", "called"].includes(what)) window.tellJava(what, json)
  return "{}"
}
if (listed && location.origin !== phone)
  window.addEventListener("kt-open-host-picker", (asked) => {
    asked.stopImmediatePropagation()
    window.tellJava("list", "")
  }, true)
"""
FIELD = ".kt-chat-composer textarea:visible"
REACHED = """(address) => window.dispatchEvent(new CustomEvent("kt-hand", {
  detail: { what: "reached", detail: { address, unpaired: !address } },
}))"""


class App:
    """The app on a phone, whose own KT is at ``phone``."""

    def __init__(self, browser, phone: str) -> None:
        self.browser, self.phone = browser, phone
        self.computer = self.name = ""
        # The addresses it can come in by; None for an app that keeps only one.
        self.known: list[str] | None = None
        # The computers in its list; None for an app that leaves it to the page.
        self.listed: list[dict[str, str]] | None = None
        self.told: list[tuple[str, str]] = []
        self.kept, self.page = None, None

    def show(self, url: str, *, lost: bool = False, unpaired: bool = False):
        """Load ``url`` with what Java knows by now; cookies and storage stay."""
        if self.page:
            self.kept = self.page.context.storage_state()
            self.page.context.close()
        context = self.browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            locale="en-US",
            storage_state=self.kept,
        )
        context.expose_function("tellJava", lambda *said: self.told.append(said))
        place = {"phone": self.phone, "computer": self.computer, "name": self.name}
        context.add_init_script(
            JAVA % json.dumps({**place, "lost": lost, "unpaired": unpaired})
        )
        if self.known is not None or self.listed is not None:
            hands = {"known": self.known, "listed": self.listed, "phone": self.phone}
            context.add_init_script(HANDS % json.dumps(hands))
        self.page = context.new_page()
        self.page.set_default_timeout(SHOWN)
        # No event of Playwright tells of an address the browser cannot open.
        door = context.new_cdp_session(self.page)
        door.send("Page.enable")
        door.on("Page.frameRequestedNavigation", self._asked)
        self.page.goto(url)
        return self.page

    def _asked(self, event: dict) -> None:
        if event["url"].startswith("ktapp:"):
            self.told.append(("open", event["url"]))

    def part(self, name: str):
        return self.page.locator(f"[data-test='{name}']:visible")

    def places(self) -> None:
        """Open the list of places."""
        self.part("place-line").tap()
        self.part("hosts").wait_for()
        # A new sheet drops what still belongs to a double tap.
        self.page.wait_for_timeout(600)

    def heard(self, kind: str) -> str:
        """The next thing of this kind the page asked of the app."""

        def found():
            self.page.wait_for_timeout(50)
            return [said for said in self.told if said[0] == kind]

        said = wait_until_sync(found, what=f"the page to ask: {kind}", timeout=30)[0]
        self.told.remove(said)
        return said[1]

    def goes(self) -> tuple[str, dict[str, str]]:
        """Where the page wants to go: the place and what it says of it."""
        asked = urlsplit(self.heard("open"))
        values = parse_qs(asked.query)
        return asked.netloc, {name: value[0] for name, value in values.items()}


def look_of(page) -> tuple[bool, str]:
    """Whether the page is dark, and how large its text is, once KT has told it."""
    page.wait_for_function("localStorage.getItem('kt.look.own')", timeout=SHOWN)
    return tuple(
        page.evaluate(
            "[document.documentElement.classList.contains('dark'),"
            " document.documentElement.dataset.readingSize]"
        )
    )


def choose_text(page, size: str) -> None:
    """Choose the size on the page of settings, and wait until the server has it."""
    chosen = page.locator("[data-place=display]").get_by_text(size, exact=True)

    def keeps_it(answer) -> bool:
        asked = answer.request
        return asked.method == "POST" and f'"{size.lower()}"' in (asked.post_data or "")

    with page.expect_response(keeps_it, timeout=SHOWN) as kept:
        chosen.click(timeout=SHOWN)
    assert kept.value.json()["values"]["kt-reading-size"] == size.lower()


def test_the_app_leads_to_the_computer_and_back(tmp_path, browser):
    phone = Kt(tmp_path / "phone", None)
    phone.env["KT_PROFILE"] = "mobile"
    desk = Kt(tmp_path / "desk", [{"response": "Hello."}])
    desk.command = "tests.helpers.network.kt.home_network"
    with phone.serve() as here, desk.serve() as there:

        def outside(name: str):
            return wait_until_sync(
                lambda: there.get(OUTSIDE)[name], what=name, timeout=30
            )

        there.post("/api/setup/approvals", {"choice": "free"})
        # What is chosen at the computer is not the look of the phone that comes later.
        monitor = browser.new_context(color_scheme="dark", locale="en-US")
        at_desk = monitor.new_page()
        at_desk.goto(there.url + SIZES)
        choose_text(at_desk, "Larger")
        there.post("/api/settings/ui-prefs", {"values": {"kt.looks.size": "large"}})
        there.post(f"{OUTSIDE}/open", {"way": "home"})
        code = outside("code")
        computer = code["link"].partition("/#")[0]
        app = App(browser, here.url)

        # Before any way to a model: where KT runs, the computer first.
        app.show(here.url)
        app.part("setup-place").wait_for()
        assert app.part("setup-sources").count() == 0
        app.part("setup-place-computer").tap()
        _looks(app.page, "app-two-ways")
        # An address asks for no code, until it says that it lets in paired devices only.
        app.part("to-computer-way-direct").tap()
        address = app.part("to-computer-address")
        assert app.part("to-computer-code").count() == 0
        address.fill(there.url.removeprefix("http://"))
        app.part("to-computer-go").tap()
        assert app.goes() == ("computer", {"url": f"{there.url}/"})
        address.fill(computer.removeprefix("http://"))
        app.part("to-computer-go").tap()
        app.part("to-computer-code").fill(code["text"].lower())
        _looks(app.page, "app-address-pairs")
        app.part("to-computer-go").tap()
        where, wanted = app.goes()
        assert where == "computer"
        app.show(here.url)
        app.part("setup-place-computer").tap()
        # No camera here: the way of the code goes on with the address and the code.
        app.part("to-computer-way-scan").tap()
        app.part("to-computer-address").fill(computer.removeprefix("http://"))
        app.part("to-computer-code").fill(code["text"].lower())
        app.part("to-computer-go").tap()
        assert app.goes() == (where, wanted)

        # Nobody answers there: a button leads back to where all begins, in the app alone.
        app.computer = computer
        app.show(wanted["url"])
        app.page.get_by_text(outside("request")["number"]).wait_for()
        _looks(app.page, "pairing-waits")
        app.page.get_by_role("link", name="Back to this phone").tap()
        assert app.goes() == ("phone", {})
        app.show(computer)
        app.page.get_by_text("Scan the code on the computer").wait_for()
        app.page.get_by_role("link", name="Back to this phone").tap()
        assert app.goes() == ("phone", {})
        elsewhere = monitor.new_page()
        elsewhere.goto(computer)
        elsewhere.get_by_text("Scan the code on the computer").wait_for()
        assert elsewhere.get_by_role("link").count() == 0
        elsewhere.close()
        app.show(here.url)
        app.part("setup-place-computer").wait_for()

        # The page of the computer pairs the phone and says whose it is.
        there.post(f"{OUTSIDE}/code", {})
        code = outside("code")
        app.show(code["link"])
        request = outside("request")
        app.page.get_by_text(request["number"]).wait_for()
        there.post(f"{OUTSIDE}/requests/{request['id']}", {"allow": True})
        app.part("place-line").wait_for()
        app.name = app.heard("name")
        assert app.name and app.name in app.part("place-line").inner_text()
        assert app.part("setup-place").count() == 0
        assert look_of(app.page) == (False, "default")
        app.show(computer + SIZES)
        choose_text(app.page, "Smaller")
        app.show(f"{computer}/?open=lab")
        at_desk.reload()
        assert look_of(app.page) == (False, "smaller")
        assert look_of(at_desk) == (True, "larger")
        app.places()
        app.part("host-this-phone").locator("[data-test=host-use]").tap()
        assert app.goes() == ("phone", {"show": "chosen"})

        # The phone does not ask again, and keeps the computer in its list.
        app.show(f"{here.url}/#place=chosen")
        app.part("setup-way-creature").wait_for()
        assert app.part("setup-place").count() == 0
        app.places()
        app.part("host-use").filter(has_text=app.name).tap()
        assert app.goes() == ("computer", {"url": computer, "name": app.name})

        # A computer that did not answer is named, and the phone offered; it is there again.
        app.show(here.url, lost=True)
        app.part("lost-computer").get_by_text(app.name).first.wait_for()
        assert app.goes()[0] == "computer"
        app.part("lost-stay").tap()
        assert app.goes()[0] == "phone"

        # One that answers but does not prove that it knows the phone: pair again.
        app.show(here.url, lost=True, unpaired=True)
        card = app.part("lost-computer")
        card.get_by_text("may not be paired").wait_for()
        assert app.name in card.inner_text()
        _looks(app.page, "app-unpaired")
        assert app.goes()[0] == "computer"
        app.part("lost-scan").tap()
        app.part("to-computer-address").wait_for()
        app.show(here.url)

        # Removed at the phone, the app forgets it too.
        app.places()
        app.part("host-edit").last.tap()
        app.part("host-remove").tap()
        app.part("host-remove-yes").tap()
        assert app.heard("forget") == computer

    # The computer starts again: each has its own, also where the browser lost it.
    with desk.serve() as there:
        there.post(f"{OUTSIDE}/open", {"way": "home"})
        code = wait_until_sync(
            lambda: there.get(OUTSIDE)["code"], what="the address", timeout=30
        )
        assert code["link"].startswith(computer)
        app.show(computer)
        assert look_of(app.page) == (False, "smaller")
        app.page.evaluate("localStorage.clear()")
        app.show(computer)
        assert look_of(app.page) == (False, "smaller")
        for cookies in (monitor.cookies(), []):
            cleared = browser.new_context(color_scheme="dark", locale="en-US")
            cleared.add_cookies(cookies)
            again = cleared.new_page()
            again.goto(there.url)
            assert look_of(again) == (True, "larger")
            cleared.close()
        app.page.context.close()
        monitor.close()


def test_the_app_keeps_the_computers_and_shows_them_on_every_page(tmp_path, browser):
    """The page of a computer says how many there are and has the app show them, without
    learning where the others are. The page of the phone shows what the app has, whatever
    was in its own storage."""
    phone = Kt(tmp_path / "phone", None)
    phone.env["KT_PROFILE"] = "mobile"
    desk = Kt(tmp_path / "desk", [{"response": "Hello."}])
    with phone.serve() as here, desk.serve() as there:
        there.post("/api/setup/approvals", {"choice": "free"})
        other = "http://192.0.2.7:8031"
        app = App(browser, here.url)
        app.listed = [
            {"url": there.url, "name": "Desk"},
            {"url": other, "name": "Attic"},
        ]
        app.computer, app.name = there.url, "Desk"
        app.show(there.url)
        line = app.part("place-line")
        line.get_by_text("2 computers").wait_for()
        line.tap()
        app.heard("list")
        assert app.part("hosts").count() == 0
        assert "Attic" not in app.page.content() and other not in app.page.content()

        app.show(f"{here.url}/#place=list")
        rows = app.part("host-use")
        rows.filter(has_text="Attic").wait_for()
        assert rows.count() == 3
        app.part("host-edit").last.tap()
        app.part("host-name").fill("Loft")
        app.part("host-rename").tap()
        assert json.loads(app.heard("called")) == {"url": other, "name": "Loft"}

        # Removed on the page of a computer: it is gone here too, and the rest stays.
        app.listed = app.listed[:1]
        app.show(f"{here.url}/#place=list")
        app.part("host-use").filter(has_text="Desk").wait_for()
        assert app.part("host-use").count() == 2
        app.page.context.close()


def test_the_app_goes_on_at_another_address_of_the_computer(tmp_path, browser):
    """Paired once at home, the app gets to know the address for outside. Each time the
    address on its page closes, it goes on with the same conversation at the other one, and
    waits with that for the user while there is text in a field."""
    creature = tmp_path / "probe"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: probe\nsystem_prompt: hi\n")
    desk = Kt(tmp_path / "desk", [{"response": "Hello."}])
    desk.command = "tests.helpers.network.kt.home_network"
    ways = ("cloudflare_quick", "home")
    with desk.serve() as there:

        def addresses() -> dict[str, str]:
            rows = there.get(OUTSIDE)["openings"]
            return {
                one["way"]: one["address"] for one in rows if one["state"] == "open"
            }

        def opened(way: str) -> str:
            there.post(f"{OUTSIDE}/open", {"way": way})
            return wait_until_sync(lambda: addresses().get(way), what=way, timeout=60)

        there.post("/api/setup/approvals", {"choice": "free"})
        made = there.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(tmp_path), "name": "Tea"},
        )
        talk = f"/?open=session/{made['session_id']}"
        outside, home = (opened(way) for way in ways)
        app = App(browser, "http://127.0.0.1:9")
        app.computer, app.known = home, [home]
        app.show(there.get(OUTSIDE)["code"]["link"])
        request = wait_until_sync(
            lambda: there.get(OUTSIDE)["request"], what="the phone", timeout=30
        )
        there.post(f"{OUTSIDE}/requests/{request['id']}", {"allow": True})
        app.part("place-line").wait_for()

        # The app hears of the other address and brings the ticket there, as Java does.
        entry = json.loads(app.heard("enter"))
        assert (entry["address"], entry["stays"]) == (outside, False)
        ticket = {"ticket": entry["ticket"]}
        door = f"{outside}/pair/elsewhere"
        assert app.page.context.request.post(door, data=ticket).ok
        app.known.append(outside)
        app.show(home + talk)
        app.page.locator(FIELD).wait_for()

        # Away from home: it goes over by itself, and nobody is asked again.
        there.post(f"{OUTSIDE}/close", {"way": "home"})
        assert json.loads(app.heard("reach")) == {"but": home}
        app.page.evaluate(REACHED, outside)
        where, wanted = app.goes()
        assert (where, wanted) == ("over", {"address": outside, "path": talk})
        app.show(outside + talk)
        app.page.locator(FIELD).wait_for()
        assert len(there.get(OUTSIDE)["devices"]) == 1

        # What stands in a field is not left behind without a word.
        home = opened("home")
        app.page.locator(FIELD).fill("Not sent yet")
        there.post(f"{OUTSIDE}/close", {"way": "cloudflare_quick"})
        app.part("address-closed").wait_for()
        app.heard("reach")
        app.page.evaluate(REACHED, home)
        app.part("other-address").wait_for()
        assert not [said for said in app.told if said[0] == "open"]
        app.part("other-address").tap()
        where, wanted = app.goes()
        assert (where, wanted) == ("over", {"address": home, "path": talk})
        app.show(home + talk)
        app.page.locator(FIELD).fill("Not sent yet")

        # No address proves itself any more: a new start of the page leads to the pairing.
        there.post(f"{OUTSIDE}/close", {"way": "home"})
        app.heard("reach")
        app.page.evaluate(REACHED, "")
        again = app.part("other-address")
        again.get_by_text("Pair again").wait_for()
        with app.page.expect_event("framenavigated"):
            again.tap()
        app.page.context.close()
