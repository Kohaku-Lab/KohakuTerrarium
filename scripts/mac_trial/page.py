"""A page that writes down all that reaches it, served on this Mac."""

import http.server
import json
import threading
from pathlib import Path

from local_server import LocalServer

PAGE = """<!doctype html><meta charset="utf-8"><title>Trial page</title>
<style>body { margin: 0 } * { box-sizing: border-box }
#press { position: absolute; left: 20px; top: 20px; width: 160px; height: 40px }
#field { position: absolute; left: 20px; top: 80px; width: 560px; height: 90px }
#paper { position: absolute; left: 20px; top: 190px; width: 560px; height: 210px;
  background: #dde6ee }
#end { position: absolute; top: 4000px }</style>
<button id="press">Press me</button><textarea id="field"></textarea>
<div id="paper"></div><div id="end">end</div><script>
const say = (kind, more) => fetch("/note", { method: "POST",
  body: JSON.stringify({ kind, ...more }) })
const paper = document.getElementById("paper"), field = document.getElementById("field")
document.getElementById("press").onclick = () => say("pressed")
field.oninput = () => say("input", { text: field.value })
for (const kind of ["mousedown", "mouseup", "dblclick", "contextmenu", "mousemove"])
  paper.addEventListener(kind, (e) => (kind != "mousemove" || held) &&
    say(kind, { x: e.offsetX, y: e.offsetY, button: e.button, buttons: e.buttons }))
let last = 0, held = false
addEventListener("mousedown", () => { held = true }, true)
addEventListener("mouseup", () => { held = false }, true)
addEventListener("scroll", () => {
  if (performance.now() - last > 100) { last = performance.now(); say("scroll", { y: scrollY }) }
})
addEventListener("keydown", (e) => say("key", { key: e.key }))
say("ready", { left: screenX, top: screenY, chrome: outerHeight - innerHeight })
</script>"""


class Page:
    """Serves the page at ``address``; ``events`` are what it told so far."""

    def __init__(self, log: Path) -> None:
        self.events: list[dict] = []
        events = self.events

        class Answers(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self._answer(PAGE.encode())

            def do_POST(self) -> None:
                said = self.rfile.read(int(self.headers["Content-Length"]))
                events.append(json.loads(said))
                with log.open("a", encoding="utf-8") as file:
                    file.write(said.decode() + "\n")
                self._answer(b"")

            def _answer(self, body: bytes) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_said) -> None:
                pass

        server = LocalServer(0, Answers)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.address = f"http://127.0.0.1:{server.server_port}/"

    def of(self, kind: str) -> list[dict]:
        return [event for event in self.events if event["kind"] == kind]
