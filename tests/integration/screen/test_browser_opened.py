"""Integration test for ``studio/node/browser.py``: the user opens the browser in Settings.

A real :class:`Terrarium` with saved sessions runs creatures whose configs say
nothing about browsers, one that names the plugin, and one that wants an empty
browser each time. The user works through the routes behind the settings page. The
sites are a loopback server, the browser a real Chromium; the LLM is the only seam.

Skips when Playwright or its Chromium is missing.
"""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.browser import router
from kohakuterrarium.browser.driver.launch import LaunchPlan
from kohakuterrarium.browser.driver.playwright import PlaywrightDriver
from kohakuterrarium.browser.driver.processes import kill_tree
from kohakuterrarium.browser.kept import signed_in as signed_in_to
from kohakuterrarium.browser.kept.browser import KeptBrowser
from kohakuterrarium.browser.kept.folder import KeptFolder, folder_of
from kohakuterrarium.browser.program.here import CHROMIUM, PROGRAM
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.modules import (
    agent_list_modules,
    agent_toggle_plugin,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.network import host_api
from tests.helpers.browser.site import FixtureSite, browsers_env
from tests.helpers.waiting import wait_until
from tests.integration.screen.test_browser import LIMIT_S, Creature, StepLLM, within
from tests.integration.screen.test_browser_live import Watcher

pytestmark = [pytest.mark.xdist_group("browser"), pytest.mark.timeout(120)]

URL = "/api/settings/browser"
CONFIG = """\
name: {name}
system_prompt: You look things up.
controller:
  model: scripted
  tool_format: native
input:
  type: none
output:
  type: stdout
tools:
  - name: web_fetch
{more}"""
NAMED = "plugins:\n  - name: browser\n"
FRESH = NAMED + "    options: {fresh: true}\n"
DRAWN = """<p id=p>Loading</p><script>
setTimeout(() => { p.textContent = "Drawn a moment later" }, 700)</script>"""
LINKS = '<title>Site</title><a href="/other" target="_blank" rel="noopener">Other</a>'


ENTER = """<title>Enter</title><form action="/login"><input type="password" name="pw"
 style="position: absolute; left: 0; top: 0; width: 300px; height: 50px"></form>"""


@pytest.fixture
def site():
    """Greets who comes with the cookie of its login page, a stranger without."""
    site = FixtureSite()

    def welcome(handler) -> None:
        known = "member=yes" in (handler.headers.get("Cookie") or "")
        body = f"<title>Home</title><p>{'Welcome back' if known else 'Who is it'}</p>"
        body += DRAWN if handler.path == "/drawn" else ""
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body.encode())

    site.routes["/home"] = site.routes["/drawn"] = welcome
    site.html("/login", LINKS, **{"Set-Cookie": "member=yes; Max-Age=90000"})
    site.html("/other", "<title>Other</title>")
    site.html("/enter", ENTER)
    yield site
    site.close()


class Nobody:
    """A session that only takes part in the browser."""

    def __getattr__(self, name: str):
        return lambda *args: None


class House:
    """One run of KT with its creatures and the settings page of the user."""

    def __init__(self, engine: Terrarium) -> None:
        self.engine = engine
        app = FastAPI()
        app.include_router(router, prefix="/api/settings")
        service = LocalTerrariumService(engine)
        app.dependency_overrides[get_service] = lambda: service
        transport = httpx.ASGITransport(app)
        self.http = httpx.AsyncClient(transport=transport, base_url="http://kt")

    async def ask(self, method: str, path: str = "", **body):
        answer = await self.http.request(method, URL + path, json=body or None)
        assert answer.status_code == 200, answer.text
        return answer.json()

    async def move_in(self, folder, name: str, more: str = "") -> Creature:
        home = folder / name
        home.mkdir()
        (home / "config.yaml").write_text(CONFIG.format(name=name, more=more))
        llm = StepLLM()
        handle = await self.engine.add_creature(str(home), llm=llm, pwd=str(folder))
        return Creature(handle.agent, llm)

    async def close(self) -> None:
        await self.http.aclose()
        await within(self.engine.shutdown(), "shutdown")


def standing(creature: Creature) -> str:
    """What the page of the creature says of its browser."""
    modules = agent_list_modules(creature.agent)
    return next(m["standing"] for m in modules if m["name"] == "browser")


def kept_from(creature: Creature) -> set[str]:
    """The browser tools that the list of its tools shows as not there now."""
    modules = agent_list_modules(creature.agent)
    return {m["name"] for m in modules if m.get("held_back_by") == "browser"}


async def has_browser(creature: Creature) -> bool:
    """What holds after another turn, in the tools it may call and in what it is told."""
    result = await within(creature.agent.run("go on"), "a turn")
    assert result.ok, result.error
    schemas = creature.agent.controller.live_tool_schemas()
    tools = "browser_navigate" in {tool.name for tool in schemas}
    assert tools == ("## Browser pages" in creature.agent.get_system_prompt())
    return tools


async def test_the_user_opens_the_browser(site, tmp_path, monkeypatch):
    """closed, only who names it has it, and an address is read all the same → opened for the creatures that run → another
    KT has the logins open, and then not → one signs in, another is known there, the third starts empty → a window without an opener is
    the asker's → they open KT itself, a file and an address with a login, until one gets
    a sandbox → its network ends and it leaves the shared browser → somebody ends the
    browser, and the next step opens it → KT restarts and the login is there → it is
    forgotten → the user signs in beside the creatures → one creature keeps the browser by hand, closed
    for the others → and after a restart too."""
    pytest.importorskip("playwright.async_api")
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    operations.load()
    sessions = str(tmp_path / "sessions")
    house = House(Terrarium(session_dir=sessions))
    plain = await house.move_in(tmp_path, "plain")
    named = await house.move_in(tmp_path, "named", NAMED)
    fresh = await house.move_in(tmp_path, "fresh", FRESH)

    before = await house.ask("GET")
    if not before["program"]["chromium"]:
        await house.close()
        pytest.skip("no Chromium for Playwright")
    assert (before["open"], before["logins"]["used"]) == (False, False)
    assert [await has_browser(one) for one in (plain, named)] == [False, True]
    assert [standing(one) for one in (plain, named, fresh)] == [
        "closed",
        "shared",
        "own",
    ]
    assert "browser_navigate" in kept_from(plain) and not kept_from(named)

    # Reading an address needs no switch, also when the page draws its text by itself.
    drawn = await plain.call("web_fetch", url=site.url("/drawn"))
    assert "Drawn a moment later" in drawn and "Who is it" in drawn

    assert (await house.ask("PUT", open=True))["open"] is True
    assert await has_browser(plain) and not kept_from(plain)

    # While another KohakuTerrarium has the logins open, a browser without them serves.
    lock = FileLock(KeptFolder(folder_of(house.engine.data_dir)).lock)
    lock.acquire()
    assert "Who is it" in await named.call("browser_navigate", url=site.url("/home"))
    assert (await house.ask("GET"))["logins"]["used"] is False
    await named.call("browser_tabs", action="close_browser")
    lock.release()

    # One signs in; the other works in the same browser and is known there.
    signed_in = await plain.call(
        "browser_act", actions=[{"kind": "open", "url": site.url("/login")}]
    )
    assert "Welcome back" in await named.call(
        "browser_navigate", url=site.url("/home")
    ), signed_in
    assert "Who is it" in await fresh.call("browser_navigate", url=site.url("/home"))
    # The one page read for an address is nobody's: it has none of the logins.
    drawn = await named.call("web_fetch", url=site.url("/drawn"))
    assert "Drawn a moment later" in drawn and "Who is it" in drawn
    pids = [
        (await one.agent.plugins.get_plugin("browser").session.process_ids())[0]
        for one in (plain, named, fresh)
    ]
    assert pids[0] == pids[1] != pids[2]

    # A window that its page asked for belongs to who works on that page.
    await plain.call(
        "browser_act", actions=[{"kind": "click", "name": "Other", "role": "link"}]
    )
    assert "/other" in await plain.call("browser_tabs", action="list")
    tabs = await named.call("browser_tabs", action="list")
    assert "/home" in tabs and "/other" not in tabs and "/login" not in tabs

    # KohakuTerrarium itself, a file and an address with a login open, and the login
    # shows nowhere. A sandbox closes all three, the first for the whole browser.
    note = tmp_path / "note.html"
    note.write_text("<title>Note</title><p>Bread and milk</p>", encoding="utf-8")
    with_login = site.url("/home").replace("://", "://kim:tulip-55@")
    host_api.announce(site.port)
    assert "Bread and milk" in await named.call("browser_navigate", url=note.as_uri())
    for one in (plain, named):
        shown = await one.call("browser_navigate", url=with_login)
        assert "Welcome back" in shown and "tulip" not in shown
    await within(agent_toggle_plugin(named.agent, "sandbox"), "toggle")
    assert "only http and https" in await named.call(
        "browser_navigate", url=note.as_uri()
    )
    refused = await named.call("browser_navigate", url=with_login)
    assert "SandboxViolation" in refused and "tulip" not in refused
    assert "Welcome back" not in await named.call(
        "browser_navigate", url=site.url("/home")
    )
    assert standing(named) == "shared"
    refused = await plain.call("browser_navigate", url=site.url("/other"))
    assert "a creature in a sandbox works in this shared browser" in refused
    host_api.withdraw(site.port)
    assert "Other" in await plain.call("browser_navigate", url=site.url("/other"))

    # A creature whose sandbox starts to limit the network leaves the shared browser
    # by itself, and the others stay.
    plugins = named.agent.plugins
    plugins.get_plugin("sandbox").set_options({"network": "deny"})
    session = plugins.get_plugin("browser").session
    await wait_until(lambda: session.state != "ready", timeout=LIMIT_S, what="leaving")
    refused = await named.call("browser_navigate", url=site.url("/home"))
    assert "Welcome back" not in refused and "denied" in refused
    assert (standing(named), standing(plain)) == ("limited", "shared")
    assert "/other" in await plain.call("browser_tabs", action="list")

    # The browser can end at any time: closed by somebody, or by its own update.
    # Chromium itself writes a login of the last seconds only when it closes in order.
    kill_tree(pids[0])
    shared = plain.agent.plugins.get_plugin("browser").session
    await wait_until(lambda: shared.state != "ready", timeout=LIMIT_S, what="the end")
    assert "Site" in await plain.call("browser_navigate", url=site.url("/login"))

    await house.close()
    house = House(Terrarium(session_dir=sessions))
    plain = await house.move_in(tmp_path, "plain2")
    assert "Welcome back" in await plain.call("browser_navigate", url=site.url("/home"))

    # Forgetting the logins closes the browser and leaves nothing of them.
    assert (await house.ask("DELETE", "/logins"))["logins"]["used"] is False
    assert "Who is it" in await plain.call("browser_navigate", url=site.url("/home"))

    # The user signs in through KohakuTerrarium itself, and what is open stays open.
    service = LocalTerrariumService(house.engine)
    stream = await service.node_stream("attach.sign_in", {}, node=service.node_id)
    user = Watcher(stream)
    await stream.send({"type": "start"})
    await user.until(lambda now: now["running"], "the browser to sign in with")
    await user.do("go", url=site.url("/enter"))
    await user.until(lambda now: now["tabs"][0]["title"] == "Enter", "the form")
    await user.click(20)
    await user.do("type", text="tulip-55")
    await asyncio.sleep(2 * signed_in_to.LOOK_EVERY_S)
    assert (await house.ask("GET"))["logins"]["signed_in_to"] == []
    await user.do("key", keys="Enter")
    await user.until(lambda now: now["tabs"][0]["title"] == "Site", "signing in")
    assert (await house.ask("GET"))["logins"]["signing_in_here"] is True
    # Left at once, the settings still name the website, and nothing else of the login.
    await stream.aclose()
    logins = (await house.ask("GET"))["logins"]
    assert logins["signed_in_to"] == ["127.0.0.1"] and "tulip" not in str(logins)
    assert logins["signing_in_here"] is False
    assert "/home" in await plain.call("browser_tabs", action="list")
    assert "Welcome back" in await plain.call("browser_navigate", url=site.url("/home"))

    # Closed again: gone, except for who has it by hand.
    other = await house.move_in(tmp_path, "other")
    assert await has_browser(other)
    await house.ask("PUT", open=False)
    assert not await has_browser(other) and not await has_browser(plain)
    for on in (False, True):
        await within(agent_toggle_plugin(plain.agent, "browser"), "toggle")
        assert plain.agent.plugins.is_enabled("browser") is on
    assert await has_browser(plain)
    path = plain.agent.session_store.path
    await house.close()

    llm = StepLLM()
    engine = await Terrarium.resume(str(path), llm=llm, pwd=str(tmp_path))
    (handle,) = engine.list_creatures()
    house = House(engine)
    assert await has_browser(Creature(handle.agent, llm))
    await house.close()


async def test_no_creature_has_a_browser_where_there_can_be_none(tmp_path, monkeypatch):
    """As on a phone: also who names it is offered no tool that never works."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(PROGRAM, "can_be_here", lambda: False)
    operations.load()
    house = House(Terrarium(session_dir=str(tmp_path / "sessions")))
    await house.ask("PUT", open=True)
    plain = await house.move_in(tmp_path, "plain")
    always = "    options: {use: 'on'}\n"
    named = await house.move_in(tmp_path, "named", NAMED + always)
    for one in (plain, named):
        assert not await has_browser(one)
        assert standing(one) == "never" and "browser_navigate" in kept_from(one)
    await house.close()


async def test_the_login_of_the_window_replaces_an_older_one(
    site, tmp_path, monkeypatch
):
    """Creatures work as Ann until the browser closes; in the window the user signs in as Bo."""
    playwright = pytest.importorskip("playwright.async_api")
    for name, value in browsers_env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    program = PROGRAM.path_of(CHROMIUM)
    if program is None:
        pytest.skip("no Chromium for Playwright")
    site.html("/ann", "Hello", **{"Set-Cookie": "who=ann"})
    site.html("/bo", "Hello", **{"Set-Cookie": "who=bo; Max-Age=90000"})
    site.html("/tea", "Hello", **{"Set-Cookie": "tea=green"})
    kept = KeptBrowser(tmp_path / "kept", PlaywrightDriver())
    plan = LaunchPlan((), True, (), "", (800, 600))

    async def known(*paths: str) -> set[str]:
        """The cookies a creature has at the site after it went to ``paths``."""
        lease, _ = await kept.lease(plan, Nobody())
        page = await lease.new_page(LIMIT_S)
        for path in (*paths, "/home"):
            await page.goto(site.url(path), LIMIT_S)
        asked = {"expression": "document.cookie"}
        found = await page.devtools("Runtime.evaluate", asked)
        await lease.close_context()
        return set(found["result"]["value"].split("; "))

    assert await known("/ann", "/tea") == {"who=ann", "tea=green"}
    async with playwright.async_playwright() as window:
        browser = await window.chromium.launch_persistent_context(
            str(kept.folder.profile(CHROMIUM)), executable_path=str(program)
        )
        page = await browser.new_page()
        await page.goto(site.url("/bo"))
        await browser.close()
    assert await known() == {"who=bo", "tea=green"}
