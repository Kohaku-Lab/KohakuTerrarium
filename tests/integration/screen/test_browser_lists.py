"""Integration test for long lists of ``browser_act``: a creature works through an order book.

The site draws its table anew after every press, as many web apps do, so each control
gets a new ref while a list is still going on. What matters is what reached the server:
exactly the rows that were meant, and nothing after the step where a list ended.
"""

import json
import re
from urllib.parse import urlsplit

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

OPTIONS = """<!doctype html><title>Options</title><h1>Options</h1><div id=list></div>
<script>
const on = new Set();
function draw() {
  list.innerHTML = ['Gift wrap', 'Express', 'Sold out'].map(name =>
    `<label><input type=checkbox ${on.has(name) ? 'checked' : ''}
      onchange="turn('${name}')"> ${name}</label>`).join('');
}
function turn(name) {
  fetch('/turned/' + name.replace(' ', '-'));
  if (name !== 'Sold out') on.has(name) ? on.delete(name) : on.add(name);
  draw();
}
draw();
</script>"""
NOTE = """<!doctype html><title>Note</title><label>Note <input></label>
<button onclick="fetch('/saved')">Save</button>
<div id=bar style="position:fixed;inset:0;background:#fff">We use cookies.
<button onclick="bar.remove(); veil.hidden = ask.hidden = false">Accept</button></div>
<div id=veil hidden style="position:fixed;inset:0;background:#0006"></div>
<div id=ask hidden role=dialog style="position:fixed;top:300px">How do you like it?
<button onclick="veil.remove(); ask.remove()">Maybe later</button></div>"""


SANDBOX = """\
  - name: sandbox
    options:
      network_allowlist: ["127.0.0.1"]
"""


class OrderBook:
    """A server-rendered table; ``shipped`` is what somebody pressed, in order."""

    def __init__(self, site: FixtureSite, orders: list[tuple[int, str]]) -> None:
        self.orders, self.shipped = orders, []
        site.routes["/orders"] = self.page
        site.routes["/ship"] = self.ship

    def page(self, handler) -> None:
        rows = "".join(
            f"<tr><td>{name}</td><td>"
            + (
                "shipped"
                if number in self.shipped
                else f"<button onclick=\"fetch('/ship?{number}')"
                '.then(() => location.reload())">Ship</button>'
            )
            + "</td></tr>"
            for number, name in self.orders
        )
        left = len(self.orders) - len(self.shipped)
        answer(
            handler,
            f"<!doctype html><title>Orders</title><h1>Orders</h1><p>{left} to go</p>"
            f"<table>{rows}</table>",
        )

    def ship(self, handler) -> None:
        self.shipped.append(int(urlsplit(handler.path).query))
        answer(handler, "ok")


def answer(handler, text: str) -> None:
    body = text.encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def ship_refs(text: str) -> dict[str, list[str]]:
    """The refs of the ``Ship`` buttons by the name in their row."""
    refs: dict[str, list[str]] = {}
    for name, ref in re.findall(
        r'cell "([^"]+)"[^\n]*\n[^\n]*\n?[^\n]*button "Ship"[^\n]*?\[ref=(\w+)\]', text
    ):
        refs.setdefault(name, []).append(ref)
    return refs


def click(ref: str) -> dict[str, str]:
    return {"kind": "click", "ref": ref}


async def test_a_creature_works_through_an_order_book_in_long_lists(
    tmp_path, monkeypatch
):
    """23 rows in one list on a page that is drawn anew each time → two rows that read
    alike → a row deleted, so that the next has its place → that one by the text of its
    row → boxes that are replaced when ticked → a covered button → lists that open an
    address in their middle: refused by the network policy, by the sandbox and after a
    redirect, and a download → opening while ``browser_navigate`` is turned off."""
    pytest.importorskip("playwright.async_api")
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    site, listener = FixtureSite(), FixtureSite()
    names = [f"Order {n} for person {n}" for n in range(1, 24)] + ["Twin", "Twin"]
    book = OrderBook(site, list(enumerate(names, 1)))
    site.html("/options", OPTIONS)
    site.html("/note", NOTE)
    for path in ("/saved", "/turned/Gift-wrap", "/turned/Express", "/turned/Sold-out"):
        site.file(path, b"ok", "text/plain")
    creature_dir, work = tmp_path / "creature", tmp_path / "work"
    creature_dir.mkdir()
    work.mkdir()
    (creature_dir / "system.md").write_text("You ship orders.\n")
    (creature_dir / "config.yaml").write_text(CONFIG.format(port=site.port) + SANDBOX)
    llm = StepLLM()
    agent = await Agent.build(creature_dir, llm=llm, pwd=str(work), io="headless")
    creature = Creature(agent, llm)
    orders = site.url("/orders")

    async def act(*actions) -> str:
        return await creature.call("browser_act", actions=list(actions))

    try:
        await within(agent.start(), "agent.start")
        page = await creature.call("browser_navigate", url=orders)
        session = agent.plugins.get_plugin("browser").session
        if session.state != "ready":
            try:
                await within(session.navigate(orders), "direct navigate")
            except BrowserUnavailableError as exc:
                pytest.skip(f"no Chromium for Playwright: {exc}")
            pytest.fail(f"the first navigation failed:\n{page}")

        # One list, from the last row to the first, with the refs of the first page.
        refs = ship_refs(page)
        assert len(refs) == 24 and len(refs["Twin"]) == 2, page
        wanted = [refs[name][0] for name in names[:23]]
        shipped = await act(*[click(ref) for ref in reversed(wanted)])
        assert "Actions: 23 of 23 done" in shipped, shipped
        assert shipped.count("done — found again as ") == 22
        assert book.shipped == list(range(23, 0, -1))

        # Two rows that read alike are not told apart, and their refs are given.
        twin = refs["Twin"][1]
        unsure = await act({"kind": "open", "url": orders}, click(twin))
        assert "1. open " in unsure and "Actions: 1 of 2 done" in unsure, unsure
        assert "which one it is now is not sure" in unsure
        assert "called the same: " in unsure and len(book.shipped) == 23

        # The row was deleted: the one that has its place now is not pressed.
        book.orders, book.shipped = [(1, "Anna"), (2, "Ben"), (3, "Cleo")], []
        refs = ship_refs(await creature.call("browser_navigate", url=orders))
        del book.orders[1]
        gone = await act(
            {"kind": "open", "url": orders}, click(refs["Ben"][0]), click("e1")
        )
        assert f"2. click {refs['Ben'][0]}: failed" in gone, gone
        assert "its row is gone or reads differently" in gone
        assert "3. click e1: not executed" in gone and book.shipped == []
        row = await act({"kind": "click", "name": "Ship", "row": "Cleo"})
        assert "Actions: 1 of 1 done" in row and book.shipped == [3], row

        # A box counts as ticked by what the page shows, and is pressed once.
        options = await creature.call("browser_navigate", url=site.url("/options"))
        boxes = {
            name: ref_of(options, "checkbox", name)
            for name in ("Gift wrap", "Express", "Sold out")
        }
        ticked = await act(
            *({"kind": "check", "ref": ref} for ref in boxes.values()),
            {"kind": "click", "x": 1, "y": 1},
        )
        assert "Actions: 2 of 4 done" in ticked, ticked
        assert "the page shows it still not ticked" in ticked
        assert ticked.count("checked") >= 2 and "4. click at (1, 1): not" in ticked
        for name in ("Gift-wrap", "Express", "Sold-out"):
            assert site.hits[f"/turned/{name}"] == 1, name

        # What lies over a button is named with its own button, which works at once.
        note = await creature.call("browser_navigate", url=site.url("/note"))
        covered = await act(click(ref_of(note, "button", "Save")))
        assert "something lies over it" in covered, covered
        assert "over it lies: We use cookies." in covered and "/saved" not in site.hits
        # Under a layer without text it is the open dialog that is named.
        behind = await act(
            click(ref_of(covered, "button", "Accept")),
            click(ref_of(note, "button", "Save")),
        )
        assert "Actions: 1 of 2 done" in behind, behind
        assert "How do you like it?" in behind and "/saved" not in site.hits
        assert 'it has button "Maybe later"' in behind, behind
        uncovered = await act(
            click(ref_of(behind, "button", "Maybe later")),
            click(ref_of(note, "button", "Save")),
        )
        assert "Actions: 2 of 2 done" in uncovered and site.hits["/saved"] == 1

        # A refused address in the middle: what came before is done, nothing after.
        site.redirect("/out", listener.url("/secret"))
        refusals = (
            (
                listener.url("/secret"),
                "not in allow_hosts",
            ),  # by the browser's own rules
            (
                site.url("/orders", host="localhost"),
                "'localhost' not allowlisted",
            ),  # only by the sandbox
            (site.url("/out"), "blocked by the browser network policy"),
        )
        for number, (address, says) in enumerate(refusals):
            before = dict(site.hits)
            refused = await act(
                {"kind": "type", "name": "Note", "text": f"kept {number}"},
                {"kind": "open", "url": address},
                {"kind": "click", "name": "Save"},
            )
            assert "Actions: 1 of 3 done; stopped at 2 (failed)" in refused, refused
            assert f"2. open {address}: failed — " in refused, refused
            assert says in refused.split("2. open")[1].split("3. click")[0], refused
            assert "3. click" in refused and "not executed" in refused
            assert listener.total_hits() == 0
            for path in ("/saved", "/orders"):
                assert site.hits[path] == before[path], (address, path)
            if number < 2:
                still = await creature.call(
                    "browser_eval", expression="document.querySelector('input').value"
                )
                assert f"kept {number}" in still
        site.file(
            "/book.csv",
            b"Anna,3",
            "text/csv",
            **{"Content-Disposition": 'attachment; filename="book.csv"'},
        )
        fetched = await act(
            {"kind": "open", "url": site.url("/note")},
            {"kind": "open", "url": site.url("/book.csv")},
            {"kind": "click", "name": "Accept"},
            {"kind": "click", "name": "Maybe later"},
        )
        assert "Actions: 4 of 4 done" in fetched, fetched
        assert "it is a download; the page stays" in fetched
        assert "Downloaded: book.csv" in fetched
        assert (work / "browser-downloads" / "book.csv").read_bytes() == b"Anna,3"

        # Who turned the other tool off did not mean this way around it.
        agent.set_tool_enabled("browser_navigate", False)
        before = site.hits["/orders"]
        fenced = json.dumps(
            [{"kind": "click", "name": "Save"}, {"kind": "goto", "url": orders}]
        )
        off = await creature.call("browser_act", actions=f"```json\n{fenced}\n```")
        assert "browser_navigate" in off and "done" not in off, off
        assert (site.hits["/orders"], site.hits["/saved"]) == (before, 1)
        agent.set_tool_enabled("browser_navigate", True)
        assert "Actions: 2 of 2 done" in await act(*json.loads(fenced))
    finally:
        await within(agent.stop(), "agent.stop")
        site.close()
        listener.close()
