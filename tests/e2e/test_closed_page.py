"""KT is used from a phone whose page is closed: what waits for its user still reaches it.

The browser of the test has no push service, so the phone gets its address and keys from
the test, and what KT sends there is opened with them and given to the phone's worker.
The browser gives the phone another address meanwhile, and a Gems finds something out.
"""

import json

import httpx
import pytest

from tests.e2e._kt import Kt, free_port
from tests.helpers.gem_life import call
from tests.helpers.local_server import serving
from tests.helpers.push_service import PushService, Subscription, sender_of
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
ASKS = "[/ask]\n@@question=Which colour?\n@@wait=true\n[ask/]"

# What a phone with a push service has, whose user allows notifications when asked; the
# subscription outlives the page.
PHONE = """
  const KEPT = "test.subscription", ALLOWED = "test.allowed"
  window.Notification = class {
    static get permission() { return localStorage.getItem(ALLOWED) || "default" }
    static async requestPermission() {
      localStorage.setItem(ALLOWED, "granted")
      return "granted"
    }
  }
  const made = (kept) => ({
    options: { applicationServerKey: Uint8Array.from(kept.key).buffer },
    toJSON: () => ({ endpoint: kept.endpoint, keys: kept.keys }),
    unsubscribe: async () => (localStorage.removeItem(KEPT), true),
  })
  PushManager.prototype.getSubscription = async () => {
    const kept = localStorage.getItem(KEPT)
    return kept && made(JSON.parse(kept))
  }
  PushManager.prototype.subscribe = async ({ applicationServerKey, userVisibleOnly }) => {
    if (!userVisibleOnly) throw new TypeError("not allowed")
    const kept = { ...GIVEN, key: [...new Uint8Array(applicationServerKey)] }
    localStorage.setItem(KEPT, JSON.stringify(kept))
    return made(kept)
  }
"""

# The notifications of the phone, which this Chromium does not show.
SHOWS = """() => {
  self.shown = []
  self.registration.showNotification = async (title, options) => {
    self.shown = self.shown.filter((one) => one.tag !== options.tag)
    const close = () => { self.shown = self.shown.filter((one) => one.tag !== options.tag) }
    self.shown.push({ title, ...options, close })
  }
  self.registration.getNotifications = async ({ tag } = {}) =>
    self.shown.filter((one) => !tag || one.tag === tag)
}"""
# The browser ends the subscription and lets the worker make another one.
RENEWED = """async (given) => {
  let key
  PushManager.prototype.subscribe = async ({ applicationServerKey }) => {
    key = applicationServerKey
    return { toJSON: () => given }
  }
  const event = new Event("pushsubscriptionchange")
  let done
  event.waitUntil = (work) => { done = work }
  self.dispatchEvent(event)
  await done
  return key
}"""
PUSHED = """async (text) => {
  const event = new PushEvent("push", { data: text })
  let done
  event.waitUntil = (work) => { done = work }
  self.dispatchEvent(event)
  await done
  return self.shown.map(({ title, body, data }) => ({ title, body, data }))
}"""


FOUND = "**Three** of the [tulips](https://x.example/t) bloom."


def _painter(folder):
    creature = folder / "painter"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You paint.\ntool_format: bracket\n"
        "tools: [{name: ask, type: builtin}]\n"
    )
    return creature


def test_a_closed_phone_hears_what_waits(tmp_path, browser):
    script = [
        {"match": "Paint the shed", "response": ASKS},
        {"match": "Green", "response": "Green it is."},
        {"match": "Paint the fence", "response": ASKS},
        {"match": "Blue", "response": "Blue it is."},
        {"match": "Paint the gate", "response": ASKS},
        {"match": "Sweep", "response": "All of the yard is swept."},
        {
            "match": "your first wake",
            "response": call("kt_send", to="user", text=FOUND),
        },
        {"response": "Hello."},
    ]
    kt = Kt(tmp_path / "home", script)
    kt.command = "tests.helpers.kt_push_service"
    creature = _painter(tmp_path)
    service, mine, theirs = PushService(), Subscription("phone"), Subscription("tablet")
    anew = Subscription("phone-again")
    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve() as server:
            server.post("/api/setup/approvals", {"choice": "free"})
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(tmp_path), "name": "Shed"},
            )
            session, one = made["session_id"], made["creatures"][0]["creature_id"]

            def say(words: str) -> None:
                server.post(
                    f"/api/sessions/{session}/creatures/{one}/input",
                    {"content": words, "event_id": words},
                )

            def devices() -> list[dict]:
                return server.get("/api/push")["devices"]

            def sent(*to: Subscription) -> list[dict]:
                """The next message of each device, opened with its keys."""
                came = {(message := service.next()).path: message for _ in to}
                opened = []
                for device in to:
                    message = came[device.endpoint.removeprefix("https://push.example")]
                    key, claims = sender_of(message.headers["authorization"])
                    assert key == server.get("/api/push")["key"]
                    assert claims["aud"] == "https://push.example"
                    assert int(message.headers["ttl"]) > 0
                    opened.append(json.loads(device.read(message.body)))
                return opened

            errors = []
            phone = browser.new_context(
                viewport={"width": 390, "height": 844},
                locale="en-US",
                has_touch=True,
                is_mobile=True,
            )
            given = {"endpoint": mine.endpoint, "keys": mine.keys}
            phone.add_init_script(f"const GIVEN = {json.dumps(given)};{PHONE}")

            def open_page(context, place: str):
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"{server.url}/?open={place}")
                return page

            def part(page, name: str):
                return page.locator(f'[data-test="{name}"]:visible').first

            # Switched on in Settings, and tried there.
            page = open_page(phone, "settings/notifications")
            page.locator("[data-push-switch]:visible").click(timeout=SHOWN)
            page.locator("[data-push-try]:visible").click(timeout=SHOWN)
            (tried,) = sent(mine)
            assert tried["do"] == "show" and tried["title"] and tried["body"]
            assert [device["trouble"] for device in devices()] == [""]
            (worker,) = phone.service_workers
            worker.evaluate(SHOWS)
            (notice,) = worker.evaluate(PUSHED, json.dumps(tried))
            assert notice["title"] == tried["title"]
            # A second device of the same user.
            body = {
                "endpoint": theirs.endpoint,
                "keys": theirs.keys,
                "key": server.get("/api/push")["key"],
                "words": {"waitingBody": "{target}", "completedBody": "{target}"},
            }
            tablet = server.http.put("/api/push/devices", json=body).json()["id"]

            # While the page is in front on the phone, only the other device hears of it.
            page.goto(f"{server.url}/?open=lab")
            part(page, "lab-headline").wait_for(timeout=SHOWN)
            say("Paint the shed")
            (asked,) = sent(theirs)
            assert "Shed" in asked["body"] and "Which colour?" not in asked["body"]
            page.goto(f"{server.url}/?open=session/{session}")
            part(page, "question-words").fill("Green")
            part(page, "question-send").click()
            # Answered on one, it goes away on the other.
            (over,) = sent(theirs)
            assert (over["do"], over["id"]) == ("close", asked["id"])
            page.get_by_text("Green it is.").first.wait_for(timeout=SHOWN)

            # The page is closed: the phone hears of the question, and a tap opens it.
            page.goto("about:blank")
            say("Paint the fence")
            to_phone, to_tablet = sent(mine, theirs)
            assert to_phone["id"] == to_tablet["id"] != asked["id"]
            assert "Which colour?" in to_phone["body"]
            shown = worker.evaluate(PUSHED, json.dumps(to_phone))
            (notice,) = [one for one in shown if one["data"]["id"] == to_phone["id"]]
            page.goto(notice["data"]["page"])
            part(page, "question-words").wait_for(timeout=SHOWN)
            page.goto("about:blank")

            # Answered at a computer, the notification of the phone goes.
            computer = browser.new_context(locale="en-US")
            desk = open_page(computer, f"session/{session}")
            part(desk, "question-words").fill("Blue")
            part(desk, "question-send").click()
            closed, _ = sent(mine, theirs)
            assert closed["do"] == "close"
            left = worker.evaluate(PUSHED, json.dumps(closed))
            assert to_phone["id"] not in [one["data"]["id"] for one in left]
            desk.get_by_text("Blue it is.").first.wait_for(timeout=SHOWN)
            computer.close()

            # A turn the user asked for has ended.
            say("Sweep the yard")
            ended, _ = sent(mine, theirs)
            assert "All of the yard is swept." in ended["body"]
            assert ended["place"] == ["session", session]
            # Seen on one device, it is no news on the others.
            page.goto(f"{server.url}/?open=session/{session}")
            (over,) = sent(theirs)
            assert (over["do"], over["id"]) == ("close", ended["id"])

            # The browser of the phone gets another address while the page is closed.
            page.goto("about:blank")
            given = {"endpoint": anew.endpoint, "keys": anew.keys}
            assert worker.evaluate(RENEWED, given) == server.get("/api/push")["key"]
            assert len(devices()) == 2
            changed = (
                f"JSON.stringify({{ ...JSON.parse(kept), ...{json.dumps(given)} }})"
            )
            phone.add_init_script(
                'const kept = localStorage.getItem("test.subscription");'
                f'if (kept) localStorage.setItem("test.subscription", {changed})'
            )

            # A Gems has a result: both hear of it, and a tap opens the Gems.
            gem = server.post(
                "/api/gems",
                {
                    "name": "Ruby",
                    "creature": str(creature),
                    "settings": {"quiet_from": "00:00", "quiet_to": "00:00"},
                },
            )
            result, _ = sent(anew, theirs)
            assert (
                result["title"] == "Ruby"
                and "Three of the tulips bloom." in result["body"]
            )
            shown = worker.evaluate(PUSHED, json.dumps(result))
            (notice,) = [one for one in shown if one["data"]["id"] == result["id"]]
            page.goto(notice["data"]["page"])
            page.get_by_text("tulips").first.wait_for(timeout=SHOWN)
            # Opened on one, it goes away on the other.
            (over,) = sent(theirs)
            assert (over["do"], over["id"]) == ("close", result["id"])
            assert server.get("/api/gems")[0]["id"] == gem["id"]

            # The browser of the other one ended its subscription; the phone switches off.
            service.answers = [410]
            server.post(f"/api/push/devices/{tablet}/try", {})
            service.next()
            assert len(devices()) == 1
            page.goto(f"{server.url}/?open=settings/notifications")
            page.locator("[data-push-switch]:visible").click(timeout=SHOWN)
            wait_until_sync(lambda: devices() == [], what="no device")
            kept = page.evaluate("localStorage.getItem('test.subscription')")
            assert kept is None
            say("Paint the gate")
            page.goto(f"{server.url}/?open=session/{session}")
            part(page, "question-words").wait_for(timeout=SHOWN)
            assert service.none_came()
            assert errors == []
            phone.close()


def test_each_account_hears_of_its_own_also_after_a_restart(tmp_path):
    asks = {"match": "Paint", "response": ASKS}
    kt = Kt(tmp_path / "home", [asks, asks, {"response": "Hello."}])
    kt.command = "tests.helpers.kt_push_service"
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    creature, port = _painter(tmp_path), free_port()
    service, phones = PushService(), {
        name: Subscription(name) for name in ("ann", "bob")
    }
    accounts = {name: {"username": name, "password": f"of-{name}"} for name in phones}

    def switch_on(http: httpx.Client, name: str) -> str:
        phone = phones[name]
        key = http.get("/api/push").json()["key"]
        words = {"waitingBody": "{target}", "completedBody": "{target}"}
        body = {"endpoint": phone.endpoint, "keys": phone.keys, "key": key}
        answer = http.put("/api/push/devices", json={**body, "words": words})
        assert answer.status_code == 200, answer.text
        return answer.json()["id"]

    def heard() -> tuple[str, dict]:
        """Who was sent the next message, and what it says."""
        message = service.next()
        name = message.path.removeprefix("/")
        return name, json.loads(phones[name].read(message.body))

    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve(port=port) as server, httpx.Client(base_url=server.url) as bob:
            server.post("/api/auth/first-admin", accounts["ann"])
            server.post("/api/auth/users", accounts["bob"])
            assert bob.post("/api/auth/login", json=accounts["bob"]).is_success
            # Nobody has started anything yet.
            switch_on(server.http, "ann")
            bobs = switch_on(bob, "bob")
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(tmp_path), "name": "Shed"},
            )
            one = made["creatures"][0]["creature_id"]
            chat = f"/api/sessions/{made['session_id']}/creatures/{one}/input"
            server.post(chat, {"content": "Paint it", "event_id": "1"})
            name, asked = heard()
            assert name == "ann" and asked["asks"]
            logins = dict(server.http.cookies), dict(bob.cookies)

        # The question still waits; it is not told again, but what comes then is.
        with kt.serve(port=port) as server, httpx.Client(base_url=server.url) as bob:
            server.http.cookies.update(logins[0])
            bob.cookies.update(logins[1])

            def session() -> dict | None:
                rows = server.get("/api/sessions/open")
                return rows[0] if rows and rows[0]["is_live"] else None

            row = wait_until_sync(session, what="the session", timeout=60)
            running = f"/api/sessions/active/{row['runtime_id']}/creatures"
            one = server.get(running)[0]["creature_id"]
            chat = f"/api/sessions/{row['runtime_id']}/creatures/{one}/input"
            server.post(chat, {"content": "Hi", "event_id": "2"})
            name, ended = heard()
            assert (name, ended["asks"]) == ("ann", "")

            # Ann signs out there, and her phone hears nothing more.
            server.post("/api/auth/logout", {})
            server.post("/api/auth/login", accounts["ann"])
            assert server.get("/api/push")["devices"] == []
            server.post(chat, {"content": "Paint more", "event_id": "3"})
            wait_until_sync(
                lambda: len((session() or {}).get("questions") or ()) > 1,
                what="the second question",
            )
            assert bob.post(f"/api/push/devices/{bobs}/try").json()["sent"]
            assert heard()[0] == "bob" and service.none_came()
