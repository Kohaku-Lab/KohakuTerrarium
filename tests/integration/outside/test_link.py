"""Integration: an agent outside KT takes part in a session through ``kt-link``.

The server, the engine and the client are the real ones; the client runs as the
separate process an agent's shell tool would start. Only the models are scripted.
"""

import asyncio
import base64
import json
import os
import re
import shlex
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest
import uvicorn
from websockets.asyncio.client import connect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.link import link_cli
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.guest import given as guest_files
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.managers.outside_agent import CLIENT, Machine
from tests.helpers.waiting import wait_until

_HELPERS = Path(__file__).parents[2] / "helpers" / "managers"
STAND_IN = str(_HELPERS / "stand_in_guest.py")
FAR_COMPUTER = str(_HELPERS / "far_computer.py")


def _config(name: str, folder: Path) -> AgentConfig:
    return AgentConfig(
        name=name,
        model="scripted",
        system_prompt="x",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        include_hints_in_prompt=False,
    )


def _script(creature, *answers: str) -> ScriptedLLM:
    llm = ScriptedLLM(list(answers))
    creature.agent.llm = creature.agent.controller.llm = llm
    return llm


async def _woken_by_its_hook(agent: Machine, presence, say) -> None:
    """It ends its turns and never waits by itself; KT says each time whether it hears."""

    async def ends(hook) -> tuple[int, str]:
        _, said = await asyncio.wait_for(hook.communicate(), 60)
        return hook.returncode, said.decode("utf-8")

    async def until(**facts) -> None:
        await wait_until(
            lambda: facts.items() <= presence().items(), timeout=20, what=str(facts)
        )

    # Another conversation in the same folder is left alone.
    assert await ends(await agent.hook("Stop", "talk-2")) == (0, "")

    hook = await agent.hook("Stop", "talk-1")
    await until(waiting=True)
    await say(json={"message": "柿子 first"})
    code, said = await ends(hook)
    assert code == 2 and "柿子 first" in said and "__main__.py send user" in said
    await until(waiting=False, works=True, unheard=None)

    # What was written meanwhile comes as soon as its turn is over, and only once.
    await say(json={"message": "second"})
    assert presence()["unheard"]
    code, said = await ends(await agent.hook("Stop", "talk-1"))
    assert code == 2 and "second" in said and "first" not in said
    await until(unheard=None)

    # Closed: at once nobody says that it listens, and what is written is not read.
    hook = await agent.hook("Stop", "talk-1")
    await until(waiting=True)
    hook.kill()
    await hook.wait()
    await until(waiting=False, works=False)
    await say(json={"message": "third"})
    assert presence()["unheard"]
    code, said = await ends(await agent.hook("SessionStart", "talk-1"))
    assert code == 2 and "third" in said

    # `claude -p` goes on with its work only after a hook has ended.
    agent.env["CLAUDE_CODE_ENTRYPOINT"] = "sdk-cli"
    assert await ends(await agent.hook("PostToolUse", "talk-1")) == (0, "")
    await say(json={"message": "fourth"})
    code, said = await ends(await agent.hook("PostToolUse", "talk-1"))
    assert code == 2 and "fourth" in said
    del agent.env["CLAUDE_CODE_ENTRYPOINT"]


PICTURE = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
ARCHIVE = b"PK\x03\x04" + bytes(300)


def _with_files(text: str) -> list[dict]:
    """A message as the page sends it: a pasted picture twice, and an archive."""

    def data(raw: bytes) -> str:
        return base64.b64encode(raw).decode()

    url = f"data:image/png;base64,{data(PICTURE)}"
    source = {"source_type": "attachment", "source_name": "pasted.png"}
    picture = {"type": "image_url", "image_url": {"url": url}, "meta": source}
    held = {"name": "a.zip", "mime": "application/zip", "data_base64": data(ARCHIVE)}
    archive = {"type": "file", "file": {**held, "encoding": "base64"}}
    return [{"type": "text", "text": text}, picture, picture, archive]


async def _opens_what_it_is_given(agent: Machine, far: tuple[str, ...], post) -> str:
    """What the user gives in its chat and in a channel it opens at its place, or copies
    where it cannot; the id of a file that only it was given."""

    async def says(*command: str) -> str:
        process = await agent.start(*command)
        out = (await asyncio.wait_for(process.communicate(), 60))[0].decode()
        assert process.returncode == 0, out
        return out.replace("\r\n", "\n")

    ids = []
    for where, message in (("chat", {}), ("plans", {"sender": "human"})):
        await post(where, {"content": _with_files(f"look at {where}"), **message})
        said = (await agent.run("wait", "--for", "30"))[1]
        assert f": look at {where}\n    Attached picture: pasted.png\n" in said
        places = re.findall(r"^    Path: (.*)$", said, re.MULTILINE)
        given = [Path(place).read_bytes() for place in places]
        assert given == [PICTURE, PICTURE, ARCHIVE]

        # On a computer that has not these files, the same message brings them.
        said = await says(*far, "read", "--last", "1")
        assert "Path: " not in said and "On the computer of KT" in said
        [found] = re.findall(
            r"To bring them to your computer: .* get (.*)$", said, re.M
        )
        copied = (await says(*far, "get", *found.split())).splitlines()
        assert [Path(one).name for one in copied] == ["pasted.png", "a.zip"]
        assert [Path(one).read_bytes() for one in copied] == [PICTURE, ARCHIVE]
        assert all(Path(one).is_relative_to(agent.folder) for one in copied)
        ids += found.split()
    return ids[0]


@pytest.mark.timeout(240)
class TestLink:
    async def test_an_outside_agent_visits_a_session(
        self, tmp_path, monkeypatch, capsys
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        engine = Terrarium(session_dir=str(sessions))
        ada = await engine.add_creature(_config("ada", tmp_path), pwd=str(tmp_path))
        bob = await engine.add_creature(
            _config("bob", tmp_path),
            pwd=str(tmp_path),
            graph=ada.graph_id,
            is_privileged=False,
        )
        await engine.connect(ada, bob, channel="plans")
        graph_id = ada.graph_id
        set_service(LocalTerrariumService(engine))
        server = uvicorn.Server(
            uvicorn.Config(create_app(), host="127.0.0.1", port=0, log_level="error")
        )
        serving = asyncio.create_task(server.serve())
        await wait_until(lambda: server.started)
        port = server.servers[0].sockets[0].getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        http = httpx.AsyncClient(base_url=f"{url}/api/sessions", timeout=30)

        async def post(path: str, json: dict) -> None:
            answer = await http.post(path, json=json)
            assert answer.status_code == 200, answer.text

        async def questions() -> list[dict]:
            """What the list of the page has for the user to decide."""
            rows = (await http.get("/open")).json()
            return [asked for row in rows for asked in row["questions"]]

        async def answers(graph: str, action: str, **values) -> None:
            """The user presses something on the one card, in the guest's chat."""
            async with asyncio.timeout(60):
                while not (open_ones := await questions()):
                    await asyncio.sleep(0.05)
            [asked] = open_ones
            chat = f"{url.replace('http', 'ws')}/ws/sessions/{graph}"
            async with connect(f"{chat}/creatures/{guest_id}/chat") as page:
                reply = {"type": "ui_reply", "event_id": asked["id"]}
                await page.send(
                    json.dumps({**reply, "action_id": action, "values": values})
                )
                ack = {}
                while ack.get("type") != "ui_reply_ack":
                    ack = json.loads(await asyncio.wait_for(page.recv(), 30))
            assert ack["status"] == "accepted"

        async def user(*words: str) -> tuple[int, str]:
            """What the user types: ``kt link ...``."""
            parser = build_parser()
            args = parser.parse_args(["link", *words, "--url", url])
            code = await asyncio.to_thread(link_cli, args)
            said = capsys.readouterr()
            return code, said.out + said.err

        agent = Machine(tmp_path / "agent")
        for name in ("json", "runpy", "urllib"):
            # What the agent works on is called like modules of Python.
            (agent.folder / f"{name}.py").write_text("raise SystemExit('read')\n")
        try:
            # The user invites; the agent runs the line it is given.
            code, text = await user("invite")
            assert code == 0
            [line] = re.findall(r"^  kt-link (join .*)$", text, re.MULTILINE)
            # Without the command it gets the program, which speaks of itself as a file.
            [fetch] = re.findall(r"^  python (-I -c .*)$", text, re.MULTILINE)
            assert await (await agent.start(*shlex.split(fetch))).wait() == 0
            shown = await agent.start("kt-link.py", "skill")
            skill = (await shown.communicate())[0].decode()
            typed = f"{Path(sys.executable).stem} kt-link.py"
            assert f"    {typed} who" in skill and f"`{typed} wait`" in skill
            assert not re.search(r"^ {4}kt-link|`kt-link", skill, re.MULTILINE)
            code, said = await agent.run(*line.split(), "--name", "claude")
            assert code == 0 and "You are claude" in said and "(normal)" in said
            # It is told at once how to talk here, and nothing of managing the whole KT.
            assert "ask NAME" in said and "kt_set" not in said
            assert (
                "claude  normal  ada  not listening since " in (await user("list"))[1]
            )

            # It is a member everybody sees, marked as a guest.
            shown = (await http.get(f"/active/{graph_id}/creatures")).json()
            [guest] = [c for c in shown if c.get("guest")]
            assert guest["name"] == "claude" and guest["is_privileged"] is False
            # So the page says that it opens the pictures it is given.
            assert guest["given"]["opens"] and not guest["given"]["pictures"]
            guest_id = guest.get("creature_id") or guest["agent_id"]

            # Asking one creature: its written answer comes back.
            model = _script(bob, "It is 42.")
            code, said = await agent.run("ask", "bob", "how much?")
            assert (code, said) == (0, "It is 42.\n")
            assert "claude, an agent outside KT" in model.call_log[0][-1]["content"]
            assert (await agent.run("wait", "--for", "0"))[1] == "No new messages.\n"

            # A wait that starts beside a message hears its answer; one that ended does not.
            _script(bob, "ok")
            waiting = asyncio.create_task(agent.run("wait"))
            assert (await agent.run("send", "#plans", "hello"))[
                1
            ] == "Sent to #plans.\n"
            await post(f"/{graph_id}/creatures/{guest_id}/chat", json={"message": "go"})
            assert "user -> you: go" in (await waiting)[1]
            said = (await agent.run("send", "user", "gone"))[1]
            assert said.startswith("Sent to user.\nYour last `") and "start the" in said

            # It reads one channel, or what it wrote with one of them.
            for where, lines in {
                "#plans": ["#plans claude: hello"],
                "user": ["user -> you: go", "claude -> user: gone"],
                "@bob": ["claude -> bob: how much?", "bob -> you: It is 42."],
            }.items():
                said = (await agent.run("read", where))[1]
                said = [re.sub(r" #\w{6}:", ":", one[22:]) for one in said.splitlines()]
                assert said == lines
            for where, here in (("#plan", "#plans"), ("bop", "ada, bob")):
                code, said = await agent.run("read", where)
                assert code == 1 and here in said

            # The user gives it pictures and files; a file comes in more than one piece.
            async def gives(where: str, message: dict) -> None:
                chat = f"/{graph_id}/creatures/{guest_id}/chat"
                channel = f"/topology/{graph_id}/channels/{where}/send"
                await post(chat if where == "chat" else channel, json=message)

            _script(bob, "ok")
            monkeypatch.setattr(guest_files, "PIECE_BYTES", 100)
            far = (FAR_COMPUTER, str(sessions), CLIENT)
            only_its_own = await _opens_what_it_is_given(agent, far, gives)

            # It hands in work, with a copy of its file, and hears what to change.
            diff = agent.folder / "fix.diff"
            diff.write_text("+ one\n")
            fix = ("ask", "user", "The fix is ready", "--show", "fix.diff")
            merge = ("--yes", "I merge it", "--then", "git merge login-fix")
            code, said = await agent.run(*fix, *merge)
            fix_id = re.search(r"q_[0-9a-f]{6}", said)[0]
            assert code == 0
            [asked] = await questions()
            assert (asked["text"], asked["for_user"]) == ("The fix is ready", True)
            history = (
                await http.get(f"/{graph_id}/creatures/{guest_id}/history")
            ).json()
            [card] = history["questions"]
            assert "git merge login-fix" in card["payload"]["prompt"]
            copy = await http.get(url + card["payload"]["show"][0]["url"])
            assert copy.content.split() == [b"+", b"one"]
            remark = {"place": "fix.diff:1", "text": "say why"}
            await answers(graph_id, "submit", remarks=[remark])
            said = (await agent.run("wait", "--for", "30"))[1]
            assert f'[answer to {fix_id} "The fix is ready"]' in said
            assert "- fix.diff:1: say why" in said
            again = ("--id", fix_id, "--show", "fix.diff", "--for", "30")
            waiting = asyncio.create_task(agent.run("ask", "user", *again))
            await wait_until(
                lambda: engine.get_creature(guest_id).agent.presence()["waiting"]
            )
            await answers(graph_id, "no")
            assert "no, or not now" in (await waiting)[1]

            # The stand-in agent hears the user, a creature and a channel.
            bob_model = _script(bob, "ok", "ok", "ok", "ok")
            stand_in = await agent.start(STAND_IN, CLIENT)
            await post(
                f"/{graph_id}/creatures/{guest_id}/chat", json={"message": "hi there"}
            )
            chat = engine._session_stores[graph_id]
            await wait_until(
                lambda: "echo: hi there"
                in [
                    e.get("content")
                    for e in chat.get_events("claude")
                    if e.get("type") == "text_chunk"
                ],
                interval=0.1,
            )
            await post(
                f"/topology/{graph_id}/channels/plans/send",
                json={"content": "who takes part 2?", "sender": "human"},
            )
            await wait_until(
                lambda: any(
                    "echo: who takes part 2?" in str(call[-1]["content"])
                    for call in bob_model.call_log
                ),
                interval=0.05,
            )

            # Gone is gone: nothing waits for it, and it reads again itself.
            stand_in.kill()
            await stand_in.wait()
            code, before = await agent.run("read", "--last", "1", "--json")
            since = json.loads(before)["ts"]
            assert (await agent.run("leave"))[1] == "You left.\n"
            assert guest_id not in engine._creatures
            assert (await agent.run("who"))[0] == 1

            # In Claude Code it is woken by a hook that joining puts there, from any folder.
            settings = agent.is_claude("talk-1")
            settings.parent.mkdir()
            settings.write_text('{"permissions": {"allow": ["Read"]}}')
            code, text = await user("invite", "--privileged")
            [line] = re.findall(r"^  kt-link (join .*)$", text, re.MULTILINE)
            await post(
                f"/topology/{graph_id}/channels/plans/send",
                json={"content": "said while it was away", "sender": "human"},
            )
            agent.where = tmp_path / "other"
            agent.where.mkdir()
            code, said = await agent.run(*line.split(), "--name", "claude")
            agent.where = agent.folder
            assert "You are claude in" in said and "(privileged)" in said
            assert str(settings) in said and not list((tmp_path / "other").iterdir())
            assert (await agent.run("wait", "--for", "0"))[1] == "No new messages.\n"
            code, said = await agent.run("read", "--after", str(since))
            [said_id] = re.findall(
                r"#plans human (#\w+): said while it was away$", said
            )

            # It answers just that message; the creatures and it read the quote.
            code, sent = await agent.run("send", "#plans", "seen", "--reply", said_id)
            assert (code, sent.splitlines()[0]) == (0, "Sent to #plans.")
            assert "wakes you" not in sent
            quote = '(in reply to human\'s message: "said while it was away")'
            await wait_until(
                lambda: any(quote in str(m["content"]) for m in bob_model.call_log[-1]),
                interval=0.05,
            )
            code, said = await agent.run("read", "--last", "1")
            assert '(in reply to human: "said while it was away"): seen' in said
            sent = (await agent.run("send", "#plans", "x", "--reply", "ffffff"))[1]
            assert "It quotes nothing: there is no message ffffff." in sent

            [guest_id] = [
                c.creature_id for c in engine.list_creatures() if c.name == "claude"
            ]
            await _woken_by_its_hook(
                agent,
                engine.get_creature(guest_id).agent.presence,
                partial(post, f"/{graph_id}/creatures/{guest_id}/chat"),
            )

            # Under a channel message stands who reads it now too, as for a creature.
            await post(
                f"/topology/{graph_id}/channels/plans/send",
                json={"content": "who tests it?", "sender": "human"},
            )
            said = (await agent.run("wait", "--for", "30"))[1]
            assert "who tests it?\n    (bob reads this now too.)" in said

            # Words of the user name the question they may answer.
            await agent.run(
                "ask", "user", "Go on?", "--option", "Yes", "--option", "Later"
            )
            chat = f"/{graph_id}/creatures/{guest_id}/chat"
            await post(chat, json={"message": "later"})
            said = (await agent.run("wait", "--for", "30"))[1]
            [close] = re.findall(r'kt-link (ask user --id \S+ --close) "', said)
            assert (await agent.run(*close.split(), "later"))[0] == 0
            assert await questions() == []
            await agent.run("ask", "user", "Ready for the release?")

            # One that gives its place back while its hook waits is not woken for that.
            guest = Machine(tmp_path / "guest")
            guest.is_claude("talk-3").parent.mkdir()
            invited = (await user("invite"))[1]
            [line] = re.findall(r"^  kt-link (join .*)$", invited, re.MULTILINE)
            await guest.run(*line.split(), "--name", "visitor")
            code, said = await guest.run("get", only_its_own)
            assert code == 1 and "No message here has the file" in said
            [visitor] = [c for c in engine.list_creatures() if c.name == "visitor"]
            hook = await guest.hook("Stop", "talk-3")
            await wait_until(lambda: visitor.agent.presence()["waiting"], interval=0.05)
            assert (await guest.run("leave"))[0] == 0
            _, said = await asyncio.wait_for(hook.communicate(), 60)
            assert (hook.returncode, said) == (0, b"")

            # In Codex a program beside it prompts it, which joining starts and which ends
            # with Codex.
            codex = Machine(tmp_path / "codex")
            invited = (await user("invite"))[1]
            [line] = re.findall(r"^  kt-link (join .*)$", invited, re.MULTILINE)
            async with codex.inside_codex("talk-4") as prompts:
                code, said = await codex.run(*line.split())
                assert code == 0 and "KT wakes you: a small program" in said
                [seat] = [c for c in engine.list_creatures() if c.name == "codex"]
                await wait_until(lambda: seat.agent.presence()["waiting"])
                # Its last command was long ago: it is not waited for to go on.
                os.utime(tmp_path / "codex" / "links" / "codex.used", (1, 1))
                chat = f"/{graph_id}/creatures/{seat.creature_id}/chat"
                await post(chat, json={"message": "to codex"})
                await wait_until(
                    lambda: prompts.exists() and prompts.read_text().endswith("\n"),
                    timeout=30,
                )
                [asked] = prompts.read_text().splitlines()
                assert json.loads(asked)[:3] == ["queue", "--thread", "talk-4"]
                assert "to codex" in (await codex.run("wait", "--for", "0"))[1]
            marks = tmp_path / "codex" / "links"
            await wait_until(lambda: not [*marks.glob("*.wakes")], timeout=40)
            assert (await codex.run("leave"))[0] == 0

            # KT restarts: the same key seats it again, with the same chat.
            await engine.shutdown()
            [saved] = sessions.glob("*.kohakutr")
            engine = await Terrarium.resume(str(saved), pwd=str(tmp_path))
            assert len(engine.list_creatures()) == 2
            set_service(LocalTerrariumService(engine))
            stand_in = await agent.start(STAND_IN, CLIENT)
            await wait_until(lambda: len(engine.list_creatures()) == 3, interval=0.05)
            [again] = [c for c in engine.list_creatures() if c.name == "claude"]
            assert again.is_privileged
            deadline = asyncio.get_running_loop().time() + 20
            while not await questions():
                assert asyncio.get_running_loop().time() < deadline
                await asyncio.sleep(0.05)

            # What it asked before is still open, and answered now.
            guest_id = again.creature_id
            await answers(again.graph_id, "submit", text="tomorrow")
            await wait_until(
                lambda: any(
                    "echo: " in str(e.get("content")) and "tomorrow" in e["content"]
                    for e in engine._session_stores[again.graph_id].get_events("claude")
                    if e.get("type") == "text_chunk"
                ),
                interval=0.1,
            )

            # The user takes it out: its key opens nothing any more, its question is over.
            await agent.run("ask", "user", "And now?")
            assert [asked["text"] for asked in await questions()] == ["And now?"]
            await wait_until(lambda: again.agent.presence()["waiting"], interval=0.05)
            assert (await user("remove", "claude"))[1] == "claude is removed.\n"
            out, _ = await asyncio.wait_for(stand_in.communicate(), 60)
            assert stand_in.returncode == 1
            assert json.loads(settings.read_text()) == {
                "permissions": {"allow": ["Read"]}
            }
            assert b"you need a new invitation" in out
            assert len(engine.list_creatures()) == 2
            assert (await user("list"))[1] == "Nobody was invited.\n"
            assert await questions() == []
            events = engine._session_stores[again.graph_id].get_events("claude")
            closed = [e for e in events if e.get("type") == "widget_close"]
            assert closed[-1]["reason"] == "cancelled"
        finally:
            await http.aclose()
            server.should_exit = True
            await serving
            await engine.shutdown()
            set_service(None)
