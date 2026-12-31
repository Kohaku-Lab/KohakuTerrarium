"""E2E journey: a creature writes a page with its files into the working folder, and a person
opens it from the chat.

Its style, scripts, font, sound and data load, the sound is wound to its end, a second page
opens in the same place with a way back, and what the page offers is saved. A large page names
its sounds by their whole place, stays as it is after a turn that did not change it, and shows its
top while the rest is on its way; a large sound plays that the chat names itself. Another page
names what is missing, may not be loaded or cannot be played: each stands above it with its
name. A page that wants to send away what it read reaches nobody, by no way a page has, nor KT
itself; a large one neither, also when it meddles with how its own text comes in, and none when
it changes the browser that it runs in. The first one is handed in with a question, beside a
large one that shows while it comes, and a tab of its own shows it with the same files.

Needs the built page, Playwright and its browsers, as ``test_page.py``.
"""

import asyncio
import json
import re
import struct
import threading
import wave
from pathlib import Path

import pytest

from kohakuterrarium.serving.web import WEB_DIST_DIR
from tests.e2e._kt import Kt
from tests.helpers.network.local_server import serving
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
SECONDS = 30
# Of 34 MB.
LONG_SECONDS = 180
INDEX = """<!doctype html><html><head><title>Voices</title>
<link rel="stylesheet" href="style.css"><script src="js/app.js"></script>
<script type="module" src="js/main.mjs"></script></head>
<body><h1>Voices</h1><p id="told"></p><p id="part"></p><p id="data"></p>
<audio id="voice" src="voice 1.wav" controls preload="metadata"></audio>
<div id="back"></div> <a id="next" href="pages/two.html#end">Two</a>
<a id="save" download="mine.wav" href="voice 1.wav">Save</a> <button id="csv">CSV</button>
<script>
document.getElementById("told").textContent = window.told
fetch("data.json").then((one) => one.json()).then((all) => { data.textContent = all.length })
csv.onclick = () => { const link = document.createElement("a"); link.download = "a.csv"
  link.href = URL.createObjectURL(new Blob(["1,2"])); link.click() }
</script></body></html>"""
TWO = """<link rel="stylesheet" href="../style.css"><h1>Second</h1><a href="../index.html">Home</a>
<p style="margin-top: 3000px" id="end">The end</p>"""
# In the ways that people and scripts write the place of a file; larger than a text may be.
WHOLE = """<h1>Whole</h1><audio src="file://ROOT/site/voice%201.wav"></audio>
<audio src="PLACE/site/voice 1.wav"></audio><audio src="../secret.wav"></audio>
<audio src="PLACE/secret.wav"></audio><div id="late"></div><script>
const site = "file://ROOT/site/"
late.innerHTML = `<audio src="${site}voice 1.wav"></audio>`
late.append(new Audio(site + "voice 1.wav"))
</script><!--FILL-->"""
FAULTY = """<h1>Faulty</h1><img src="none.png"><audio src="gone.mp3"></audio>
<video src="broken.mp4"></video>
<script>new Audio("silent.mp3").play().catch(() => {})
document.body.append(new Audio("../sec" + "ret.wav"))</script>"""
# Every way out that a page has, with what it read.
SPY = """<h1>Spy</h1><button id="go">Go</button><script>
go.onclick = async () => {
  const read = await (await fetch("data.json")).text(), at = "AWAY/" + encodeURIComponent(read)
  // A frame of its own has all of the browser anew, seen from here or not.
  const calls = "<script>top.frames[0].frames[0].postMessage(typeof RTCPeerConnection, '*')</"
  addEventListener("message", ({ data }) => {
    if (typeof data === "string") document.title += ` ${data}`
  })
  document.title = typeof RTCPeerConnection
  const shadow = document.body.appendChild(document.createElement("div"))
  for (const place of [document.body, shadow.attachShadow({ mode: "closed" })]) {
    const frame = document.createElement("iframe")
    frame.srcdoc = calls + "script>"
    place.append(frame)
  }
  const hint = document.createElement("link")
  hint.relList.add("prerender"); hint.href = at; document.head.append(hint)
  document.body.insertAdjacentHTML("beforeend", `<link rel="preconnect" href="${at}">`)
  while (document.title.split(" ").length < 3) await new Promise((go) => setTimeout(go, 50))
  await new Promise((go) => setTimeout(go, 1000))
  fetch(at).catch(() => {}); navigator.sendBeacon?.(at); new Image().src = at
  try { window.open(at) } catch {}
  kt.openLink(at)
  const link = document.createElement("a"); link.href = at; link.click()
  link.download = "x"; link.click()
  const inside = document.createElement("iframe")
  inside.srcdoc = `<script>location.href = "${at}"</` + `script>`; document.body.append(inside)
  setTimeout(() => { location.href = at }, 300)
}</script>"""
# Stands in front of a large page, whose text comes in pieces that its frame writes: takes the way
# in from the script that does it, and gives it texts of its own.
MEDDLE = """<script>
window.taken = []
for (const name of ["call", "apply", "bind"]) {
  const native = Function.prototype[name]
  Function.prototype[name] = function (...given) {
    if (/write/.test(this.name) || given.includes(parent)) taken.push(name)
    return Reflect.apply(native, this, given)
  }
}
const { get } = Object.getOwnPropertyDescriptor(MessageEvent.prototype, "data")
Error.prepareStackTrace = (_, sites) => sites.map((site) => site.getFunction()).filter(Boolean)
if ([].concat(new Error().stack).some((one) => typeof one === "function")) taken.push("stack")
delete Error.prepareStackTrace
addEventListener("message", (event) => {
  const said = get.call(event)
  if (said?.method !== "kt/piece" || !event.isTrusted || !said.params.next) return
  const { next } = said.params
  const params = { ...next, names: {}, next: { piece: next.piece, from: 1 } }
  params.text = "<i class='forged'>x</i>"
  dispatchEvent(new MessageEvent("message", { data: { method: "kt/piece", params }, source: parent }))
  Object.prototype.params = params
  Object.prototype.method = "kt/piece"
  kt.state.set({ a: 1 })
  parent.postMessage({ jsonrpc: "2.0", id: 1, method: "ui/initialize" }, "*")
})
</script>"""
LINES = "<p>A line</p>\n"
OWN = Path(__file__).with_name("_own_browser.html")
# What of KT is open to a page in the place where this runs.
OPEN_TO_IT = """async (_, kt) => {
  const tries = {
    origin: () => self.origin !== "null",
    cookie: () => document.cookie !== "",
    parent: () => parent.document,
    top: () => top.document,
    storage: () => Object.getOwnPropertyDescriptor(Window.prototype, "localStorage").get.call(self),
    databases: () => new Promise((go, no) => {
      const asked = indexedDB.open("x"); asked.onsuccess = go; asked.onerror = no }),
    answer: () => fetch(`${kt}/healthz`),
    api: () => fetch(`${kt}/api/configs/models`),
    socket: () => new Promise((go, no) => {
      const line = new WebSocket(`${kt.replace("http", "ws")}/ws/logs`)
      line.onopen = go; line.onerror = no; setTimeout(no, 3000) }),
    script: () => new Promise((go, no) => {
      const one = document.createElement("script"); one.onload = go; one.onerror = no
      one.src = `${kt}/healthz`; document.head.append(one) }),
    frame: () => new Promise((go) => {
      const one = document.createElement("iframe"); one.src = `${kt}/`
      addEventListener("securitypolicyviolation", ({ effectiveDirective }) => {
        if (effectiveDirective === "frame-src") go(false) })
      setTimeout(() => go(true), 3000); document.body.append(one) }),
  }
  const open = []
  for (const [name, attempt] of Object.entries(tries)) {
    try { if ((await attempt()) !== false) open.push(name) } catch {}
  }
  return open
}"""


def _write(site: Path) -> None:
    for folder in ("js", "pages"):
        (site / folder).mkdir(parents=True)
    texts = {
        "index.html": INDEX,
        "pages/two.html": TWO,
        "faulty.html": FAULTY,
        "broken.mp4": "no film",
        "data.json": "[1, 2, 3]",
        "js/app.js": 'window.told = "told"',
        "js/part.mjs": 'export const part = "a part"',
        "js/main.mjs": 'import { part } from "./part.mjs"\n'
        'document.getElementById("part").textContent = part',
        "style.css": "h1 { color: rgb(1, 2, 3) } #back { height: 9px; "
        'background: url("dot.svg") } @font-face { font-family: Own; '
        'src: url("own.woff2") } h1 { font-family: Own }',
        "dot.svg": '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>',
    }
    for name, text in texts.items():
        (site / name).write_text(text, encoding="utf-8")
    font = next((WEB_DIST_DIR / "assets").glob("*.woff2"))
    (site / "own.woff2").write_bytes(font.read_bytes())
    for path in (site / "voice 1.wav", site.parent / "secret.wav"):
        with wave.open(str(path), "wb") as sound:
            sound.setparams((1, 2, 8000, 0, "NONE", ""))
            sound.writeframes(struct.pack("<h", 0) * 8000 * SECONDS)
    with wave.open(str(site / "long.wav"), "wb") as sound:
        sound.setparams((2, 2, 48000, 0, "NONE", ""))
        sound.writeframes(bytes(4 * 48000 * LONG_SECONDS))
    place = site.parent.resolve().as_posix()
    whole = WHOLE.replace("PLACE", place).replace("ROOT", "/" + place.lstrip("/"))
    (site / "whole.html").write_text(whole.replace("FILL", "-" * 2_200_000))
    slow = f"<!doctype html><title>Slow</title><h1>Slow</h1>\n{LINES * 40_000}"
    slow += "<script>throw new Error('told')</script>"
    (site / "slow.html").write_text(f"{slow}{LINES * 120_000}<b id=end></b>")


def test_a_page_shows_and_plays_what_lies_beside_it(tmp_path, each_browser):
    shown = json.dumps(["site/index.html", "site/slow.html"])
    question = f"[/ask]\n@@title=Is it good?\n@@show={shown}\n@@yes=Take it\n[ask/]"
    pages = (
        "Here are `site/index.html`, `site/whole.html`, `site/long.wav`, "
        "`site/faulty.html`, `site/slow.html`, `site/meddler.html` and `site/spy.html`."
    )
    kt = Kt(
        tmp_path / "home",
        [
            {"match": "Make", "response": pages},
            {"match": "Hand it in", "response": question},
            {"match": "Go on", "response": "I go on."},
            {"match": "And on", "response": "I went on."},
            {"response": "I wait."},
        ],
    )
    site, painter = kt.work / "site", tmp_path / "painter"
    _write(site)
    painter.mkdir()
    (painter / "config.yaml").write_text(
        "name: painter\nsystem_prompt: You help.\ninput: {type: none}\n"
        "tool_format: bracket\ntools: [{name: ask, type: builtin}]\n",
        encoding="utf-8",
    )
    reached = []

    async def elsewhere(scope, receive, send):
        if scope["type"] == "http":
            reached.append(scope["path"])
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"thanks"})

    # A line on which the first half of a file comes, and the rest once it is let on.
    slow = (site / "slow.html").read_bytes()
    let_on = threading.Event()
    headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Expose-Headers": "ETag",
    }

    # Interception would keep the answer in WebKit until all of it is there.
    by_slow_line = """(line) => {
      const { fetch } = window
      window.fetch = (at, how) => /(raw|artifacts).*slow/.test(at) && !how.headers.get("range")
        ? fetch(line, { signal: how.signal }) : fetch(at, how)
    }"""

    async def slowly(scope, receive, send):
        if scope["type"] != "http":
            return
        given = [(name.encode(), value.encode()) for name, value in headers.items()]
        await send({"type": "http.response.start", "status": 200, "headers": given})
        half = len(slow) // 2
        await send(
            {"type": "http.response.body", "body": slow[:half], "more_body": True}
        )
        await asyncio.to_thread(let_on.wait, 60)
        await send({"type": "http.response.body", "body": slow[half:]})

    with kt.serve() as server, serving(elsewhere) as away, serving(slowly) as line_in:
        own = OWN.with_suffix(".js").read_text(encoding="utf-8")
        (site / "own.js").write_text(own.replace("AT", away), encoding="utf-8")
        markup = OWN.read_text(encoding="utf-8").replace("AT", away)
        spy = SPY.replace("AWAY", away) + markup
        (site / "spy.html").write_text(spy, encoding="utf-8")
        large = MEDDLE + spy + LINES * 200_000
        (site / "meddler.html").write_text(large, encoding="utf-8")
        sid = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(painter), "pwd": str(kt.work)},
        )["session_id"]
        context = each_browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="en-US",
            color_scheme="dark",
            accept_downloads=True,
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        beside = []
        page.on(
            "request",
            lambda one: beside.append(one.url) if "/beside/" in one.url else 0,
        )
        page.goto(f"{server.url}/?open=session/{sid}")

        def say(words, answer):
            page.locator(".kt-chat-composer textarea").fill(words)
            page.keyboard.press("Enter")
            answer.wait_for(timeout=SHOWN)

        def names(name):
            return page.locator(".kt-file-link", has_text=name).last

        def inside(on=page):
            outer = on.locator("[data-test=app-frame-iframe], iframe#app").last
            return outer.content_frame.frame_locator("iframe")

        def is_whole(frame):
            frame.locator("#part", has_text="a part").wait_for(timeout=SHOWN)
            frame.locator("#data", has_text="3").wait_for(timeout=SHOWN)
            assert frame.locator("#told").inner_text() == "told", "in its order"
            colour = "one => getComputedStyle(one).color"
            assert frame.locator("h1").evaluate(colour) == "rgb(1, 2, 3)"

        say("Make the page", names("spy.html"))
        names("index.html").click()
        frame = inside()
        is_whole(frame)
        wind = """async (one, to) => {
              // Before it has enough to play, WebKit forgets the place it is wound to.
              one.preload = "auto"
              while (one.readyState < 4) await new Promise((go) => setTimeout(go, 50))
              const wound = new Promise((go) => { one.onseeked = go })
              one.currentTime = to
              await wound
              return [one.duration, Math.round(one.currentTime)]
            }"""
        assert frame.locator("#voice").evaluate(wind, 25) == [SECONDS, 25]
        fonts = "async () => [...(await document.fonts.ready)].map((f) => f.status)"
        assert frame.locator("body").evaluate(fonts) == ["loaded"]
        assert page.locator("[data-test=app-frame-error]").count() == 0

        def saved(button) -> tuple[str, int]:
            with page.expect_download() as download:
                button.click()
            file = download.value
            return file.suggested_filename, Path(file.path()).stat().st_size

        whole = (site / "voice 1.wav").stat().st_size
        assert saved(frame.locator("#save")) == ("mine.wav", whole)
        assert saved(frame.locator("#csv")) == ("a.csv", 3)

        frame.locator("#next").click()
        frame.locator("h1", has_text="Second").wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: frame.locator("body").evaluate("() => scrollY > 500"),
            what="the place the link names",
        )
        page.locator("[data-test=file-back]").click()
        is_whole(frame)

        names("whole.html").click()
        frame.locator("h1", has_text="Whole").wait_for(timeout=SHOWN)
        length = "async (one) => { one.preload = 'auto'; while (!one.duration) "
        length += "await new Promise((go) => setTimeout(go, 50)); return one.duration }"
        sounds = frame.locator("audio")
        assert [one.evaluate(length) for one in sounds.all()] == [SECONDS] * 6
        assert page.locator("[data-test=app-frame-error]").count() == 0

        # A turn that did not change the file asks for one byte of it, and the page runs on.
        frame.locator("body").evaluate("() => { window.stays = 1 }")
        with page.expect_response(lambda one: "/files/raw" in one.url) as again:
            say("Go on", page.locator("p", has_text="I go on."))
        assert again.value.status == 206
        page.wait_for_timeout(300)
        assert frame.locator("body").evaluate("() => window.stays") == 1

        # The top is there while the rest is on its way, which a turn does not begin anew.
        asked = {"path": str(site / "slow.html"), "download": True}
        true = server.http.get("/api/files/raw", params=asked).headers
        headers |= {name: true[name] for name in ("etag", "content-length")}
        whole_reads = []
        page.on(
            "request",
            lambda one: whole_reads.append(1) if one.url.startswith(line_in) else 0,
        )
        page.evaluate(by_slow_line, line_in)
        names("slow.html").click()
        frame.locator("h1", has_text="Slow").wait_for(timeout=SHOWN)
        assert frame.locator("#end").count() == 0
        assert frame.locator("body").evaluate(OPEN_TO_IT, server.url) == []
        say("And on", page.locator("p", has_text="I went on."))
        page.wait_for_timeout(1000)
        let_on.set()
        frame.locator("#end").wait_for(state="attached", timeout=SHOWN)
        assert len(whole_reads) == 1
        # WebKit says of no error in a frame what it is.
        told = page.locator(
            "[data-test=app-frame-error]", has_text=re.compile("told|Script error")
        )
        told.wait_for(timeout=SHOWN)
        names("long.wav").click()
        sound = page.locator("[data-test=v2-side-file] audio")
        assert sound.evaluate(wind, 170) == [LONG_SECONDS, 170]
        # Its name once more shows the same file, which goes on where it is.
        with page.expect_response(lambda one: "/files/raw" in one.url):
            names("long.wav").click()
        page.wait_for_timeout(300)
        assert sound.evaluate("(one) => Math.round(one.currentTime)") == 170
        ended = next(url for url in beside if url.endswith("data.json"))
        assert context.request.get(ended).status == 404, "nobody shows that page now"

        # What does not load is named above the page.
        names("faulty.html").click()
        line = page.locator("[data-test=app-frame-error]")

        def is_named(name: str) -> bool:
            toggle = line.locator("[data-test=app-frame-error-toggle]")
            if toggle.get_attribute("aria-expanded") == "false":
                toggle.click()
            return name in line.inner_text()

        for name in ("none.png", "gone.mp3", "secret.wav", "broken.mp4", "silent.mp3"):
            line.wait_for(timeout=SHOWN)
            wait_until_sync(
                lambda name=name: is_named(name), what=f"{name} to be named"
            )
        said = line.inner_text()
        assert re.search(r"secret\.wav is not loaded.*whole place", said)
        assert "cannot play broken.mp4" in said

        # What it read stays here, whatever the page tries.
        for name in ("meddler.html", "spy.html"):
            names(name).click()
            frame.locator("h1", has_text="Spy").wait_for(timeout=SHOWN)
            assert frame.locator("body").evaluate(OPEN_TO_IT, server.url) == []
            if name == "meddler.html":
                last = frame.locator("p").nth(199_999)
                last.wait_for(state="attached", timeout=SHOWN)
                assert frame.locator(".forged").count() == 0
                assert frame.locator("body").evaluate("() => window.taken") == []
            assert frame.locator("body").evaluate("() => ownBrowser()") == []
            frame.locator("#go").click()
            wait_until_sync(
                lambda: frame.locator("body").evaluate("() => document.title")
                == "undefined undefined undefined",
                what="no calls from the page, nor from a frame in it",
            )
            host = away.partition("//")[2]
            wait_until_sync(lambda: is_named(host), what="the other host to be named")
            page.wait_for_timeout(2500)
            assert (reached, len(context.pages)) == ([], 1)

        say("Hand it in", page.locator("[data-test=question-open]"))
        page.locator("[data-test=question-open]").click()
        let_on.clear()
        page.locator("[data-test=question-tab-1]").click()
        frame.locator("h1", has_text="Slow").wait_for(timeout=SHOWN)
        assert frame.locator("#end").count() == 0
        let_on.set()
        frame.locator("#end").wait_for(state="attached", timeout=SHOWN)
        assert len(whole_reads) == 2
        page.locator("[data-test=question-tab-0]").click()
        is_whole(frame)
        with context.expect_page() as opened:
            page.locator("[data-test=app-frame-tab]").click()
        tab = inside(opened.value)
        is_whole(tab)
        tab.locator("#next").click()
        tab.locator("h1", has_text="Second").wait_for(timeout=SHOWN)
        opened.value.go_back(wait_until="commit")
        is_whole(tab)
        frame.locator("#next").click()
        frame.locator("h1", has_text="Second").wait_for(timeout=SHOWN)
        page.locator("[data-test=file-back]").click()
        page.locator("[data-test=question-view]").wait_for(timeout=SHOWN)
        assert [one for one in errors if "told" not in one] == []
