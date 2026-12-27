"""A phone away from home: a notification comes, it is opened, and the network goes in the lift.

A connection that lost its network stays open without a word. What the user says into it
must be neither lost nor shown as arrived, and goes out by itself when KT answers again,
also an answer whose page was closed meanwhile.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.network.lift import Lift
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000

ASKS = "[/ask]\n@@question=Which colour?\n@@wait=true\n[ask/]"

# Android shows only what a service worker shows; the test's own Chromium shows nothing.
ANDROID = """
  window.shown = []
  window.Notification = class {
    static permission = "granted"
    constructor() { throw new TypeError("Illegal constructor") }
  }
  ServiceWorkerRegistration.prototype.showNotification = async function (title, options) {
    window.shown.push({ title, ...options })
  }
  localStorage.setItem("kt.attention.systemNotifications", "true")
"""

POCKET = """(hidden) => {
  const state = hidden ? "hidden" : "visible"
  Object.defineProperty(document, "hidden", { configurable: true, value: hidden })
  Object.defineProperty(document, "visibilityState", { configurable: true, value: state })
  document.dispatchEvent(new Event("visibilitychange"))
}"""

TAPPED = """(data) => {
  const event = new ExtendableEvent("notificationclick")
  event.notification = { data, close() {} }
  self.dispatchEvent(event)
}"""


def test_a_question_answered_in_the_lift(tmp_path, browser):
    script = [
        {"match": "Paint the shed", "response": ASKS},
        {"match": "Green", "response": "Green it is."},
        {"match": "And the door", "response": "The door too."},
        {"match": "Paint the fence", "response": ASKS},
        {"match": "Blue", "response": "Blue it is."},
        {"match": "Paint the gate", "response": ASKS},
        {"response": "Hello."},
    ]
    kt = Kt(tmp_path / "home", script)
    creature = tmp_path / "painter"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You paint.\ntool_format: bracket\n"
        "tools: [{name: ask, type: builtin}]\n"
    )
    with kt.serve() as server, Lift(server.port) as lift:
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

        context = browser.new_context(
            viewport={"width": 390, "height": 844},
            locale="en-US",
            has_touch=True,
            is_mobile=True,
        )
        errors = []

        def open_page():
            new = context.new_page()
            new.clock.install()
            new.add_init_script(ANDROID)
            new.on("pageerror", lambda error: errors.append(str(error)))
            return new

        page = open_page()

        def part(name: str):
            return page.locator(f'[data-test="{name}"]:visible').first

        def write(words: str) -> None:
            page.locator(".kt-chat-composer textarea:visible").fill(words)
            page.locator(".kt-chat-composer__primary:visible").last.click()

        def text(words: str):
            return page.locator(".kt-conversation-list").get_by_text(words)

        # The phone is in the pocket when the creature asks.
        page.goto(f"{lift.url}/?open=session/{session}")
        part("chat-folder").wait_for(timeout=SHOWN)
        write("Hi")
        text("Hello.").wait_for(timeout=SHOWN)
        page.evaluate(POCKET, True)
        say("Paint the shed")
        page.wait_for_function("window.shown.length", timeout=SHOWN)
        (notice,) = page.evaluate("window.shown")
        assert "Which colour?" in notice["body"]
        page.evaluate(POCKET, False)
        # A tap on it shows the question, from whatever page was open.
        part("touch-back").click()
        part("lab-headline").wait_for(timeout=SHOWN)
        (worker,) = context.service_workers
        worker.evaluate(TAPPED, notice["data"])
        part("question-words").wait_for(timeout=SHOWN)

        # The answer goes into a connection that carries nothing any more.
        lift.leave_network()
        part("question-words").fill("Green")
        part("question-send").click()
        page.clock.fast_forward(2_100)
        page.clock.fast_forward(4_100)
        part("answer-out").wait_for(timeout=SHOWN)
        page.clock.fast_forward(100)
        page.clock.fast_forward(5_100)
        part("server-silent").wait_for(timeout=SHOWN)
        # Taken back, the question is open again, with its words.
        part("answer-out-back").click()
        assert part("question-words").input_value() == "Green"
        part("question-send").click()
        part("answer-out").wait_for(timeout=SHOWN)
        # A message waits in the same way, and can still be changed.
        write("And the wall")
        part("queue-awaits-link").wait_for(timeout=SHOWN)
        page.get_by_title("Edit queued message").click()
        page.locator("[data-test=queue-edit] input:visible").fill("And the door")

        # Back in the network everything goes out by itself, once; the change is waited for.
        lift.come_back()
        page.clock.fast_forward(5_100)
        part("server-silent").wait_for(state="detached", timeout=SHOWN)
        page.clock.fast_forward(5_100)
        text("Green it is.").wait_for(timeout=SHOWN)
        assert part("answer-out").count() == 0
        page.get_by_role("button", name="Save").click()
        text("The door too.").wait_for(timeout=SHOWN)
        assert text("And the wall").count() == 0
        assert text("And the door").count() == 1

        # An answer outlives its page, also seen from a computer.
        def answer_in_the_lift(words: str) -> None:
            part("question-words").wait_for(timeout=SHOWN)
            lift.leave_network()
            part("question-words").fill(words)
            part("question-send").click()
            page.clock.fast_forward(2_100)
            page.clock.fast_forward(4_100)
            part("answer-out").wait_for(timeout=SHOWN)
            # The looks at the server use up what the browser holds of dead connections.
            page.clock.run_for(5_200)
            part("server-silent-unsent").wait_for(timeout=SHOWN)

        def open_again() -> None:
            nonlocal page
            page.close()
            lift.come_back()
            page = open_page()
            page.set_viewport_size(computer)
            page.goto(f"{lift.url}/?open=session/{session}")

        computer = {"width": 1280, "height": 800}
        page.set_viewport_size(computer)
        say("Paint the fence")
        answer_in_the_lift("Blue")
        assert part("question-unsent").count() == 1
        open_again()
        text("Blue it is.").wait_for(timeout=SHOWN)
        assert part("answer-out").count() == 0

        # A second worker that the browser still holds goes; one shows the notifications.
        page.evaluate(
            "navigator.serviceWorker.register('/notices-sw.js', { scope: '/notices/' })"
        )
        # The creature stopped asking meanwhile: the answer is not sent, and that is said.
        say("Paint the gate")
        answer_in_the_lift("Red")
        server.post(f"/api/sessions/{session}/creatures/{one}/interrupt", {})
        open_again()
        part("answer-ended").wait_for(timeout=SHOWN)
        workers = "navigator.serviceWorker.getRegistrations()"
        scopes = f"{workers}.then((all) => all.map((one) => one.scope))"
        wait_until_sync(
            lambda: page.evaluate(scopes) == [f"{lift.url}/"], what="one worker"
        )
        assert "Red" in part("answer-out").inner_text()
        part("answer-out-back").click()
        part("answer-out").wait_for(state="detached", timeout=SHOWN)
        assert errors == []
        context.close()
