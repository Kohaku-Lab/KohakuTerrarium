"""Integration test for the pages of public websites: a creature works on ordinary ones.

A shop with a hundred links above its table, a dialog that puts the page into a new
wrapper, a field of chips, a drawing area without controls, a list that scrolls in
itself, a place to drop files, a save button that asks for a file dialog, and a PDF.
"""

import json

import pymupdf
import pytest

from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.core.agent import Agent
from tests.helpers.browser.site import FixtureSite, browsers_env
from tests.integration.screen.test_browser import (
    CONFIG,
    Creature,
    StepLLM,
    ref_of,
    within,
)

pytestmark = [pytest.mark.xdist_group("browser"), pytest.mark.timeout(120)]

LINKS = "".join(
    f'<a href="/department/{n}?campaign={"x" * 150}">Department {n}</a> '
    for n in range(100)
)
ROWS = "".join(
    f"<tr><td>Lamp {n}</td><td>{n} pieces</td><td>Tokyo</td></tr>" for n in range(400)
)
SHOP = f"""<!doctype html><title>Shop</title><header><nav>{LINKS}</nav></header>
<main><h1>Lamps</h1><p>See the <a href="/prices">price list</a> first.</p>
<table><tr><th>Name</th><th>Stock</th><th>Place</th></tr>{ROWS}</table>
<h2>Returns</h2><p>Within thirty days.</p><h2>Contact</h2><p>By letter.</p></main>"""
BENCH = """<!doctype html><title>Bench</title>
<div id=app><h1>Bench</h1>
<label>Tags <input id=tags></label><ul id=chips><li>Maths</li></ul>
<button onclick="
  const wrap = document.createElement('div'); app.before(wrap); wrap.append(app);
  box.hidden = false">Send</button>
<button id=save>Save</button>
<div id=scroller tabindex=0 style="position:absolute;left:0;top:300px;width:300px;
  height:100px;overflow:auto"><p style="height:4000px">long</p></div>
<div id=zone style="position:absolute;left:400px;top:300px;width:200px;height:100px">
</div>
<div id=pad style="position:absolute;left:0;top:450px;width:600px;height:200px"></div>
<p id=said></p><p id=typed></p></div>
<div id=box role=dialog aria-label="Sent" hidden>It is on its way.
<button onclick="box.remove()">Close</button></div>
<script>
const say = text => { said.textContent = text; };
tags.onkeydown = e => {
  if (['Backspace', 'Delete'].includes(e.key) && !tags.value) chips.innerHTML = '';
};
scroller.onscroll = () => say('the list has moved');
zone.ondragover = e => e.preventDefault();
zone.ondrop = async e => {
  e.preventDefault();
  const file = e.dataTransfer.files[0];
  say('dropped ' + file.name + ': ' + await file.text());
};
let held = false;
pad.onmousedown = () => { held = true; zone.hidden = true; };
onmouseup = () => { if (held) { held = false; zone.hidden = false; say('let go'); } };
addEventListener('keypress', e => {
  if (document.activeElement === document.body) typed.textContent += e.key;
});
save.onclick = async () => {
  if (window.showSaveFilePicker) { await showSaveFilePicker(); return; }
  const link = document.createElement('a');
  link.href = 'data:text/plain,drawing'; link.download = 'drawing.txt'; link.click();
};
</script>"""


def paper() -> bytes:
    with pymupdf.open() as document:
        for number in range(1, 13):
            text = f"Chapter {number} of the lamp book. " + "It is long. " * 80
            page = document.new_page()
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text)
        return document.tobytes()


async def test_a_creature_works_on_ordinary_public_pages(tmp_path, monkeypatch):
    """A long page: its table and not its menu, the rest by line, one part by its
    heading → a dialog told as what is new, and its end → chips kept → text typed on a
    drawing area → a list scrolled in itself → a drag that finds no end lets go → files
    dropped by place and refused elsewhere → a save without a file dialog → a script's
    result in a file → a PDF by its pages."""
    pytest.importorskip("playwright.async_api")
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    site = FixtureSite()
    site.html("/shop", SHOP)
    site.html("/bench", BENCH)
    site.file("/paper.pdf", paper(), "application/pdf")
    creature_dir, work = tmp_path / "creature", tmp_path / "work"
    creature_dir.mkdir()
    work.mkdir()
    (creature_dir / "system.md").write_text("You use websites.\n")
    config = CONFIG.format(port=site.port).replace("timeout_s: 8", "timeout_s: 2", 1)
    (creature_dir / "config.yaml").write_text(config)
    (work / "note.txt").write_text("two lines")
    llm = StepLLM()
    agent = await Agent.build(creature_dir, llm=llm, pwd=str(work), io="headless")
    creature = Creature(agent, llm)

    async def act(*actions, **more) -> str:
        return await creature.call("browser_act", actions=list(actions), **more)

    try:
        await within(agent.start(), "agent.start")
        page = await creature.call("browser_navigate", url=site.url("/shop"))
        if BrowserUnavailableError.__name__ in page or "not installed" in page:
            pytest.skip("no browser here")
        assert "Lamp 0 | 0 pieces | Tokyo" in page and len(page) < 10_000
        assert 'the "price list" [ref=' in page
        assert "Department 99" not in page and "xxxx" not in page
        start = int(page.split("start=")[1].split(" ")[0])
        last = next(n for n in range(400) if f"Lamp {n} |" not in page)
        rest = await creature.call("browser_snapshot", start=start)
        assert f"Lamp {last} |" in rest and f"Lamp {last - 1} |" not in rest
        part = await creature.call("browser_snapshot", query="returns")
        assert "Within thirty days." in part
        assert "By letter." not in part and "Lamp" not in part

        bench = await creature.call("browser_navigate", url=site.url("/bench"))
        sent = await act({"kind": "click", "name": "Send"})
        assert '+ - dialog "Sent"' in sent and "It is on its way." in sent
        assert "Bench" not in sent.split("Page changes")[1], sent
        closed = await act({"kind": "click", "name": "Close"})
        assert "Gone: " in closed and 'dialog "Sent"' in closed

        tags = ref_of(bench, "textbox", "Tags")
        await act({"kind": "type", "ref": tags, "text": "Art", "slowly": True})
        assert "Maths" in await creature.call("browser_snapshot")

        typed = await act(
            {"kind": "click", "x": 300, "y": 600}, {"kind": "type", "text": "Hello"}
        )
        assert "Hello" in typed.split("Page changes")[1]
        moved = await act({"kind": "scroll", "x": 100, "y": 350, "dy": 200})
        assert "the list has moved" in moved
        dragged = await act(
            {"kind": "drag", "x": 100, "y": 600, "to": ref_of(bench, "button", "Send")},
        )
        assert "let go" in dragged

        dropped = await act(
            {"kind": "upload", "x": 500, "y": 350, "files": [0]}, files=["note.txt"]
        )
        assert "dropped note.txt: two lines" in dropped
        refused = await act(
            {"kind": "upload", "x": 100, "y": 600, "files": [0]}, files=["note.txt"]
        )
        assert "failed" in refused and "takes no files there" in refused

        saved = await act({"kind": "click", "name": "Save"})
        assert "Downloaded: drawing.txt" in saved, saved
        assert [p.read_text() for p in work.rglob("drawing.txt")] == ["drawing"]
        many = "() => Array.from({length: 5000}, (_, n) => ({n}))"
        told = await creature.call("browser_eval", expression=many, path="out/n.json")
        assert len(told) < 1500 and "Saved to" in told
        kept = json.loads((work / "out" / "n.json").read_text(encoding="utf-8"))
        assert [each["n"] for each in kept] == list(range(5000))

        book = await creature.call("browser_navigate", url=site.url("/paper.pdf"))
        if "Downloaded: paper.pdf" in book:
            return  # a headless shell of Chromium has no viewer
        assert 'document "PDF, 12 pages"' in book and "Chapter 1 of" in book
        assert "may still be loading" not in book
        seventh = await creature.call(
            "browser_navigate", url=site.url("/paper.pdf#page=7")
        )
        assert "Chapter 7 of" in seventh and "Chapter 1 of" not in seventh
        found = await creature.call("browser_snapshot", query="Chapter 11")
        assert "Page 11 of 12" in found and "Chapter 10" not in found
    finally:
        await within(agent.stop(), "agent.stop")
        site.close()
