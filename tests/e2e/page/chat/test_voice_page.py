"""A user speaks into the message box and hears the answer.

The microphone is a tone, the voice of the browser one that notes what it reads: a test
neither listens nor sounds. The service that writes the recording down is a stand-in.
"""

import json
import re

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.voice_server import voice_server
from tests.helpers.packages.voice_recognizer import (
    LABEL,
    PACKAGE,
    SELECTOR,
    install as install_recognizer,
)
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
ANSWER = (
    "It is `src/shop/till.py:12`.\n\n```python\na = 1\nb = 2\n```\n\nShall I fix it?"
)
DEVICE = """
let mouth = null
window.speaks = (on) => {
  window.loud = on ? 1 : 0
  if (mouth) mouth.gain.value = window.loud
}
navigator.mediaDevices.getUserMedia = async () => {
  const context = new AudioContext()
  const tone = context.createOscillator()
  mouth = context.createGain()
  const out = context.createMediaStreamDestination()
  tone.connect(mouth).connect(out)
  tone.start()
  mouth.gain.value = window.loud ?? 1
  return out.stream
}
window.read = []
window.pace = 50
let now = 0
Object.defineProperty(window, "speechSynthesis", { value: {
  getVoices: () => [{ voiceURI: "v", name: "Vera", lang: "en-US", localService: true }],
  addEventListener() {},
  speak(said) { window.read.push(said.text); now = setTimeout(() => said.onend(), window.pace) },
  cancel() { clearTimeout(now) },
} })
window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
"""


def test_a_user_speaks_and_is_read_the_answer(tmp_path, browser):
    script = [{"match": "till", "response": ANSWER}, {"response": "Fixed."}]
    kt = Kt(tmp_path / "home", script)
    # Nothing that hears yet, and no key that could reach a real service.
    (kt.home / "kt" / "api_keys.yaml").write_text("{}\n")
    helper = tmp_path / "helper"
    helper.mkdir()
    (helper / "config.yaml").write_text(
        "name: Karyo\nsystem_prompt: You help.\ninput: {type: none}\n", encoding="utf-8"
    )
    with voice_server() as service, kt.serve() as server:
        service.texts = ["where is the till"]
        started = {"config_path": str(helper), "pwd": str(kt.work)}
        sid = server.post("/api/sessions/active/creature", started)["session_id"]
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        context.add_init_script(DEVICE)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=session/{sid}")
        box = page.locator(".kt-chat-composer textarea:visible")
        line = page.locator("[data-test=voice-line]:visible")
        button = page.locator("[data-test=voice-button]:visible")

        def is_now(state: str) -> None:
            page.locator(f"[data-test=voice-line][data-state={state}]").wait_for(
                timeout=SHOWN
            )

        def speak() -> None:
            button.click()
            is_now("recording")
            time = page.locator("[data-test=voice-time]")
            wait_until_sync(lambda: time.inner_text() != "0:00", what="a second")
            button.click()

        # No model: the line leads to the choice, and what was said waits.
        speak()
        page.locator("[data-test=voice-choose]").click()
        drawer = page.locator("[data-test=voice-drawer]")
        drawer.wait_for(timeout=SHOWN)
        assert drawer.locator("[data-test=voice-names-go]").is_visible()
        backend = {"name": "house", "backend_type": "openai"}
        backend["base_url"] = f"{service.url}/v1"
        server.post("/api/settings/backends", backend)
        server.post("/api/settings/keys", {"provider": "house", "key": "k"})
        page.reload()
        page.locator("[data-place=voice-model] button").click(timeout=SHOWN)
        drawer.locator("[data-test=voice-add]").click()
        drawer.locator("[data-test=voice-add-id]").fill("ear-1")
        drawer.locator("[data-test=voice-add-save]").click()
        drawer.locator("[data-test='voice-house/ear-1']").click()
        wait_until_sync(
            lambda: server.get("/api/settings/voice")["model"] == "house/ear-1",
            what="the choice to be kept",
        )
        page.goto(f"{server.url}/?open=settings/voice")
        section = page.locator("[data-test=voice-section]")
        words = section.locator("textarea").first
        words.fill("Karyo, till", timeout=SHOWN)
        words.blur()
        wait_until_sync(
            lambda: server.get("/api/settings/voice")["words"] == ["Karyo", "till"],
            what="the words to be kept",
        )

        # The recording outlived both pages, and a service that fails.
        page.goto(f"{server.url}/?open=session/{sid}")
        service.refusal = (500, {"error": {"message": "out of tea"}})
        page.locator("[data-test=voice-retry]").click(timeout=SHOWN)
        wait_until_sync(lambda: "out of tea" in line.inner_text(), what="the reason")
        box.fill("Please say: .")
        box.press("ArrowLeft")
        page.locator("[data-test=voice-retry]").click()
        is_now("written")
        assert box.input_value() == "Please say: where is the till."
        assert service.asked[-1].seconds > 0.9
        assert "Karyo" in service.asked[-1].said["prompt"][0]
        page.locator("[data-test=voice-undo]").click()
        assert box.input_value() == "Please say: ."

        # The keys do the same; Esc throws away, which can be taken back.
        box.fill("")
        page.keyboard.press("Control+Shift+Space")
        is_now("recording")
        page.wait_for_function(
            "() => document.querySelector('[data-test=voice-time]')?.innerText > '0:00'"
        )
        page.keyboard.press("Escape")
        is_now("dropped")
        page.locator("[data-test=voice-retry]").click()
        is_now("written")
        # Nothing is sent before the user does it.
        history = f"/api/sessions/{sid}/creatures/Karyo/history"
        assert "till" not in json.dumps(server.get(history))
        box.press("Enter")

        # What stands on the screen is named, the sentences are read.
        page.wait_for_function("() => window.read.length > 2", timeout=SHOWN)
        page.locator("[data-test=reading-line]").wait_for(state="detached")
        assert page.evaluate("window.read") == [
            "It is till.py line 12.",
            "2 lines of Python, on the screen.",
            "Shall I fix it?",
        ]

        # A typed message is answered in silence; its button reads it until a key is pressed.
        page.evaluate("window.read = []; window.pace = 60000")
        box.fill("Yes")
        box.press("Enter")
        page.get_by_text(re.compile("^Fixed.$")).last.wait_for(timeout=SHOWN)
        page.locator("p", has_text="Fixed.").last.hover()
        page.locator("[data-test=read-aloud]:visible").last.click()
        page.locator("[data-test=reading-line]").wait_for(timeout=SHOWN)
        assert page.evaluate("window.read") == ["Fixed."]
        box.press("a")
        page.locator("[data-test=reading-line]").wait_for(state="detached")
        assert errors == []


KEPT = """async () => {
  const db = await new Promise((resolve) => {
    const asked = indexedDB.open("kt-voice", 1)
    asked.onsuccess = () => resolve(asked.result)
  })
  return new Promise((resolve) => {
    const asked = db.transaction("recordings").objectStore("recordings").count()
    asked.onsuccess = () => { db.close(); resolve(asked.result) }
  })
}"""


def test_what_an_account_said_goes_with_its_login(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Yes."}])
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    (kt.home / "kt" / "api_keys.yaml").write_text("{}\n")
    bob = {"username": "bob", "password": "of-bob-1"}
    with kt.serve() as server:
        server.post(
            "/api/auth/first-admin", {"username": "ann", "password": "of-ann-1"}
        )
        server.post("/api/auth/users", bob)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        context.add_init_script(DEVICE)
        assert context.request.post(f"{server.url}/api/auth/login", data=bob).ok
        helper = kt.home / "kt" / "users" / "2" / "work" / "helper"
        helper.mkdir(parents=True)
        (helper / "config.yaml").write_text(
            "name: Karyo\nsystem_prompt: You help.\ninput: {type: none}\n"
        )
        started = context.request.post(
            f"{server.url}/api/sessions/active/creature",
            data={"config_path": str(helper), "pwd": str(helper)},
        )
        assert started.ok, started.text()
        page = context.new_page()
        page.goto(f"{server.url}/?open=session/{started.json()['session_id']}")
        button = page.locator("[data-test=voice-button]:visible")
        # At once, when the conversation may still be loading.
        button.click(timeout=SHOWN)
        page.wait_for_function(
            "() => document.querySelector('[data-test=voice-time]')?.innerText > '0:00'"
        )
        button.click()
        page.locator("[data-test=voice-retry]").wait_for(timeout=SHOWN)
        assert page.evaluate(KEPT) == 1

        # His own words are his to change; what is downloaded to the server, and which
        # model hears, is not.
        page.locator("[data-test=voice-choose]").click()
        section = page.locator("[data-test=voice-section]")
        section.locator("[data-test=voice-model-shown]").wait_for(timeout=SHOWN)
        section.locator("textarea").first.fill("Quagga")
        section.locator("textarea").first.blur()
        mine = f"{server.url}/api/settings/voice"
        wait_until_sync(
            lambda: context.request.get(mine).json()["words"] == ["Quagga"],
            what="his words to be kept",
        )
        assert server.get("/api/settings/voice")["words"] == []
        for name, sent in (("local/qwen3-asr-0.6b", "post"), ("", "put")):
            address = f"{server.url}/api/settings/voice/{name}".rstrip("/")
            refused = getattr(context.request, sent)(address, data={"model": None})
            assert refused.status == 403

        page.goto(f"{server.url}/?open=settings/account")
        page.get_by_role("button", name="Log out").first.click(timeout=SHOWN)
        page.get_by_role("button", name="Log in").first.wait_for(timeout=SHOWN)
        assert page.evaluate(KEPT) == 0


def test_somebody_talks_with_a_creature(tmp_path, browser):
    long = "The till is open. " + "I count the coins of the day. " * 8
    script = [
        {"response": long, "chunk_size": 6, "delay_per_chunk": 0.08},
        {
            "response": "One thing first.",
            "calls": [["ask", {"title": "Which jar?", "wait": True}]],
        },
        {"response": "The blue one it is."},
        {"response": "Closed."},
    ]
    kt = Kt(tmp_path / "home", script)
    (kt.home / "kt" / "api_keys.yaml").write_text("{}\n")
    helper = tmp_path / "helper"
    helper.mkdir()
    (helper / "config.yaml").write_text(
        "name: Karyo\nsystem_prompt: You help.\ninput: {type: none}\n"
        "tools: [{name: ask, type: builtin}]\n",
        encoding="utf-8",
    )
    with voice_server() as service, kt.serve() as server:
        backend = {"name": "house", "backend_type": "openai"}
        server.post(
            "/api/settings/backends", backend | {"base_url": f"{service.url}/v1"}
        )
        server.post("/api/settings/keys", {"provider": "house", "key": "k"})
        model = {"provider": "house", "model": "ear-1"}
        server.post("/api/settings/voice/models", model)
        server.http.put(
            "/api/settings/voice", json={"model": "house/ear-1"}
        ).raise_for_status()
        started = {"config_path": str(helper), "pwd": str(kt.work)}
        sid = server.post("/api/sessions/active/creature", started)["session_id"]
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        context.add_init_script(DEVICE)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/voice")
        page.locator("[data-test=voice-talk] .el-switch").click(timeout=SHOWN)
        page.goto(f"{server.url}/?open=session/{sid}")
        page.locator("[data-test=talk-button]:visible").click(timeout=SHOWN)

        def is_now(state: str) -> None:
            page.locator(f"[data-test=talk-line][data-state={state}]").wait_for(
                timeout=SHOWN
            )

        def say(words: str, seconds: float = 0.8) -> None:
            service.texts = [words]
            page.evaluate("window.speaks(true)")
            is_now("hearing")
            page.wait_for_timeout(seconds * 1000)
            page.evaluate("window.speaks(false)")

        def said_by_user() -> list[str]:
            rows = server.get(f"/api/sessions/{sid}/creatures/Karyo/history")
            return re.findall(r"Count it|The blue one|Close the till", json.dumps(rows))

        page.evaluate("window.speaks(false)")
        is_now("listening")

        # The words stand in the box while they are spoken, and are sent after a pause.
        service.texts = ["Count it"]
        page.evaluate("window.speaks(true)")
        page.wait_for_function(
            "() => [...document.querySelectorAll('.kt-chat-composer textarea')]"
            ".some((one) => one.value === 'Count it')"
        )
        assert not said_by_user()
        page.evaluate("window.pace = 700; window.speaks(false)")

        # The answer is read while it is being written.
        page.wait_for_function("() => window.read.length > 1")
        assert page.evaluate("window.read[0]") == "The till is open."
        assert page.locator("[data-test=talk-line]").is_visible()
        assert long.strip() not in page.locator("body").inner_text()

        # A cough only holds it; words end it, also for what is still being written.
        say("")
        page.wait_for_function("() => window.read.length > 3")
        say("Never mind")

        # What is said while a question waits answers it.
        page.wait_for_function(
            "() => window.read.some((one) => one.includes('Which jar?'))"
        )
        read = page.evaluate("window.read")
        coins = [at for at, one in enumerate(read) if "coins" in one]
        assert len(coins) < 8 and coins[-1] < read.index("One thing first.")
        say("The blue one")
        page.wait_for_function(
            "() => window.read.some((one) => one.includes('blue one it is'))"
        )

        # A service that fails: nothing is lost, and nothing is sent by halves.
        is_now("listening")
        service.refusal, service.is_down = (500, {"error": {}}), True
        say("Close the till")
        is_now("failed")
        assert "Close the till" not in said_by_user()
        # Ending it leaves the recording where it is.
        page.locator("[data-test=talk-end]").click()
        page.locator("[data-test=voice-retry]").wait_for(timeout=SHOWN)
        assert page.evaluate(KEPT) == 1
        page.locator("[data-test=talk-button]:visible").click()
        is_now("listening")
        service.refusal, service.is_down = (500, {"error": {}}), True
        say("Close the till")
        is_now("failed")
        service.refusal, service.is_down = None, False
        page.locator("[data-test=talk-retry]").click()
        page.wait_for_function("() => window.read.at(-1) === 'Closed.'")
        assert "Close the till" in said_by_user()
        wait_until_sync(lambda: page.evaluate(KEPT) == 0, what="the copy to go")

        # Nobody is heard once KT is left; it goes on when the user says so.
        page.evaluate("""() => {
  Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true })
  document.dispatchEvent(new Event("visibilitychange"))
}""")
        is_now("paused")
        page.locator("[data-test=talk-go-on]").click()
        is_now("listening")
        page.locator("[data-test=talk-end]").click()
        page.locator("[data-test=talk-line]").wait_for(state="detached")
        assert errors == []


def test_a_package_writes_down_what_is_said_in_the_browser(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Yes."}])
    (kt.home / "kt" / "api_keys.yaml").write_text("{}\n")
    install_recognizer(kt.home / "kt" / "packages")
    helper = tmp_path / "helper"
    helper.mkdir()
    (helper / "config.yaml").write_text(
        "name: Karyo\nsystem_prompt: You help.\ninput: {type: none}\n", encoding="utf-8"
    )
    with voice_server() as service, kt.serve() as server:
        # A server model is ready too, so a silent fallback would reach `service.asked`.
        backend = {"name": "house", "backend_type": "openai"}
        server.post(
            "/api/settings/backends", backend | {"base_url": f"{service.url}/v1"}
        )
        server.post("/api/settings/keys", {"provider": "house", "key": "k"})
        server.post(
            "/api/settings/voice/models", {"provider": "house", "model": "ear-1"}
        )
        server.http.put(
            "/api/settings/voice", json={"model": "house/ear-1"}
        ).raise_for_status()
        started = {"config_path": str(helper), "pwd": str(kt.work)}
        sid = server.post("/api/sessions/active/creature", started)["session_id"]

        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US"
        )
        context.add_init_script(DEVICE)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        box = page.locator(".kt-chat-composer textarea:visible")
        line = page.locator("[data-test=voice-line]:visible")
        button = page.locator("[data-test=voice-button]:visible")
        time = page.locator("[data-test=voice-time]")

        def sent() -> tuple[int, int]:
            uploads = sum("/api/voice/hear" in url for url in requests)
            return uploads, len(service.asked)

        def said_by_user() -> list[str]:
            events = server.get(f"/api/sessions/{sid}/creatures/Karyo/history")[
                "events"
            ]
            return [
                json.dumps(event["content"])
                for event in events
                if event.get("type") == "user_message"
            ]

        def open_session() -> None:
            page.goto(f"{server.url}/?open=session/{sid}")

        def drawer(section: str = "voice") -> None:
            page.goto(f"{server.url}/?open=settings/{section}")
            page.locator("[data-place=voice-model] button").click(timeout=SHOWN)

        def choose(which: str) -> None:
            drawer()
            page.locator(f"[data-test='voice-browser-{which}']").click(timeout=SHOWN)

        def is_now(state: str) -> None:
            page.locator(f"[data-test=voice-line][data-state={state}]").wait_for(
                timeout=SHOWN
            )

        def speak() -> str:
            button.click()
            is_now("recording")
            goes_to = page.locator("[data-test=voice-goes-to]").inner_text()
            wait_until_sync(lambda: time.inner_text() != "0:00", what="a second")
            button.click()
            return goes_to

        def fail_to_hear() -> None:
            box.fill("")
            page.evaluate("window.__qaAsr = { fail: true }")
            speak()
            is_now("failed")

        def write_on_retry(text: str) -> None:
            page.evaluate("(text) => { window.__qaAsr = { text } }", text)
            page.locator("[data-test=voice-retry]").click()
            is_now("written")

        def missing_is_told() -> None:
            drawer()
            page.locator("[data-test=voice-browser-missing]").wait_for(timeout=SHOWN)
            open_session()
            before_problem = page.locator("[data-test=voice-problem]").inner_text()
            page.locator("[data-test=voice-retry]").click()
            wait_until_sync(
                lambda: page.locator("[data-test=voice-problem]").inner_text()
                != before_problem,
                what="the missing recognizer to be told",
            )
            assert page.locator("[data-test=voice-retry]").is_visible()

        def browser_kept() -> None:
            check = context.new_page()
            check.goto(f"{server.url}/?open=settings/models")
            check.locator("[data-place=voice-model] button").click(timeout=SHOWN)
            assert (
                LABEL in check.locator("[data-place=voice-model] button").inner_text()
            )
            assert (
                check.locator(f"[data-test='voice-browser-{SELECTOR}']").get_attribute(
                    "aria-pressed"
                )
                == "true"
            )
            assert server.get("/api/settings/voice")["model"] == "house/ear-1"
            check.close()

        # A browser-local choice leaves the model of KT as it is; its words reach it.
        choose(SELECTOR)
        page.goto(f"{server.url}/?open=settings/voice")
        assert not page.locator("[data-test=voice-talk] input").is_disabled()
        words = page.locator("[data-test=voice-section] textarea").first
        words.fill("Quagga", timeout=SHOWN)
        words.blur()
        wait_until_sync(
            lambda: server.get("/api/settings/voice")["words"] == ["Quagga"],
            what="the words to be kept",
        )
        page.locator("[data-test=voice-talk] .el-switch").click(timeout=SHOWN)
        browser_kept()
        open_session()

        # The extension loads for real; live words preview over the box and only the
        # end text lands at the cursor, nothing at the server.
        preview = page.locator("[data-test=voice-preview]")
        box.fill("Please say: .")
        box.press("ArrowLeft")
        page.evaluate(
            "window.__qaAsr = { partial: 'part one', final: 'the quagga streamed' }"
        )
        page.locator(".kt-v2-chatcol--empty").first.wait_for(timeout=SHOWN)
        first_y = button.bounding_box()["y"]
        button.click()
        is_now("recording")
        assert LABEL in page.locator("[data-test=voice-goes-to]").inner_text()
        page.locator("[data-test=voice-preview]", has_text="part one").wait_for(
            timeout=SHOWN
        )
        assert box.input_value() == "Please say: ."
        assert button.bounding_box()["y"] == first_y
        first_height = preview.bounding_box()["height"]
        page.evaluate("window.__qaAsr.partial = 'part two '.repeat(80)")
        page.locator("[data-test=voice-preview]", has_text="part two").wait_for(
            timeout=SHOWN
        )
        assert preview.bounding_box()["height"] == first_height
        assert box.input_value() == "Please say: ."
        button.click()
        is_now("written")
        assert box.input_value() == "Please say: the quagga streamed."
        assert preview.count() == 0
        assert any(f"/api/ext/{PACKAGE}/ui/" in url for url in requests)
        assert sent() == (0, 0)

        # Hands-free with the model in this browser: one pause sends once, nothing uploads.
        box.fill("")
        before_talk = len(requests)
        page.evaluate("window.__qaAsr = { text: 'Count it' }")
        page.locator("[data-test=talk-button]:visible").click(timeout=SHOWN)
        page.evaluate("window.speaks(false)")
        page.locator("[data-test=talk-line][data-state=listening]").wait_for(
            timeout=SHOWN
        )
        assert LABEL in page.locator("[data-test=talk-goes-to]").inner_text()
        page.evaluate("window.speaks(true)")
        page.locator("[data-test=talk-line][data-state=hearing]").wait_for(
            timeout=SHOWN
        )
        page.wait_for_timeout(800)
        page.evaluate("window.speaks(false)")
        page.wait_for_function("() => window.read.includes('Yes.')", timeout=SHOWN)
        assert len(said_by_user()) == 1
        assert "Count it" in said_by_user()[0]
        assert sent() == (0, 0)
        # End hands the failed recording back to the box, where retry never sends.
        page.evaluate("window.__qaAsr = { fail: true }; window.speaks(true)")
        page.locator("[data-test=talk-line][data-state=hearing]").wait_for(
            timeout=SHOWN
        )
        page.evaluate("window.speaks(false)")
        page.locator("[data-test=talk-line][data-state=failed]").wait_for(timeout=SHOWN)
        # Both sentences share the vocabulary fetched at the start of the talk.
        assert sum("/api/settings/voice" in url for url in requests[before_talk:]) == 1
        page.locator("[data-test=talk-end]").click()
        page.locator("[data-test=talk-line]").wait_for(state="detached", timeout=SHOWN)
        wait_until_sync(
            lambda: page.evaluate(KEPT) == 1, what="failed speech to be kept"
        )
        page.reload()
        assert LABEL in page.locator("[data-test=voice-retry-to]").inner_text(
            timeout=SHOWN
        )
        write_on_retry("the second try")
        assert box.input_value() == "the second try"
        wait_until_sync(lambda: page.evaluate(KEPT) == 0, what="the recording to go")
        assert len(said_by_user()) == 1
        assert sent() == (0, 0)

        # A live pass failing mid-way leaves recording on; retry still uses `recognize`.
        box.fill("")
        page.evaluate(
            "window.__qaAsr = { partial: 'draft words', text: 'whole retry' }"
        )
        button.click()
        is_now("recording")
        page.locator("[data-test=voice-preview]", has_text="draft words").wait_for(
            timeout=SHOWN
        )
        heard = page.evaluate(
            "() => { const was = window.__qaHeard ?? 0; window.__qaAsr.liveFail = true; return was }"
        )
        page.wait_for_function(
            "(was) => window.__qaHeard > was && window.__qaLiveFailed",
            arg=heard,
            timeout=SHOWN,
        )
        is_now("recording")
        assert box.input_value() == ""
        button.click()
        is_now("failed")
        assert preview.count() == 0
        assert sent() == (0, 0)
        page.locator("[data-test=voice-retry]").click()
        is_now("written")
        assert box.input_value() == "whole retry"
        assert sent() == (0, 0)

        # In the compact composer the controls must leave room for the preview.
        page.set_viewport_size({"width": 412, "height": 915})
        box.fill("")
        page.evaluate("window.__qaAsr = { partial: 'never kept' }")
        button.click()
        is_now("recording")
        preview.wait_for(timeout=SHOWN)
        assert preview.bounding_box()["width"] > 100
        page.locator("[data-test=voice-discard]").click()
        is_now("dropped")
        assert preview.count() == 0
        assert box.input_value() == ""
        page.set_viewport_size({"width": 1440, "height": 900})

        # A page that reloads retries with the same recognizer.
        fail_to_hear()
        page.reload()
        page.locator("[data-test=voice-retry]").wait_for(timeout=SHOWN)
        write_on_retry("after the reload")
        assert box.input_value() == "after the reload"
        assert sent() == (0, 0)

        # Only this recording goes to KT; the browser's choice stays, and the next one is local.
        fail_to_hear()
        assert LABEL in page.locator("[data-test=voice-retry-to]").inner_text()
        service.texts = ["the host hears it"]
        before = sent()
        page.locator("[data-test=voice-retry-kt]").click()
        is_now("written")
        assert box.input_value() == "the host hears it"
        assert sent() == (before[0] + 1, before[1] + 1)
        assert service.asked[-1].seconds > 0.9
        browser_kept()

        # Choosing the model of KT does not move a kept recording of this browser to it.
        fail_to_hear()
        choose("server")
        open_session()
        assert LABEL in page.locator("[data-test=voice-retry-to]").inner_text()
        write_on_retry("the original recognizer")
        assert box.input_value() == "the original recognizer"
        assert sent() == (before[0] + 1, before[1] + 1)

        # A recording made with the model of KT waits for one destination to be chosen.
        box.fill("")
        before = sent()
        service.refusal = (500, {"error": {}})
        speak()
        is_now("failed")
        assert sent() == (before[0] + 1, before[1] + 1)
        choose(SELECTOR)
        open_session()
        page.locator("[data-test=voice-retry-client]").wait_for(timeout=SHOWN)
        assert page.locator("[data-test=voice-retry]").count() == 0
        assert page.locator("[data-test=voice-retry-kt]").is_visible()
        page.evaluate("window.__qaAsr = { text: 'the browser hears it' }")
        page.locator("[data-test=voice-retry-client]").click()
        is_now("written")
        assert box.input_value() == "the browser hears it"
        assert sent() == (before[0] + 1, before[1] + 1)
        browser_kept()

        # A disabled extension is named missing; the kept recording waits and is not sent.
        kept_sent = sent()
        fail_to_hear()
        server.http.put(
            f"/api/extensions/ui/{PACKAGE}", json={"enabled": False}
        ).raise_for_status()
        missing_is_told()
        assert sent() == kept_sent

        # Enabled again, the same recording goes on with the recognizer it was made for.
        server.http.put(
            f"/api/extensions/ui/{PACKAGE}", json={"enabled": None}
        ).raise_for_status()
        open_session()
        write_on_retry("enabled again")
        assert box.input_value() == "enabled again"
        assert sent() == kept_sent

        # An uninstalled package takes the recognizer away; nothing goes to the server.
        fail_to_hear()
        server.post("/api/catalog/packages/uninstall", {"name": PACKAGE})
        wait_until_sync(
            lambda: all(
                one["package"] != PACKAGE
                for one in server.get("/api/extensions/ui")["packages"]
            ),
            what="the package to be gone",
        )
        missing_is_told()
        assert sent() == kept_sent
        page.locator("[data-test=voice-dismiss]").click()
        line.wait_for(state="detached", timeout=SHOWN)

        # The model of KT still writes down what is said, as the positive control.
        choose("server")
        open_session()
        box.fill("")
        before = sent()
        service.texts = ["by the server"]
        speak()
        is_now("written")
        assert box.input_value() == "by the server"
        assert sent() == (before[0] + 1, before[1] + 1)
        assert service.asked[-1].seconds > 0.9
        assert errors == []
