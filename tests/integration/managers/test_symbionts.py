"""Integration: an agent outside KT manages the whole KT through ``kt-link``.

The server, the engine, the sessions and the client are the real ones; the client runs
as the separate process an agent's shell tool would start. The models are scripted.
"""

import asyncio
import base64
import json
import re
from pathlib import Path

import httpx
import pytest
import uvicorn
from websockets.asyncio.client import connect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.link import link_cli
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.ending import REQUESTS_SECONDS
from kohakuterrarium.hosting.running_server import RunningServer
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.manage.rooms import manager_id
from kohakuterrarium.studio.manage.unattended import started_by
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import close_session_index

from tests.helpers.managers.gem_life import MONDAY, new_life
from tests.helpers.system.login_starts import use_system
from tests.helpers.sessions.old_sessions import start_in_old_format
from tests.helpers.managers.outside_agent import CLIENT, Machine
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(240)


LAB_TOKEN = "lab-Zebra4711"
# News comes a second after what it is about.
NO_NEWS_S = "2"


class _Server:
    """A KT server over the engine of a ``Life``; it can be started again."""

    def __init__(self, life) -> None:
        self.life = life
        self.port = 0

    async def start(self) -> None:
        await self.life.begin()
        set_service(self.life.service)
        config = uvicorn.Config(
            app := create_app(),
            host="127.0.0.1",
            port=self.port,
            log_level="critical",
            timeout_graceful_shutdown=REQUESTS_SECONDS,
        )
        # How ``kt serve`` was started, which only the server knows.
        home, options = self.life.folder / "home", ["--port", "9000"]
        app.state.at_login = RunningServer(home, options, LAB_TOKEN)
        self._server = uvicorn.Server(config)
        self._serving = asyncio.create_task(self._server.serve())
        await wait_until(lambda: self._server.started)
        self.port = self._server.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"

    async def stop(self) -> None:
        self._server.should_exit = True
        # The app shuts the engine down that it was given.
        await self._serving
        await self.life.host.stop()
        set_service(None)


async def _is_given_files(agent: Machine, url: str, symbiont: str, page) -> None:
    """The user gives it a picture, and a file too large for a message; it opens both, and
    changes its copy of the picture while the page still shows what was given."""
    picture, film = b"\x89PNG\r\n\x1a\nred", bytes(range(256)) * 9
    source = f"data:image/png;base64,{base64.b64encode(picture).decode()}"
    pasted = {"type": "image_url", "image_url": {"url": source}}
    pasted["meta"] = {"source_name": "pasted.png"}
    async with httpx.AsyncClient(base_url=f"{url}/api/symbionts/{symbiont}") as http:
        brought = await http.post(
            "/files", params={"name": "../film.bin"}, content=film
        )
        place = brought.json()["place"]
        large = {"type": "file", "file": {"name": "film.bin", "path": place}}
        await page("POST", f"/{symbiont}/messages", files=[pasted, large])
        said = (await agent.run("wait", "--for", "30"))[1]
        places = re.findall(r"^    Path: (.*)$", said, re.MULTILINE)
        assert "Attached picture: pasted.png" in said
        assert [Path(one).read_bytes() for one in places] == [picture, film]
        [ids] = re.findall(r" get ([\d. ]+)$", said, re.MULTILINE)
        code, copied = await agent.run("get", *ids.split())
        assert code == 0, copied
        copies = [Path(one).read_bytes() for one in copied.splitlines()]
        assert copies == [picture, film]

        Path(places[0]).write_bytes(b"changed")
        entry, *_ = (await page("GET", f"/{symbiont}/timeline"))["entries"]
        shown = [(await http.get(f"{url}{one['url']}")) for one in entry["files"]]
        assert [answer.content for answer in shown] == [picture, film]

        # A message cannot name any other file of this computer.
        for other in (str(agent.folder / "secret"), f"{place}/../../../../lock"):
            refused = {"type": "file", "file": {"name": "x", "path": other}}
            answer = await http.post("/messages", json={"files": [refused]})
            assert answer.status_code == 400, answer.text


class TestSymbionts:
    async def test_an_outside_agent_manages_kt(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        # The restart brings the sessions back in a new format, in new files.
        start_in_old_format(monkeypatch)
        life, _minds = new_life(tmp_path, monkeypatch, MONDAY)
        helper = str(tmp_path / "helper")
        system = use_system(monkeypatch, "darwin")
        server = _Server(life)
        await server.start()

        async def user(*words: str) -> str:
            """What the user types: ``kt link ... --kt``."""
            args = ["link", *words, "--kt", "--url", server.url]
            await asyncio.to_thread(link_cli, build_parser().parse_args(args))
            said = capsys.readouterr()
            return said.out + said.err

        async def page(method: str, path: str = "", **body):
            """What the page of the user asks the server."""
            url = f"{server.url}/api/symbionts{path}"
            async with httpx.AsyncClient(timeout=30) as http:
                answer = await http.request(method, url, json=body or None)
            assert answer.status_code == 200, answer.text
            return answer.json()

        agent = Machine(tmp_path / "agent")
        agent.is_claude("talk")

        async def kt_link(*words: str) -> str:
            code, said = await agent.run(*words)
            assert code == 0, said
            return said

        try:
            # The user invites it, with no session open.
            text = await user("invite")
            [line] = re.findall(r"^  kt-link (join .*)$", text, re.MULTILINE)
            said = await kt_link(*line.split(), "--name", "Ruby")
            assert said.startswith("You are Ruby and manage the whole KT.")
            assert "Ruby  manages the whole KT  not listening since " in await user(
                "list"
            )
            assert "No session is running." in await kt_link("who")
            (row,) = (await page("GET"))["symbionts"]
            assert row["here"] and not row["left"]

            # The hook that joining set up reads what the user writes to it.
            await page("POST", f"/{row['id']}/messages", text="are you there?")
            (row,) = (await page("GET"))["symbionts"]
            assert row["unheard"] and not row["waiting"]
            hook = await agent.hook("Stop", "talk")
            _, heard = await asyncio.wait_for(hook.communicate(), 60)
            assert hook.returncode == 2 and "are you there?" in heard.decode()
            (row,) = (await page("GET"))["symbionts"]
            assert (row["unheard"], row["works"]) == (None, True)

            # It starts a session, which nobody is asked about, and hears its end.
            said = await kt_link("spawn", helper, "do the work", "--name", "Work")
            work = said.split()[0]
            assert '"Work" started with Work' in said
            said = await kt_link("wait", "--for", "30")
            assert f"{work}/Work -> you: has finished its turn" in said
            assert "Work finished: 42." in said
            [worker] = life.engine.list_creatures()
            mark = started_by(life.engine._session_stores[worker.graph_id])
            assert (mark["kind"], mark["id"]) == ("symbiont", row["id"])
            assert not worker.agent.plugins.is_enabled("permgate")
            async with httpx.AsyncClient(timeout=30) as http:
                (shown,) = (await http.get(f"{server.url}/api/sessions/open")).json()
            assert shown["started_by"] == "Ruby"
            assert "do the work" in await kt_link("read", work, "--last", "1")

            # An answer it asked for comes once, not again as news.
            assert await kt_link("ask", work, "how much?") == "Work finished: 42.\n"
            assert await kt_link("wait", "--for", NO_NEWS_S) == "No new messages.\n"

            # A session of the user: silent, until it writes there itself.
            mine = await life.creature("helper", "Mine")
            here = life.file_of(mine)
            await mine.agent.run("hello")
            assert await kt_link("wait", "--for", NO_NEWS_S) == "No new messages.\n"
            assert f"ready, its last turn is done\n    in commands: {here}\n" in (
                await kt_link("who")
            )

            # The user is asked there. That wakes it not, and it may answer.
            for answer in ("allow", "deny"):
                await kt_link("send", f"{here}/Mine", "change the file")
                await wait_until(
                    lambda: (mine.turn_status() or {}).get("state") == "waiting"
                )
                assert await kt_link("wait", "--for", NO_NEWS_S) == "No new messages.\n"
                waiting = await kt_link("call", "kt_look", '{"at": "waiting"}')
                assert f"{here}/Mine waits for approval of write" in waiting
                assert "colour.txt" in waiting
                asks = await kt_link("call", "kt_look", '{"at": "settings/approvals"}')
                assert f"[Mine](/?open=session/{mine.graph_id}) for write" in asks
                code, said = await agent.run("send", _approval(mine), "yes")
                assert code == 1 and "for the user to give" not in said
                said = await kt_link(answer, here)
                assert f"write of {here}/Mine is" in said
                said = await kt_link("wait", "--for", "30")
                assert "has finished its turn" in said
            # A question of the creature itself is news, and may be answered.
            await kt_link("send", f"{here}/Mine", "ask first")
            said = await kt_link("wait", "--json", "--for", "30")
            news = json.loads(said.splitlines()[-1])
            assert news["text"].endswith("Blue or red?")
            question = re.findall(r"asks (\S+):", news["text"])[0]
            await kt_link("send", question, "Blue")
            assert "has finished its turn" in await kt_link("wait", "--for", "30")
            # The conversation keeps who answered in the user's place.
            events = life.engine._session_stores[mine.graph_id].get_events("Mine")
            closed = [e for e in events if e["type"] == "widget_close"]
            assert [e.get("by") for e in closed] == ["Ruby", "Ruby", "Ruby"]

            # It changes the graph and keeps a list.
            change = {"action": "add_creature", "at": here}
            change["args"] = {"with": helper, "name": "second"}
            await kt_link("call", "kt_change", json.dumps(change))
            running = await kt_link("who")
            assert '"Mine" in ' in running and "second idle" in running
            assert f"in commands: {here}\n" in running
            said = await kt_link("read", "--last", "1")
            assert f"Ruby -> {here}: second has joined {here}." in said

            # The user calls it into the room of that team, and it answers there.
            await life.service.add_channel(mine.graph_id, "team")
            sessions, room = f"{server.url}/api/sessions", (mine.graph_id, "team")

            async def called() -> list[str]:
                async with httpx.AsyncClient(timeout=30) as http:
                    rooms = (await http.get(f"{sessions}/rooms")).json()
                state = rooms[room[0]][room[1]]
                assert [one["name"] for one in state["callable"]] == ["Ruby"]
                return [one["state"] for one in state["called"]]

            async with httpx.AsyncClient(timeout=30) as http:
                url = f"{sessions}/topology/{room[0]}/channels/{room[1]}/send"
                sent = await http.post(url, json={"content": "@Ruby is it done?"})
            assert sent.status_code == 200, sent.text
            assert await called() == ["waits"]
            said = await kt_link("wait", "--for", "30")
            assert f'"{here}/#team"' in said and "@Ruby is it done?" in said
            assert await called() == ["works"]
            await kt_link("send", f"{here}/#team", "It is done.")
            assert await called() == []
            rows = await life.service.channel_history(*room)
            assert rows[-1]["sender_id"] == manager_id("symbionts", row["id"])
            await kt_link("call", "kt_work", json.dumps({"what": "x", "session": here}))
            (item,) = await page("GET", f"/{row['id']}/work")
            assert (item["id"], item["session"]) == ("g1", here)
            # Its line again: it hears what it had taken on.
            said = await kt_link(*line.split())
            assert "You were here before" in said and "g1 [" in said

            # The user asked it for a dark page and a key: the first it does, for every
            # browser of the user, the second is theirs.
            assert "look: " in await kt_link("call", "kt_look", '{"at": "settings"}')
            # Several places in one call are all told; a list may have lost its quotes.
            said = await kt_link("call", "kt_look", "at=machines", "at=packages")
            assert "This computer: KT" in said and "Installed packages" in said, said
            options = ("values.name=permgate", "values.options.allowlist=[write,edit]")
            said = await kt_link("call", "kt_set", "setting=modules", *options)
            assert "allowlist: none → write, edit" in said, said
            await kt_link(
                "call",
                "kt_set",
                "setting=modules",
                options[0],
                "values.options.allowlist=[]",
            )
            # The server is this process, and says that it made the file of the updates.
            capsys.readouterr()
            change = {"setting": "look", "values": {"theme": "dark"}}
            said = await kt_link("call", "kt_set", json.dumps(change))
            assert "theme: system → dark" in said and "Back: kt_set(" in said
            async with httpx.AsyncClient(timeout=30) as http:
                prefs = (await http.get(f"{server.url}/api/settings/ui-prefs")).json()
            assert prefs["values"]["theme"] == "dark"
            assert list(prefs["values"]["kt.everywhere"]) == ["theme"]
            said = await kt_link("call", "kt_set", '{"setting": "keys", "values": {}}')
            assert "(/?open=settings/providers/keys)" in said

            # KT itself starts at login from now on, as this server was started.
            change = {"setting": "at-login", "values": {"start_at_login": "on"}}
            said = await kt_link("call", "kt_set", json.dumps(change))
            assert "start_at_login: off → on" in said
            start = ServerStart(life.folder / "home")
            assert system.names(start.PREFIX) == [start.name]
            assert start.options() == ["--port", "9000"]
            assert start.order()["env"]["KT_LAB_TOKEN"] == LAB_TOKEN
            said += await kt_link("call", "kt_look", '{"at": "settings/at-login"}')
            assert LAB_TOKEN not in said
            async with httpx.AsyncClient(timeout=30) as http:
                now = (await http.get(f"{server.url}/api/app/at-login")).json()
            assert now["on"] and now["can_switch"]
            entries = (await page("GET", f"/{row['id']}/timeline"))["entries"]
            assert [e["text"] for e in entries if e.get("do") == "set"] == [
                "start_at_login: off → on",
                "theme: system → dark",
                "permgate allowlist: write, edit → none",
                "permgate allowlist: none → write, edit",
            ]

            # Asked how to do that, it shows the way: with no page open by a link.
            steps = [
                "steps.1.control=key.edit:openrouter",
                "steps.1.text=Press here",
                "steps.2.control=key.field:openrouter",
                "steps.2.text=Put the key in here",
            ]
            said = await kt_link("call", "kt_point", *steps)
            [link] = re.findall(r"open=settings/providers&point=([\w-]+)", said)
            at_page = ("call", "kt_look", "at=page")
            assert "It has not been opened." in await kt_link(*at_page)
            pointed = "Ruby -> the page of the user: Press here"
            assert pointed in await kt_link("read", "--last", "3")
            guide = ("call", "kt_look", "at=guide/models-and-keys")
            assert "kt_point" not in await kt_link(*guide)
            socket = server.url.replace("http", "ws")
            async with connect(f"{socket}/ws/page") as tab:

                async def says(**frame) -> None:
                    await tab.send(json.dumps(frame))

                async def hears() -> dict:
                    return json.loads(await asyncio.wait_for(tab.recv(), 30))

                await says(type="take", guide=link)
                taken = await hears()
                assert [step["done"] for step in taken["steps"]] == ["click", "filled"]
                await says(type="here", place="history", layout="phone", visible=True)
                await says(type="guide", guide=link, at=1, ended="")

                reading = asyncio.create_task(kt_link(*guide))
                words = {"provider.name": "名稱", "library.search": 'Find\n"it"'}
                await says(
                    type="answer", ask=(await hears())["ask"], controls=[], words=words
                )
                shown = await reading
                assert "The user has KT open now" in shown
                assert '- provider.name (filled) "名稱": ' in shown

                # Then in the page that is open now, which says what is in view.
                looking = asyncio.create_task(kt_link(*at_page))
                asked = await hears()
                assert asked["type"] == "look"
                names = ["library.search", "no.such"]
                await says(type="answer", ask=asked["ask"], controls=names, words=words)
                said = await looking
                assert "looks at KT on a phone" in said and "at history." in said
                assert "library.search \"Find 'it'\"\n" in said
                assert "is at step 2 of 2: Put the key in here" in said
                assert "- history.more: (click)" in said, "the part they look at"
                assert "ways: way.open:, " in said and "- way.open:" not in said
                looking = asyncio.create_task(
                    kt_link(*at_page, "search=tunnel address")
                )
                await says(type="answer", ask=(await hears())["ask"], controls=[])
                assert "- way." in await looking
                showing = asyncio.create_task(kt_link("call", "kt_point", *steps[2:]))
                shown = await hears()
                assert [step["text"] for step in shown["steps"]] == [
                    "Put the key in here"
                ]
                await says(type="answer", ask=shown["ask"], shown=True)
                assert "It is shown now" in await showing
                await says(type="guide", guide=shown["guide"], at=0, ended="done")
                keys = "[keys](/?open=settings/providers/keys)"
                said = await kt_link("send", "user", f"Set it at {keys}.")
                assert "kt_point frames the very control" in said
                assert "key.edit:, " in said and "mcp." not in said
                # The user goes from a session to its page and writes about "it".
                await says(type="here", place=f"session/{mine.graph_id}", visible=True)
                await says(type="here", place="symbionts", visible=True)
                await says(type="here", place="", layout="computer", visible=False)
                looking = asyncio.create_task(kt_link(*at_page))
                await says(type="answer", ask=(await hears())["ask"], controls=[])
                said = await looking
                assert "behind something else" in said
                assert "The user went through all of it." in said
                await page("POST", f"/{row['id']}/messages", text="is it expensive?")
                said = await kt_link("wait", "--for", "0")
                assert "is it expensive?" in said and f"in commands: {here}" in said
                assert 'at the session "Mine" last' in said and "second idle" in said
                entry, *_ = (await page("GET", f"/{row['id']}/timeline"))["entries"]
                assert entry["text"] == "is it expensive?"
            code, said = await agent.run(
                "call", "kt_point", "steps.1.control=key.edit", "steps.1.text=x"
            )
            assert code == 1 and "key.edit: needs a name behind it" in said

            # The user writes to it, and a creature by its name; it answers the user.
            waiting = asyncio.create_task(kt_link("wait"))
            await _is_waiting(page)
            await page("POST", f"/{row['id']}/messages", text="how is it going?")
            said = await waiting
            assert "user -> you: how is it going?" in said
            assert 'kt_look "at=guide"' in said
            await _is_given_files(agent, server.url, row["id"], page)
            waiting = asyncio.create_task(kt_link("wait", "--only", work))
            worker.agent.post_event(create_user_input_event("call the gem"))
            assert f"{work}/Work -> you: please help me" in await waiting
            async with connect(f"{socket}/ws/changes") as feed:
                # An open page hears of it, and asks for neither list meanwhile.
                both = {"symbionts", f"symbiont:{row['id']}"}
                await feed.send(json.dumps({"watch": sorted(both)}))
                while set(json.loads(await feed.recv()).get("kinds", ())) != both:
                    continue
                await kt_link("send", "user", "it goes well")
                while both:
                    told = json.loads(await asyncio.wait_for(feed.recv(), 30))
                    both -= set(told.get("kinds", ()))
            assert (await page("GET"))["symbionts"][0]["unread"] == 1
            entries = (await page("GET", f"/{row['id']}/timeline"))["entries"]
            told = next(e for e in entries if e["kind"] == "told")
            assert told["text"] == "it goes well"
            did = {e["do"] for e in entries if e["kind"] == "did"}
            wanted = {"started", "asked", "wrote", "allowed", "denied", "answered"}
            assert wanted | {"add_creature", "noted"} <= did
            joined = next(e for e in entries if e.get("do") == "add_creature")
            assert (joined["name"], joined["title"]) == ("second", "Mine")
            shown = await page("POST", f"/{row['id']}/read", seq=told["seq"])
            assert shown["unread"] == 0

            # It hands in work: the user looks at a copy, says what to change, says yes.
            async def answers(action: str, **values) -> None:
                (asked,) = (await page("GET"))["symbionts"][0]["questions"]
                path = f"/{row['id']}/questions/{asked['id']}"
                await page("POST", path, action=action, values=values)

            diff = agent.folder / "fix.diff"
            diff.write_text("+ one\n")
            fix = ("ask", "user", "The fix is ready", "--show", "fix.diff")
            merged = "git merge login-fix"
            code, said = await agent.run(*fix, "--yes", "I merge it")
            assert code == 1 and "`--then` lists no command" in said
            said = await kt_link(*fix, "--yes", "I merge it", "--then", merged)
            fix_id = re.search(r"q_[0-9a-f]{6}", said)[0]
            diff.write_text("+ two\n")
            (asked,) = (await page("GET"))["symbionts"][0]["questions"]
            (shown,) = asked["spec"]["show"]
            async with httpx.AsyncClient(timeout=30) as http:
                copy = await http.get(server.url + shown["url"])
                wrong = shown["url"].rsplit("/", 1)[0] + "/..%2f..%2f..%2fsymbiont.json"
                assert (await http.get(server.url + wrong)).status_code >= 400
            assert copy.content.split() == [b"+", b"one"]
            assert [one["shown"] for one in asked["spec"]["then"]] == [merged]
            remark = {"place": "fix.diff:1", "text": "say why"}
            await answers("submit", remarks=[remark])
            said = await kt_link("wait", "--for", "30")
            assert f'[answer to {fix_id} "The fix is ready"]' in said
            assert "- fix.diff:1: say why" in said
            waiting = asyncio.create_task(
                kt_link(
                    *("ask", "user", "--id", fix_id, "--show", "fix.diff"),
                    *("--then", merged, "--for", "30"),
                )
            )
            await _is_waiting(page)
            await answers("yes")
            told, answer = (await waiting).splitlines()
            assert fix_id in told
            head, _, orders = answer.partition("] yes. ")
            assert head == f'[answer to {fix_id} "The fix is ready"'
            assert "run the commands you listed" in orders

            # The user answers another one in words, which ends it; one more stays open.
            choice = ("--option", "Red: warm", "--option", "Blue")
            await kt_link("ask", "user", "Which colour?", *choice)
            await page("POST", f"/{row['id']}/messages", text="blue, please")
            said = await kt_link("wait", "--for", "30")
            [close] = re.findall(r'kt-link (ask user --id \S+ --close) "', said)
            await kt_link(*close.split(), "blue")
            await kt_link("ask", "user", "Shall I go on?")
            await answers("submit", text="yes, but slowly")
            assert "yes, but slowly" in await kt_link("wait", "--for", "30")
            await kt_link("ask", "user", "And then?")
            missing = ("--show", "no.such", "--yes", "I send it")
            code, said = await agent.run("ask", "user", "x", *missing)
            assert code == 1 and "no.such" in said

            # KT restarts while it waits: it goes on waiting, and nothing is lost.
            await kt_link("wait", "--for", NO_NEWS_S)
            waiting = asyncio.create_task(kt_link("wait"))
            await _is_waiting(page)
            await server.stop()
            await server.start()
            await _is_waiting(page)
            await page("POST", f"/{row['id']}/messages", text="still there?")
            said = await waiting
            assert said.count("->") == 1 and "still there?" in said
            assert "how is it going?" in await kt_link("read", "--last", "60")
            await answers("no")
            assert '"And then?"] no, or not now' in await kt_link("wait", "--for", "30")
            said = await kt_link("ask", "user", "Never answered?")
            again = re.search(r"q_[0-9a-f]{6}", said)[0]
            await kt_link("ask", "user", "Still not?", "--id", again)

            # The user goes on with the session its list names: it still hears from it.
            await resume_session(life.service, tmp_path / f"sessions/{here}.kohakutr")
            [mine] = [c for c in life.engine.list_creatures() if c.name == "Mine"]
            store = life.engine._session_stores[mine.graph_id]
            assert store.path.endswith(f"{here}.kohakutr-v{FORMAT_VERSION}")
            waiting = asyncio.create_task(kt_link("wait", "--only", here))
            await _is_waiting(page)
            await mine.agent.run("hello")
            assert f"{here}/Mine -> you: has finished its turn" in await waiting

            # The user ends it: the key opens nothing, the record stays until deleted.
            stand_in = await agent.start(CLIENT, "wait")
            await _is_waiting(page)
            assert (await user("remove", "Ruby")).endswith("Ruby is removed.\n")
            out, _ = await asyncio.wait_for(stand_in.communicate(), 60)
            assert stand_in.returncode == 1
            assert b"you need a new invitation" in out
            assert (await user("list")).endswith("Nobody was invited.\n")
            (row,) = (await page("GET"))["symbionts"]
            assert row["left"] and not row["here"] and row["questions"] == []
            entries = (await page("GET", f"/{row['id']}/timeline"))["entries"]
            ended = [e["reason"] for e in entries if e["kind"] == "closed"]
            assert ended == ["cancelled", "replaced", "settled"]
            await page("DELETE", f"/{row['id']}/record")
            assert (await page("GET"))["symbionts"] == []
        finally:
            await server.stop()
            close_session_index()


def _approval(creature) -> str:
    return creature.turn_status()["ask"]["id"]


async def _is_waiting(page) -> None:
    for _ in range(300):
        if any(one["waiting"] for one in (await page("GET"))["symbionts"]):
            return
        await asyncio.sleep(0.1)
    raise AssertionError("it does not wait")
