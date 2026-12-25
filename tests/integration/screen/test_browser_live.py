"""Integration test for ``screen/`` with a browser: the user watches a creature's browser.

A real :class:`Terrarium` runs a creature with the ``browser`` plugin, and the user is
at the node stream behind the panel, as the web page is. The sites are a loopback
server, the browser a real Chromium; the LLM is the only seam.

Skips when Playwright or its Chromium is missing.
"""

import asyncio
import base64
import io

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routes.persistence import artifacts
from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.browser.site import FixtureSite, browsers_env
from tests.helpers.waiting import wait_until
from tests.integration.screen.test_browser import (
    LIMIT_S,
    Creature,
    StepLLM,
    ref_of,
    within,
)

pytestmark = [pytest.mark.xdist_group("browser"), pytest.mark.timeout(120)]

CONFIG = """\
name: surfer
system_prompt: You look things up.
controller:
  model: scripted
  tool_format: native
input:
  type: none
output:
  type: stdout
plugins:
  - name: browser
    options:
      allow_loopback: true
      idle_close_s: 1
      secrets:
        pw: {{env: KT_T_SITE_PW, origins: ["http://127.0.0.1:{port}"]}}
"""
SECRET = "site-secret-7731"
FORM = """<!doctype html><title>Sign in</title>
<style>* {{ margin: 0; box-sizing: border-box }} body > * {{ position: absolute; left: 0;
width: 300px; height: 50px }}</style><body style="background: rgb(250, 250, 250)">
<input id="name" aria-label="Name" style="top: 0">
<input id="pass" type="password" aria-label="Password" style="top: 100px">
<select id="kind" aria-label="Kind" style="top: 200px"
 onchange="document.body.style.background = 'rgb(0, 160, 0)'">
<option>Guest<option>Member</select>
<button style="top: 300px" onclick="this.textContent = confirm('Send it?') ? 'Sent' : 'Kept'"
>Send</button>
<button style="top: 400px" ondblclick="document.title = 'Twice'">Rename</button>
<a download="orders.csv" href="data:text/csv,1%2C2" style="top: 600px">Export</a>
<input id="papers" type="file" multiple aria-label="Papers" style="top: 500px"
 onchange="Promise.all([...this.files].map(async (one) => one.name + '=' + await one.text()))
 .then((all) => document.title = all.join(' '))">"""


class Watcher:
    """The user's page: the newest state, and the pictures that came."""

    def __init__(self, stream) -> None:
        self.stream = stream
        self.state: dict = {}
        self.pictures: list[Image.Image] = []

    async def until(self, holds, what: str):
        """Read on until ``holds(state)``; that state."""
        async with asyncio.timeout(LIMIT_S):
            while not (self.state and holds(self.state)):
                await self._read(what)
        return self.state

    async def picture(self, holds, what: str) -> Image.Image:
        """Read on until the newest picture looks as ``holds`` says; that picture."""
        async with asyncio.timeout(LIMIT_S):
            while not (self.pictures and holds(self.pictures[-1])):
                await self._read(what)
        return self.pictures[-1]

    async def refusal(self, what: str) -> str:
        """Read on until an input is refused; the words about it."""
        async with asyncio.timeout(LIMIT_S):
            while True:
                frame = await self._next(what)
                if "error" in frame:
                    self.state = frame
                    return frame["error"]
                await self._take(frame)

    async def _next(self, what: str) -> dict:
        frame = await anext(self.stream, None)
        assert frame is not None, f"the stream ended before {what}"
        return frame

    async def _read(self, what: str) -> None:
        await self._take(await self._next(what))

    async def _take(self, frame: dict) -> None:
        if frame["type"] == "state":
            assert "error" not in frame, frame["error"]
            self.state = frame
        elif frame["type"] == "frame":
            picture = Image.open(io.BytesIO(frame["jpeg"])).convert("RGB")
            self.pictures.append(picture)
            await self.stream.send({"type": "shown"})

    async def do(self, kind: str, **step) -> None:
        await self.stream.send({"type": "input", "step": {"do": kind, **step}})

    async def click(self, y: int) -> None:
        for kind in ("down", "up"):
            await self.do(kind, x=100, y=y, button="left")


def near(color, wanted) -> bool:
    return all(abs(one - other) < 12 for one, other in zip(color, wanted))


async def test_the_user_watches_a_browser_works_in_it_and_takes_it_over(
    tmp_path, monkeypatch
):
    """the user opens it before the creature did → goes to a site → fills in a form, with a
    password field and a list named beside the picture → a dialog → a double click → files
    from their device → a second tab → the creature is told and works on, its steps named without what it
    types → the user takes over in the middle, which ends the list → gives back → a list that
    waited while the user typed is not done → its turn ends while the user has the browser,
    and it wakes when they give it back → watched
    it stays open, unwatched it closes by itself."""
    pytest.importorskip("playwright.async_api")
    for name, value in {**browsers_env(), "KT_T_SITE_PW": SECRET}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    operations.load()
    site = FixtureSite()
    site.html("/form", FORM.replace("{{", "{").replace("}}", "}"))
    folder, work = tmp_path / "creature", tmp_path / "work"
    folder.mkdir()
    work.mkdir()
    (folder / "config.yaml").write_text(CONFIG.format(port=site.port))
    llm = StepLLM()
    engine = Terrarium(session_dir=tmp_path / "sessions")
    web = FastAPI()
    web.include_router(artifacts.router, prefix="/api/sessions")
    service = LocalTerrariumService(engine)
    web.dependency_overrides[get_service_factory] = lambda: lambda: service
    web.dependency_overrides[get_session_folders] = lambda: SessionFolders(
        tmp_path / "sessions"
    )
    host = await engine.add_creature(str(folder), llm=llm, pwd=str(work))
    creature = Creature(host.agent, llm)
    session = host.agent.plugins.get_plugin("browser").session

    def kept() -> dict:
        """What the conversation has of the screen from the turn that ended last."""
        events = host.agent.session_store.get_events(host.name)
        return [one for one in events if one["type"] == "activity:screen_kept"][-1]

    try:
        assert host.get_status()["screens"] == ["browser"]
        try:
            await within(session.viewer(), "the first start")
        except BrowserUnavailableError as exc:
            pytest.skip(f"no Chromium for Playwright: {exc}")
        await session.close_browser()

        # The browser opens for the user, who asks for pictures of the size of the panel.
        stream = await LocalTerrariumService(engine).node_stream(
            "attach.screen",
            {"creature_id": host.creature_id, "place": "browser"},
            creature=host.creature_id,
        )
        assert stream.setup == {"place": "browser", "places": ["browser"]}
        user = Watcher(stream)
        await user.until(lambda now: not now["running"], "it was closed")
        await stream.send({"type": "view", "fit": [640, 400]})
        await stream.send({"type": "start"})
        await user.until(lambda now: now["running"], "it runs")
        await user.do("go", url=site.url("/form"))
        await user.until(lambda now: now["tabs"][0]["title"] == "Sign in", "the site")
        shown = await user.picture(
            lambda one: near(one.getpixel((400, 300)), [250] * 3), "it"
        )
        assert shown.size == (640, 400)

        # Fields that need more than the picture are named.
        await user.click(20)
        await user.do("type", text="Grace")
        assert (await user.until(lambda now: now["in_passing"], "use"))["field"] is None
        await user.click(120)
        await user.until(lambda now: now["field"] == {"kind": "password"}, "a password")
        await user.click(220)
        now = await user.until(
            lambda now: (now["field"] or {}).get("kind") == "select", "a list"
        )
        assert now["field"]["choices"] == ["Guest", "Member"]
        await user.do("choose", index=1)
        await user.picture(
            lambda one: near(one.getpixel((400, 300)), (0, 160, 0)), "green"
        )

        # A dialog of the page stands beside the picture until it is answered.
        await user.click(320)
        now = await user.until(lambda now: now["dialog"], "a dialog")
        assert now["dialog"]["message"] == "Send it?"
        await user.do("answer", accept=True)
        await user.until(lambda now: not now["dialog"], "the answer")
        for _ in range(2):
            await user.click(420)
        await user.until(
            lambda now: now["tabs"][0]["title"] == "Twice", "a double click"
        )
        # The page asks for files; the user takes none, then two from their own device.
        await user.click(520)
        await user.until(lambda now: now["files"] == {"multiple": True}, "a question")
        await user.do("files", sizes=[])
        await user.until(lambda now: now["files"] is None, "no file")
        await user.click(520)
        await user.until(lambda now: now["files"], "the question again")
        # A piece that got lost: the page still waits, and gets nothing cut short.
        await user.do("file", file=0, at=0, name="a.txt", data="")
        await user.do("files", sizes=[7])
        said = await user.refusal("a file cut short")
        assert "did not arrive whole" in said and user.state["files"]
        pieces = [
            (0, 0, "a.txt", b"one "),
            (0, 4, "a.txt", b"two"),
            (1, 0, "b.txt", b""),
        ]
        for file, at, name, data in pieces:
            piece = base64.b64encode(data).decode()
            await user.do("file", file=file, at=at, name=name, data=piece)
        await user.do("files", sizes=[7, 0])
        now = await user.until(
            lambda now: now["tabs"][0]["title"] == "a.txt=one two b.txt=", "the files"
        )
        assert now["files"] is None
        await user.click(520)
        await user.until(lambda now: now["files"], "asking once more")
        await user.do("files", sizes=[])
        await user.until(lambda now: now["files"] is None, "no other file")
        for _ in range(2):
            await user.click(420)
        await user.until(lambda now: now["tabs"][0]["title"] == "Twice", "its name")
        await user.do("new_tab")
        now = await user.until(lambda now: len(now["tabs"]) == 2, "a second tab")
        assert now["tab"] == "t3" and now["tabs"][0]["id"] == "t2"
        await user.do("close_tab", id="t3")
        await user.until(lambda now: now["tab"] == "t2", "the first tab again")
        await user.click(420)
        # A download says where it went; it is no other place than for the creature.
        assert user.state["saved"] is None
        await user.click(620)
        saved = (await user.until(lambda now: now["saved"], "a download"))["saved"]
        assert saved["name"] == "orders.csv"
        file = work / "browser-downloads" / "orders.csv"
        assert saved["path"] == str(file) and file.read_text() == "1,2"

        # The creature gets the page as the user left it, and hears of that.
        await stream.send({"type": "give_back"})
        page = await creature.call("browser_snapshot")
        assert "The user has worked in this browser" in page
        assert 'button "Sent"' in page and "Grace" in page
        card = kept()
        assert card["job_id"] and card["screen"]["private"] is False
        assert card["screen"]["title"] == "Twice"
        assert card["screen"]["url"] == site.url("/form")
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(web), base_url="http://kt"
        ) as page_of_user:
            answer = await page_of_user.get(card["screen"]["picture"])
        assert Image.open(io.BytesIO(answer.content)).size == (960, 600)
        name, secret = ref_of(page, "textbox", "Name"), ref_of(
            page, "textbox", "Password"
        )

        # Its steps are named, without what it types; taking over ends the list.
        actions = [
            {"kind": "type", "ref": name, "text": "Hopper"},
            {"kind": "type", "ref": secret, "secret": "pw"},
            {"kind": "wait", "seconds": 2},
            {"kind": "click", "ref": ref_of(page, "button", "Rename")},
        ]
        working = asyncio.create_task(creature.call("browser_act", actions=actions))
        now = await user.until(
            lambda now: (now["step"] or {}).get("kind") == "wait", "a wait"
        )
        assert now["doing"] and now["past"][-2:] == [
            {"kind": "type", "target": "Name", "length": 6},
            {"kind": "type", "target": "Password"},
        ]
        assert "Hopper" not in str(now) and SECRET not in str(now)
        await stream.send({"type": "take"})
        await user.until(lambda now: now["holder"] == "user", "taking over")
        ended = await within(working, "the list ends")
        assert "not started: the user took over the browser" in ended
        # The password field has the keyboard: words only.
        assert (kept()["screen"]["private"], kept()["screen"]["picture"]) == (True, "")
        await user.click(20)
        await user.do("type", text=SECRET)
        await user.click(420)
        looking = asyncio.create_task(creature.call("browser_snapshot"))
        await user.until(lambda now: now["waiting"], "the next call waits")
        await stream.send({"type": "give_back"})
        assert 'button "Rename"' in await within(looking, "it goes on")
        # No field has the keyboard, but a secret can be read on the page.
        assert (kept()["screen"]["private"], kept()["screen"]["picture"]) == (True, "")

        # A list written before the user worked is for another page: one that waited,
        await stream.send({"type": "take"})
        await user.until(lambda now: now["holder"] == "user", "taking over again")
        typing = {"kind": "type", "ref": name, "text": "Lovelace"}
        late = asyncio.create_task(creature.call("browser_act", actions=[typing]))
        await user.until(lambda now: now["waiting"], "the list waits")
        await user.click(20)
        await user.do("type", text="Mary ")
        await stream.send({"type": "give_back"})
        told = await within(late, "the list ends undone")
        assert "Actions: 0 of 1 done" in told
        assert "nothing was done, go on from the page" in told and "Mary " in told
        # and one that came when they were done,
        await stream.send({"type": "take"})
        await user.click(20)
        await user.do("type", text="Ann ")
        await stream.send({"type": "give_back"})
        await user.until(lambda now: now["holder"] == "creature", "giving back")
        # also behind a call of the same answer that already showed the page.
        shown, told = await creature.together(
            ("browser_snapshot", {}), ("browser_act", {"actions": [typing]})
        )
        assert "Ann " in shown and "Actions: 0 of 1 done" in told
        # Scrolling alone changes nothing.
        await user.do("scroll", x=100, y=100, dx=0, dy=1)
        await user.until(lambda now: now["holder"] == "user", "scrolling")
        told = await creature.call("browser_act", actions=[typing])
        assert "Actions: 1 of 1 done" in told

        # A creature whose turn ended while the user had the browser wakes for it.
        waits = [{"kind": "wait", "seconds": 1}] * 2
        working = asyncio.create_task(creature.call("browser_act", actions=waits))
        await user.until(
            lambda now: (now["step"] or {}).get("kind") == "wait", "it works"
        )
        await stream.send({"type": "take"})
        await within(working, "its turn ends")
        seen = len(llm.call_log)
        await user.click(20)
        await user.do("type", text="Eve ")
        await stream.send({"type": "give_back"})
        await wait_until(
            lambda: len(llm.call_log) > seen, timeout=LIMIT_S, what="waking"
        )
        news = str(llm.call_log[seen][-1]["content"])
        assert "127.0.0.1" in news and "clicked and typed" in news

        # Watched it stays open; once nobody looks, it closes by itself.
        await asyncio.sleep(1.5)
        assert session.running
        await stream.aclose()
        async with asyncio.timeout(LIMIT_S):
            while session.running:
                await asyncio.sleep(0.05)
    finally:
        await engine.shutdown()
        site.close()
