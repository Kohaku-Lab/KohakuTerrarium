"""A user speaks into the message box and hears the answer.

The microphone is a tone, the voice of the browser one that notes what it reads: a test
neither listens nor sounds. The service that writes the recording down is a stand-in.
"""

import json
import re

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.voice_server import voice_server
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(180)

SHOWN = 30_000
ANSWER = (
    "It is `src/shop/till.py:12`.\n\n```python\na = 1\nb = 2\n```\n\nShall I fix it?"
)
DEVICE = """
navigator.mediaDevices.getUserMedia = async () => {
  const context = new AudioContext()
  const tone = context.createOscillator()
  const out = context.createMediaStreamDestination()
  tone.connect(out)
  tone.start()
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
        page.locator("[data-test=reading-line]").wait_for(timeout=SHOWN)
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
