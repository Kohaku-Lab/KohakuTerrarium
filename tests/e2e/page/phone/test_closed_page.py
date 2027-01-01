"""KT is used from a phone whose page is closed: what waits for its user still reaches it.

The browser of the test has no push service, so the phone gets its address and keys from
the test, and what KT sends there is opened with them and given to the phone's worker.
The browser gives the phone another address meanwhile, and a Gems finds something out.
What nobody answers goes from the phone too: taken back, too late, or let through for ever.
Two servers that share one KT tell it each thing once, whichever of them runs, sleeps or ends.
What another person gave is told too, also to somebody whose creatures all rest.
"""

import json

import httpx
import pytest
from PIL import Image

from tests.e2e._kt import Kt, free_port
from tests.helpers.managers.gem_life import call
from tests.helpers.network.ports import OWN_CONNECTIONS
from tests.helpers.network.local_server import serving
from tests.helpers.network.push_service import PushService, Subscription, sender_of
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
# What a page finds of them, by their ids.
LEFT = """
  if (window.ServiceWorkerRegistration)
    ServiceWorkerRegistration.prototype.getNotifications = async () =>
      (await leftOnPhone()).map((id) => ({ data: { id }, close: () => closeOnPhone(id) }))
"""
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
# Whether the page knows this browser by one of these ids.
KNOWN_AS = """(ids) => Object.entries(localStorage).some(
  ([key, kept]) => key.startsWith("kt.push.") && ids.includes(JSON.parse(kept)?.id)
)"""
PUSHED = """async (text) => {
  const event = new PushEvent("push", { data: text })
  let done
  event.waitUntil = (work) => { done = work }
  self.dispatchEvent(event)
  await done
  return self.shown.map(({ title, body, silent, data }) => ({ title, body, silent, data }))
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
    kt.command = "tests.helpers.network.kt.push_service"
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
            assert not notice["silent"]
            # Told once more, as after a KT that was ended, it is one and makes no sound.
            again = worker.evaluate(PUSHED, json.dumps(to_phone))
            assert len(again) == len(shown) and again[-1]["silent"]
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
            # The page learns the address its browser got while it was closed; until then
            # the server does not know that it is this device which has it in front.
            page.goto(f"{server.url}/?open=lab")
            page.wait_for_function(
                KNOWN_AS, arg=[one["id"] for one in devices()], timeout=SHOWN
            )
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


def test_what_ends_unanswered_goes_from_the_phone(tmp_path, browser):
    sweep = "[/bash]\n@@command=echo swept\n[bash/]"
    kt = Kt(
        tmp_path / "home",
        [
            {"match": "Paint", "response": ASKS.replace("@@wait=true\n", "")},
            {
                "match": "Never mind",
                "find": r"Never mind (q_[0-9a-f]{6})",
                "response": "[/ask]\n@@id={found}\n@@close=Not now.\n[ask/]",
            },
            {"match": "Sweep", "response": sweep},
            {"response": "Done."},
        ],
    )
    kt.command = "tests.helpers.network.kt.push_service"
    service, mine = PushService(), Subscription("phone")
    # What the first one asks for is refused when nobody answers in time.
    for name, limit in (("fern", 5), ("moss", "null"), ("reed", "null")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You keep a garden.\ntool_format: bracket\n"
            "tools: [{name: ask, type: builtin}, {name: bash, type: builtin}]\n"
            "plugins: [{name: permgate, options: {gated_tools: [bash], "
            f"timeout_s: {limit}}}}}]\n"
        )
    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve() as server:
            server.post("/api/setup/approvals", {"choice": "ask"})
            phone = browser.new_context(
                viewport={"width": 390, "height": 844},
                locale="en-US",
                has_touch=True,
                is_mobile=True,
            )
            given = {"endpoint": mine.endpoint, "keys": mine.keys}
            phone.add_init_script(f"const GIVEN = {json.dumps(given)};{PHONE}")
            page = phone.new_page()
            page.goto(f"{server.url}/?open=settings/notifications")
            page.locator("[data-push-switch]:visible").click(timeout=SHOWN)
            wait_until_sync(lambda: server.get("/api/push")["devices"], what="it")
            began = phone.service_workers
            worker = began[0] if began else phone.wait_for_event("serviceworker")
            worker.evaluate(SHOWS)
            page.goto("about:blank")

            made = {}
            for name in ("fern", "moss", "reed"):
                body = {"config_path": str(tmp_path / name), "pwd": str(tmp_path)}
                made[name] = server.post("/api/sessions/active/creature", body)

            def say(name: str, words: str) -> None:
                one = made[name]["creatures"][0]["creature_id"]
                chat = f"/api/sessions/{made[name]['session_id']}/creatures/{one}"
                body = {"content": words, "event_id": f"{name} {words}"}
                server.post(f"{chat}/input", body)

            asked, shown = [], []

            def notices() -> list[str]:
                """The questions the phone shows, once it has all that was sent."""
                while not service.none_came():
                    sent = json.loads(mine.read(service.next().body))
                    if sent.get("asks"):
                        asked.append(sent["id"])
                    now = worker.evaluate(PUSHED, json.dumps(sent))
                    shown[:] = [one["data"]["id"] for one in now]
                return [id for id in shown if id in asked]

            def is_told_and_gone(count: int) -> bool:
                return not notices() and len(asked) == count

            # The creature asks and goes on, and takes the question back when it is told to.
            say("fern", "Paint the shed")
            (question,) = wait_until_sync(notices, what="the question", timeout=30)
            say("fern", f"Never mind {question}")
            wait_until_sync(
                lambda: is_told_and_gone(1), what="the one taken back", timeout=30
            )

            # Nobody allows the command in time.
            say("fern", "Sweep the yard")
            wait_until_sync(
                lambda: is_told_and_gone(2), what="the one too late", timeout=40
            )

            # "Never ask again" in one chat lets the command of the other through as well.
            say("moss", "Sweep the yard")
            say("reed", "Sweep the yard")
            wait_until_sync(
                lambda: len(notices()) == 2, what="both questions", timeout=30
            )
            desk = browser.new_context(locale="en-US").new_page()
            desk.goto(f"{server.url}/?open=session/{made['moss']['session_id']}")
            never = desk.get_by_role(
                "button", name="Never ask again, in any conversation", exact=True
            ).last
            never.wait_for(timeout=SHOWN)
            # Pressed once it has stood long enough to be meant.
            desk.wait_for_timeout(700)
            never.click()
            wait_until_sync(
                lambda: is_told_and_gone(4), what="both let through", timeout=30
            )
            phone.close()


def test_a_question_is_answered_from_its_notification(tmp_path):
    """The app of a phone has no page open: it answers with what the message brought, and
    whoever comes second is told so. That the turn which asked has ended is not told beside
    the question, but the end of what the answer began is. A session that sleeps goes on
    for its answer."""
    picks = '[/ask]\n@@title=Which colour?\n@@options=["Red", "Blue"]\n[ask/]'
    script = [
        {"match": "Paint the shed", "response": picks},
        {"match": 'picked "Blue"', "response": "Blue it is."},
        {"match": "Paint the fence", "response": picks},
        {"match": "Rather green", "response": "Green it is."},
        {"response": "I asked."},
    ]
    kt = Kt(tmp_path / "home", script)
    kt.command = "tests.helpers.network.kt.push_service"
    service, phone, tablet = PushService(), Subscription("app"), Subscription("tablet")
    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve() as server:
            server.post("/api/setup/approvals", {"choice": "free"})
            for device in (phone, tablet):
                wants = {"answers": True, "preview": True, "ended": True}
                if device is tablet:
                    wants = {"ended": False}
                body = {
                    "endpoint": device.endpoint,
                    "keys": device.keys,
                    "key": server.get("/api/push")["key"],
                    **wants,
                }
                server.http.put("/api/push/devices", json=body).raise_for_status()
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(_painter(tmp_path)), "pwd": str(tmp_path)},
            )
            session, one = made["session_id"], made["creatures"][0]["creature_id"]

            def say(words: str) -> None:
                chat = f"/api/sessions/{session}/creatures/{one}/input"
                server.post(chat, {"content": words, "event_id": words})

            ends = []

            def sent(what: str, count: int = 2) -> dict:
                """The next message of the phone about a question; the tablet gets one too.

                Those about the end of a turn go to ``ends``."""
                mine = {}
                while count:
                    came = service.next()
                    if not phone.endpoint.endswith(came.path):
                        count -= 1
                        continue
                    message = json.loads(phone.read(came.body))
                    if message["id"].startswith("ended:"):
                        ends.extend(
                            [message["says"]] if message["do"] == "show" else []
                        )
                        count -= what == "end"
                        continue
                    assert message["do"] == what
                    mine, count = message, count - 1
                return mine

            def answer(message: dict, at: float, **values) -> str:
                body = {"action": "submit", "values": values, "ts": at}
                return server.post(f"/{message['ask']['to']}", body)["status"]

            def said() -> str:
                chat = f"/api/sessions/{session}/creatures/{one}/history"
                return json.dumps(server.get(chat))

            say("Paint the shed")
            asked = sent("show")
            assert asked["ask"]["options"] == [["1", "Red"], ["2", "Blue"]]
            assert (asked["says"], asked["who"]) == ("Which colour?", "painter")
            waits = server.get("/api/push/now")
            assert (waits["count"], waits["waits"][0]["id"]) == (1, asked["id"])

            assert answer(asked, 1.0, selected=["2"]) == "accepted"
            # The line broke before the phone heard that: it sends the same once more.
            assert answer(asked, 1.0, selected=["2"]) == "accepted"
            # Another device was slower.
            assert answer(asked, 2.0, selected=["1"]) == "over"
            assert sent("close")["id"] == asked["id"]
            wait_until_sync(lambda: "Blue it is." in said(), what="its words")
            assert server.get("/api/push/now")["waits"] == []
            sent("end", 1)
            assert ends == ["Blue it is."]

            say("Paint the fence")
            asked = sent("show")
            wait_until_sync(
                lambda: "I asked." in said().rpartition("Paint the fence")[2],
                what="its rest",
            )
            server.http.delete(f"/api/sessions/active/{session}").raise_for_status()
            assert server.get("/api/sessions/active") == []
            assert answer(asked, 3.0, text="Rather green") == "accepted"
            (runs,) = server.get("/api/sessions/active")
            session = runs["session_id"]
            wait_until_sync(lambda: "Green it is." in said(), what="its words")
            assert answer(asked, 4.0, text="No, blue") == "over"
            assert "I asked." not in ends


def test_each_account_hears_of_its_own_also_after_a_restart(tmp_path):
    asks = {"match": "Paint", "response": ASKS}
    kt = Kt(tmp_path / "home", [asks, asks, {"response": "Hello."}])
    kt.command = "tests.helpers.network.kt.push_service"
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    creature, port = _painter(tmp_path), free_port()
    service, phones = PushService(), {
        name: Subscription(name) for name in ("ann", "bob")
    }
    accounts = {name: {"username": name, "password": f"of-{name}"} for name in phones}
    # Whose each message is, and what was told before the restart.
    who, before = {}, set()

    def switch_on(http: httpx.Client, name: str) -> str:
        phone = phones[name]
        key = http.get("/api/push").json()["key"]
        words = {"waitingBody": "{target}", "completedBody": "{target}"}
        words["givenSession"] = "{name} gave you a copy"
        body = {"endpoint": phone.endpoint, "keys": phone.keys, "key": key}
        answer = http.put("/api/push/devices", json={**body, "words": words})
        assert answer.status_code == 200, answer.text
        return answer.json()["id"]

    def heard() -> tuple[str, dict]:
        """Who was sent the next message, and what it says.

        One that the server before told already may come once more, to the same one.
        """
        while True:
            message = service.next()
            name = message.path.removeprefix("/")
            said = json.loads(phones[name].read(message.body))
            assert who.setdefault(said.get("id"), name) == name
            if (name, said.get("do"), said.get("id")) not in before:
                return name, said

    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with (
            kt.serve(port=port) as server,
            httpx.Client(base_url=server.url, limits=OWN_CONNECTIONS) as bob,
        ):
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
            # Nothing of Bob's has run yet.
            (row,) = server.get("/api/sessions/open")
            to_bob = f"/api/sessions/{row['saved_name']}/give"
            service.answers = [503] * 100
            server.post(to_bob, {"to": "bob"})
            name, gift = heard()
            assert (name, gift["title"]) == ("bob", "ann gave you a copy")
            logins = dict(server.http.cookies), dict(bob.cookies)
        while not service.none_came():
            assert heard() == ("bob", gift)
        service.answers = []
        before.add(("ann", asked.get("do"), asked["id"]))

        # What the service had not accepted is told now, and the question is not news.
        with (
            kt.serve(port=port) as server,
            httpx.Client(base_url=server.url, limits=OWN_CONNECTIONS) as bob,
        ):
            server.http.cookies.update(logins[0])
            bob.cookies.update(logins[1])

            def session() -> dict | None:
                rows = server.get("/api/sessions/open")
                return rows[0] if rows and rows[0]["is_live"] else None

            assert heard() == ("bob", gift)
            before.add(("bob", gift.get("do"), gift["id"]))
            row = wait_until_sync(session, what="the session", timeout=60)
            running = f"/api/sessions/active/{row['runtime_id']}/creatures"
            one = server.get(running)[0]["creature_id"]
            chat = f"/api/sessions/{row['runtime_id']}/creatures/{one}/input"
            server.post(chat, {"content": "Hi", "event_id": "2"})
            name, ended = heard()
            assert (name, ended["asks"]) == ("ann", "")

            # The gift goes once Bob has seen it on another device.
            (told,) = bob.get("/api/given").json()["given"]
            assert bob.post("/api/given/seen", json={"ids": [told["id"]]}).is_success
            name, over = heard()
            assert (name, over["do"], over["id"]) == ("bob", "close", gift["id"])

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


ALBUM = """<p>Album</p><img id="one"><script>
document.getElementById("one").src = kt.data.pics[0]
</script>"""


def test_somebody_opens_a_copy_from_a_closed_phone(tmp_path, browser):
    """It says whose words and answers they are, and shows what only data names."""
    folder = tmp_path / "anns-shed"
    (folder / "pics").mkdir(parents=True)
    picture = folder / "pics" / "my shed.png"
    Image.new("RGB", (40, 30), "blue").save(picture)
    (folder / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You paint.\ntool_format: bracket\n"
        "tools: [{name: canvas}, {name: bash}]\n"
        "plugins: [{name: permgate, options: {gated_tools: [bash]}}]\n"
    )
    data = json.dumps({"pics": [str(picture)]})
    made = call("canvas", ALBUM, action="make", kind="page", title="Album", data=data)
    script = [
        {"match": "Sweep", "response": call("bash", "echo swept")},
        {"match": "blocked by user", "response": "Then not."},
        {"match": "Show the shed", "response": made},
        {"response": "Here it is."},
    ]
    kt = Kt(tmp_path / "home", script)
    kt.command = "tests.helpers.network.kt.push_service"
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    service, mine, errors = PushService(), Subscription("phone"), []
    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve() as server:
            server.post("/api/auth/first-admin", {"username": "ann", "password": "a"})
            server.post("/api/auth/users", {"username": "bob", "password": "b"})
            made = server.post(
                "/api/sessions/active/creature",
                {"config_path": str(folder), "pwd": str(folder), "name": "Shed"},
            )
            one = made["creatures"][0]["creature_id"]
            chat = f"/api/sessions/{made['session_id']}/creatures/{one}/input"

            def ann_sees(what: str, found) -> dict:
                """Ann's session, once ``found`` says so of its row."""

                def row():
                    (row,) = server.get("/api/sessions/open")
                    return row if found(row) else None

                return wait_until_sync(row, what=what, timeout=60)

            server.post(chat, {"content": "Sweep", "event_id": "1"})
            asks = ann_sees("the question", lambda row: row["asks"])["asks"]
            no = {"type": "ui_reply", "event_id": asks[0]["id"], "action_id": "deny"}
            server.post(f"{chat}/answers", {"answers": [no]})
            rests = lambda row: row["turn"]["state"] == "completed"  # noqa: E731
            ann_sees("the end", rests)
            server.post(chat, {"content": "Show the shed", "event_id": "2"})

            def pearls() -> list:
                return server.get("/api/pearls", refresh=True)["pearls"]

            (pearl,) = wait_until_sync(pearls, what="the page", timeout=60)
            ann_sees("the end", rests)

            phone = browser.new_context(
                viewport={"width": 390, "height": 844},
                locale="en-US",
                color_scheme="dark",
                has_touch=True,
                is_mobile=True,
            )
            keys = {"endpoint": mine.endpoint, "keys": mine.keys}
            phone.add_init_script(f"const GIVEN = {json.dumps(keys)};{PHONE}")
            left = []
            phone.expose_function("leftOnPhone", lambda: left)
            # As on a phone, one that is away already may be closed again.
            close = lambda id: id in left and left.remove(id)  # noqa: E731
            phone.expose_function("closeOnPhone", close)
            phone.add_init_script(LEFT)
            login = {"username": "bob", "password": "b"}
            assert phone.request.post(f"{server.url}/api/auth/login", data=login).ok
            page = phone.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"{server.url}/?open=settings/notifications")
            page.locator("[data-push-switch]:visible").click(timeout=SHOWN)
            page.locator("[data-push-given]:visible").wait_for(timeout=SHOWN)
            page.goto("about:blank")
            (worker,) = phone.service_workers
            worker.evaluate(SHOWS)

            def bob_taps(gave: str, title: str) -> None:
                """The phone shows one notification of what Ann gave, and leads there."""
                message = {"do": "close"}
                while message["do"] == "close":
                    message = json.loads(mine.read(service.next().body))
                worker.evaluate("self.shown = []")
                shown = worker.evaluate(PUSHED, json.dumps(message))
                assert [(one["title"], one["body"]) for one in shown] == [(gave, title)]
                left.append(message["id"])
                page.goto(shown[0]["data"]["page"])

            def is_seen() -> bool:
                given = phone.request.get(f"{server.url}/api/given").json()["given"]
                return all(one["seen"] for one in given)

            session = pearl["session"]
            title = server.post(f"/api/sessions/{session}/give", {"to": "bob"})["title"]
            bob_taps("ann gave you a copy of a session", title)
            page.get_by_text("echo swept").first.click(timeout=SHOWN)
            page.get_by_text("ann said no to bash.").first.wait_for(timeout=SHOWN)
            assert page.get_by_text("You said no").count() == 0
            wait_until_sync(is_seen, what="the copy to be seen")
            # The page in front takes the notification away itself.
            wait_until_sync(
                lambda: page.wait_for_timeout(50) or not left, what="none shown"
            )
            page.goto("about:blank")

            at = f"{session}/{pearl['creature']}/{pearl['pearl_id']}"
            gone = server.post(f"/api/pearls/{at}/give", {"to": "bob"})
            assert gone["pictures"] == []
            bob_taps("ann gave you a copy of a Pearl", "Album")
            frame = page.frame_locator("[data-test=app-frame-iframe]")
            drawn = "one => one.naturalWidth"
            wait_until_sync(
                lambda: frame.locator("#one").evaluate(drawn, timeout=SHOWN) == 40,
                what="the picture",
            )
            wait_until_sync(is_seen, what="the Pearl to be seen")
            assert errors == []
            phone.close()


def test_two_servers_of_one_kt_tell_a_phone_each_thing_once(tmp_path, browser):
    asks = {"match": "Paint", "response": ASKS.replace("@@wait=true\n", "")}
    looks = {"match": "Look around", "response": "Looked."}
    kt = Kt(tmp_path / "home", [looks, *[asks, {"response": "Asked."}] * 2])
    kt.command = "tests.helpers.network.kt.push_service"
    kt.env |= {"KT_AUTH_MULTI_USER": "required", "KT_NODE_PROCESS": "separate"}
    # The process of an account that has nothing to do ends after ten seconds.
    (tmp_path / "home/kt/node.json").write_text('{"idle_minutes": 0.17}')
    creature, service, phone = _painter(tmp_path), PushService(), Subscription("phone")
    ann = {"username": "ann", "password": "of-ann"}

    def heard(count: int) -> dict[str, dict]:
        """The next messages, each about another thing, by its id."""
        came = [json.loads(phone.read(service.next().body)) for _ in range(count)]
        found = {one["id"]: one for one in came}
        assert len(found) == count, came
        return found

    def session(server) -> dict:
        (row,) = server.get("/api/sessions/open")
        return row

    with serving(service) as push_url:
        kt.env["KT_TEST_PUSH_SERVICE"] = push_url
        with kt.serve() as desk, kt.serve() as other:
            desk.post("/api/auth/first-admin", ann)
            other.post("/api/auth/login", ann)
            words = {"waitingBody": "{target}", "completedBody": "{target}"}
            body = {"endpoint": phone.endpoint, "keys": phone.keys, "words": words}
            body["key"] = desk.get("/api/push")["key"]
            desk.http.put("/api/push/devices", json=body).raise_for_status()

            # The phone was let in by one server; it hears of a session of the other.
            made = other.post(
                "/api/sessions/active/creature",
                {"config_path": str(creature), "pwd": str(tmp_path), "name": "Shed"},
            )
            one = made["creatures"][0]["creature_id"]

            def say(words: str) -> None:
                row = wait_until_sync(
                    lambda: (row := session(other))["is_live"] and row,
                    what="the session",
                    timeout=60,
                )
                chat = f"/api/sessions/{row['runtime_id']}/creatures/{one}/input"
                other.post(chat, {"content": words, "event_id": words})

            say("Paint it")
            # That its turn ended is no message beside the question, nor after it.
            (asked,) = heard(1)
            name = session(desk)["saved_name"]

            def is_asleep() -> bool:
                assert [one["id"] for one in session(desk)["questions"]] == [asked]
                return "state=asleep" in other.said()

            def decline(question: str) -> bool:
                path = f"/api/sessions/{name}/questions/{question}/decline"
                return desk.http.post(path).is_success

            # The process with the session has ended until it is needed. The question is
            # declined at the other server: its notification goes, and nothing wakes.
            wait_until_sync(is_asleep, what="the node to sleep", timeout=90)
            starts = other.said().count("state=starting")
            assert decline(asked)
            (closed,) = heard(1).items()
            assert (closed[0], closed[1]["do"]) == (asked, "close")
            assert other.said().count("state=starting") == starts
            # The server whose process knew of it does not show what that said last.
            assert (
                session(other)["questions"] == [] and session(other)["to_decide"] == 0
            )

            # The first look at its own server wakes the process, and no list shows the
            # question again meanwhile.
            woken = other.said().count("state=ready")

            def is_awake() -> bool:
                row = session(other)
                assert (row["questions"], row["to_decide"]) == ([], 0), row
                return row["is_live"] and other.said().count("state=ready") > woken

            wait_until_sync(is_awake, what="the node to wake", timeout=60)

            say("Paint more")
            said = heard(1)
            (asked,) = said
            say("Look around")
            (ended,) = found = heard(1)
            said |= found
            assert (said[asked]["asks"], said[ended]["asks"]) == (asked, "")
            # Read on a page of the other server, it is no news on the phone.
            context = browser.new_context(locale="en-US")
            cookies = dict(desk.http.cookies).items()
            context.add_cookies(
                [{"name": k, "value": v, "url": desk.url} for k, v in cookies]
            )
            page = context.new_page()

            def tap(notice: dict) -> None:
                page.goto(f"{desk.url}/?open={'/'.join(notice['place'])}")

            tap(said[ended])
            page.get_by_text("Looked.").last.wait_for(timeout=SHOWN)
            (closed,) = heard(1).items()
            assert (closed[0], closed[1]["do"]) == (ended, "close")
            # The question is answered where its session runs; here it is listed.
            tap(said[asked])
            page.get_by_text("Which colour?").first.wait_for(timeout=SHOWN)

            # One server ends; the other one goes on with what it told, and the question
            # is answered there.
            page.goto("about:blank")
            other.kill()
            wait_until_sync(
                lambda: desk.http.post(f"/api/sessions/{name}/resume").is_success,
                what="the file",
                timeout=30,
            )
            tap(said[asked])
            answer = page.locator('[data-test="question-words"]:visible').first
            answer.fill("Green", timeout=SHOWN)
            page.locator('[data-test="question-send"]:visible').first.click()
            found = heard(1)
            assert found[asked]["do"] == "close"
            context.close()
