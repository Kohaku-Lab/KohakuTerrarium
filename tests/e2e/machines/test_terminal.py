"""E2E journey: a person in a terminal of the host works with a session that a worker has.

The host and the worker are real ``kt`` processes with homes of their own. ktui runs in
this process on emulated screens, everything it shows comes from the server. The person sees
the session with its machine, goes on with it there from ktui, from ``kt resume`` and with
``kt attach``, and renames it. In the launcher a saved session is pinned, one is put away and
deleted, and one that runs is stopped. While the machine is away, or no KT runs, one sentence says so,
and the session can go on on the host instead. Where a folder is gone, another one is asked
for, and only who worked there moves. In a team on both machines one is added on the worker,
and the person goes on while that is away, comes back, is started again, or has lost a folder.
A task from a script waits for the machine that works on it.
"""

import asyncio
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import finish_within, wait_until, wait_until_sync

pytest.importorskip("kohakutui")

from kohakutui import App  # noqa: E402

from kohakuterrarium.cli.resume.resume import resume_cli  # noqa: E402
from kohakuterrarium.terminal.ktui.start import launcher  # noqa: E402
from kohakuterrarium.terminal.launch import ktui_remote  # noqa: E402
from kohakuterrarium.terminal.launch.ktui_remote import attach_cli  # noqa: E402
from tests.e2e._terminal import Screen, at_the_terminal  # noqa: E402
from tests.e2e.machines.test_comes_back import Cable  # noqa: E402

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
TITLE = "Harbour plan"
WRITES = "[/write]\n@@path={}\nfrom the desk\n[write/]"
ASKS_FIRST = """name: {}
system_prompt: You help.
tool_format: bracket
tools: [{{name: write}}]
plugins: [{{name: permgate}}]
"""
# notes that it runs, and ends when there is a file "go"
WAITS = """import time
from pathlib import Path

with open("runs", "a") as runs:
    runs.write("x")
while not Path("go").exists():
    time.sleep(0.02)
print("ended " + "well")
"""


def test_a_session_of_a_worker_in_a_terminal_of_the_host(tmp_path, monkeypatch):
    host = Kt(tmp_path / "host", ["Noted here."] * 9)
    desk = Kt(tmp_path / "desk", ["Noted on the desk."] * 9)
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", "desk")

    def start(server: Server, kt: Kt, name: str, node: str) -> str:
        folder = kt.home / name
        folder.mkdir()
        (folder / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\n", encoding="utf-8"
        )
        body = {"config_path": str(folder), "pwd": str(kt.work), "on_node": node}
        return server.post("/api/sessions/active/creature", body)["session_id"]

    def machines(server: Server) -> set[str]:
        rows = server.get("/api/lab/status")["clients"]
        return {one["node_id"] for one in rows}

    def homes(server: Server) -> dict[str, str]:
        rows = server.get("/api/sessions/active")
        return {one["session_id"]: one["node_id"] for one in rows}

    def stop(server: Server, session: str) -> None:
        server.http.delete(f"/api/sessions/active/{session}").raise_for_status()

    async def from_another_session(screen: Screen) -> None:
        await screen.shows("message solo")
        await screen.type("/resume")
        await screen.shows(TITLE, "on desk")
        screen.enter(TITLE)

    async def found_by_what_was_said(screen: Screen) -> None:
        await screen.shows("message solo")
        await screen.type("/resume")
        await screen.shows(TITLE, "on desk")
        screen.app.inject({"text": "moor"})
        await screen.shows("Where do we moor?")
        screen.app.inject({"key": "enter"})

    async def asks(screen: Screen) -> None:
        await screen.shows("message bay", "Where do we moor?")
        await screen.type("And at night?")
        await wait_until(
            lambda: "\n".join(screen.app.screen()).count("Noted on the desk.") > 1,
            what="the second answer",
        )
        screen.enter("/exit")

    async def reads(screen: Screen) -> None:
        await screen.shows("message bay", "And at night?")
        screen.enter("/exit")

    async def saved(screen: Screen, wanted: str, other: str) -> None:
        """Open the menu of the saved session whose row has ``wanted``."""
        await screen.shows("nothing said yet")
        rows = "\n".join(screen.app.screen())
        if rows.index(other) < rows.index(wanted):
            screen.app.inject({"key": "down"})
        screen.app.inject({"key": "right"})
        await screen.shows("rename", "‹ back")

    async def goes_on(app: App) -> None:
        screen = Screen(app)
        await screen.shows("recent", "on desk", "running    2")
        app.inject({"key": "left"}, {"key": "down"}, {"key": "right"})
        await saved(screen, TITLE, "nothing said yet")
        app.inject(*[{"key": "down"}] * 2, {"key": "enter"})
        await screen.shows("pinned ·")
        # What was asked in the middle is in no name, and is found in the saved ones.
        app.inject({"text": "moor night"})
        found = "pinned · Where do we moor?"
        await screen.shows(found, "recent     1", "running    0")
        app.inject({"key": "enter"})

    async def renames_and_deletes(app: App) -> None:
        screen = Screen(app)
        await screen.shows("recent", "on desk")
        # From the section of what runs to that of what is saved.
        app.inject({"key": "left"}, {"key": "down"}, {"key": "right"})
        await saved(screen, TITLE, "nothing said yet")
        app.inject({"key": "down"}, {"key": "enter"})
        await screen.shows("New title")
        await screen.type("Pier plan")
        await screen.shows("renamed: Pier plan", "type to search")
        # The list is where it was left.
        await saved(screen, "nothing said yet", "Pier plan")
        app.inject(*[{"key": "down"}] * 3, {"key": "enter"})
        # The list stays among the recent ones; those put away are the section below.
        await screen.shows("archived sessions    1", "recent               1")
        app.inject({"key": "left"}, {"key": "down"}, {"key": "right"})
        await screen.shows("archived ·")
        app.inject({"key": "right"})
        await screen.shows("take out of the archive", "‹ back")
        app.inject(*[{"key": "down"}] * 4, {"key": "enter"})
        await screen.shows("It can be brought back for 30 days.")
        app.inject({"key": "left"}, {"key": "enter"})
        await screen.shows("deleted ", "Recently deleted    1", "running             1")
        app.inject({"key": "esc"})

    async def stops(app: App) -> None:
        screen = Screen(app)
        await screen.shows("Pier plan", "running             1")
        app.inject({"key": "right"})
        await screen.shows("attach", "‹ back")
        app.inject({"key": "down"}, {"key": "enter"})
        # Nobody works in it, so nothing is asked.
        await screen.shows("stopped Pier plan")

        def listed_again() -> bool:
            rows = "\n".join(app.screen())
            return "type to search" in rows and "running             1" not in rows

        await wait_until(listed_again, what="the list without it", timeout=40)
        app.inject({"key": "esc"})

    with host.serve("--dev", *lab) as server:
        # Named, so that no other KT of this machine is looked at.
        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
            monkeypatch.setenv(name, host.env[name])
        host.env["KT_SERVER_URL"] = server.url
        monkeypatch.setenv("KT_SERVER_URL", server.url)
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        worker = desk.start("lab-client", *join)
        try:
            wait_until_sync(lambda: machines(server) == {"desk"}, what="desk")
            bay = start(server, desk, "bay", "desk")
            solo = start(server, host, "solo", "_host")
            server.post(
                f"/api/sessions/{bay}/creatures/bay/chat",
                {"message": "Where do we moor?"},
            )
            renamed = server.http.put(
                f"/api/sessions/{bay}/title", json={"title": TITLE}
            )
            renamed.raise_for_status()
            stop(server, bay)

            listed = host.run("resume")
            [row] = [line for line in listed.stderr.splitlines() if TITLE in line]
            assert row.endswith("on desk"), listed.stderr
            assert homes(server) == {solo: "_host"}

            with at_the_terminal(from_another_session, asks):
                assert attach_cli("solo") == 0
            assert homes(server) == {solo: "_host", bay: "desk"}
            with at_the_terminal(reads):
                assert attach_cli(TITLE) == 0
            [solo_file] = (host.home / "sessions").glob("solo*.kohakutr")
            # From a computer of its own, which has none of the sessions.
            for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
                monkeypatch.setenv(name, str(tmp_path / "laptop" / name))
            with at_the_terminal(found_by_what_was_said, reads):
                assert attach_cli(solo_file.stem) == 0
            for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
                monkeypatch.setenv(name, host.env[name])
            stop(server, bay)
            with at_the_terminal(reads):
                assert resume_cli(TITLE, None, "INFO") == 0
            assert homes(server)[bay] == "desk"

            async def in_the_launcher(
                person: Callable[[App], Awaitable[None]],
                chosen: tuple[str, str] | None = None,
            ) -> None:
                app = App(backend="test", size=(110, 32), interrupt="event")
                opened = asyncio.ensure_future(launcher.launch(server.url, app))
                try:
                    await person(app)
                    assert await finish_within(opened, "the launcher", 40) == chosen
                finally:
                    # A person who gave up leaves no open screen that holds the test.
                    app.stop()
                    opened.cancel()

            # A saved session that the server runs is not opened a second time.
            running = ("attach", f"{server.url}|{bay}")
            asyncio.run(in_the_launcher(goes_on, running))
            asyncio.run(in_the_launcher(renames_and_deletes))
            [running] = server.get("/api/sessions/active")
            assert running["name"] == "Pier plan"
            asyncio.run(in_the_launcher(stops))
            assert homes(server) == {}
            idle = host.run("attach", "Pier plan")
            assert idle.returncode == 1 and f"kt resume {bay}" in idle.stderr
            # A script has its work done there, whether the session runs or not.
            for given in ({"lines": "Hello\n"}, {}):
                task = () if given else ("--task", "Hello")
                done = host.run("resume", "Pier plan", *task, **given)
                assert (done.returncode, done.stdout) == (
                    0,
                    "Noted on the desk.\n",
                ), done.stderr
                assert homes(server) == {bay: "desk"}
            stop(server, bay)
        finally:
            worker.kill()
        wait_until_sync(lambda: not machines(server), what="desk to be away")
        away = host.run("resume", "Pier plan")
        assert away.returncode == 1
        assert '"Pier plan" is on desk, which is ' in away.stderr
        assert "once desk is back" in away.stderr
        assert 'kt resume "Pier plan" --here' in away.stderr
        assert homes(server) == {}

    off = host.run("resume", "Pier plan")
    assert off.returncode == 1 and "only a running KT reaches desk" in off.stderr
    here = host.run("resume", "Pier plan", "--here", "--pwd", ".", lines="Hello\n")
    assert here.returncode == 0 and "Noted here." in here.stdout, here.stderr
    [row] = [
        line for line in host.run("resume").stderr.splitlines() if "Pier plan" in line
    ]
    assert "on desk" not in row


def test_a_task_waits_for_the_machine_that_works_on_it(tmp_path):
    def asks(about: str) -> dict:
        call = ["ask", {"title": f"Which {about}?", "wait": True}]
        return {"match": f"Book the {about}", "response": "", "calls": [call]}

    host = Kt(tmp_path / "host", ["Noted here."])
    desk = Kt(
        tmp_path / "desk", [asks("room"), "The small room is booked.", asks("hall")]
    )
    folder = tmp_path / "bay"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: bay\nsystem_prompt: You help.\ntools: [ask]\n", encoding="utf-8"
    )
    door = free_port()
    lab = ("--mode", "lab-host", "--lab-token", TOKEN)
    lab += ("--lab-bind", f"127.0.0.1:{door}")
    with host.serve("--dev", *lab) as server, Cable(door) as cable:
        host.env["KT_SERVER_URL"] = server.url
        join = ("--host", f"ws://127.0.0.1:{cable.port}", "--token", TOKEN)

        def connected() -> bool:
            return bool(server.get("/api/lab/status")["clients"])

        def comes(on: bool) -> None:
            cable.plugged = on
            if not on:
                cable.pull()
            what = "the desk" if on else "the desk to be away"
            wait_until_sync(lambda: connected() is on, what=what, timeout=90)

        def question(title: str) -> str:
            """The id of the open question with this title, once it is asked."""

            def asked() -> str | None:
                rows = server.get("/api/sessions/open", running=True)
                open_ones = [one for row in rows for one in row.get("questions") or ()]
                return next((q["id"] for q in open_ones if q["text"] == title), None)

            return wait_until_sync(asked, what=title, timeout=60)

        with desk.start("lab-client", *join, "--name", "desk"):
            comes(True)
            body = {"config_path": str(folder), "pwd": str(desk.work)}
            path = "/api/sessions/active/creature"
            session = server.post(path, {**body, "on_node": "desk"})["session_id"]
            given = ("resume", session, "--task")

            with host.start(*given, "Book the room") as booking:
                answer = {
                    "type": "ui_reply",
                    "event_id": question("Which room?"),
                    "action_id": "submit",
                    "values": {"text": "The small one"},
                }
                comes(False)
                wait_until_sync(
                    lambda: "no connection to desk" in booking.said(),
                    what="a word about the machine",
                )
                creature = f"/api/sessions/{session}/creatures/bay"
                held = server.post(f"{creature}/input/answers", {"answers": [answer]})
                assert held["waiting"]
                comes(True)
                assert booking.process.wait(60) == 0, booking.said()
                assert "desk is back." in booking.said()
                assert "The small room is booked." in booking.said()

            # Who gives up meanwhile has its work stopped there, too.
            with host.start(*given, "Book the hall"):
                question("Which hall?")
                comes(False)
            comes(True)

            def rests() -> bool:
                # It is listed again a moment after its machine is back.
                rows = server.get("/api/sessions/open", running=True)
                return bool(rows) and not any(
                    row.get("questions") or row["turn"]["state"] == "running"
                    for row in rows
                )

            wait_until_sync(rests, what="the end of the work", timeout=60)


def test_a_team_goes_on_though_a_folder_is_gone_on_one_machine(
    tmp_path, monkeypatch, capsys
):
    kts = {name: Kt(tmp_path / name, ["Noted."] * 9) for name in ("host", "desk")}
    host, desk = kts.values()
    door = f"127.0.0.1:{free_port()}"
    lab = ("--mode", "lab-host", "--lab-token", TOKEN, "--lab-bind", door)
    join = ("--host", f"ws://{door}", "--token", TOKEN, "--name", "desk")
    left, new = tmp_path / "left", tmp_path / "new"
    left.mkdir(), new.mkdir()

    async def leaves(screen: Screen) -> None:
        await screen.shows("message ")
        screen.enter("/exit")

    with host.serve("--dev", *lab) as server, desk.start("lab-client", *join):

        def start(name: str, node: str, pwd: Path) -> dict:
            folder = tmp_path / name
            folder.mkdir()
            (folder / "config.yaml").write_text(
                f"name: {name}\nsystem_prompt: You help.\n", encoding="utf-8"
            )
            body = {"config_path": str(folder), "pwd": str(pwd), "on_node": node}
            return server.post("/api/sessions/active/creature", body)

        def running() -> str:
            [session] = server.get("/api/sessions/active")
            return session["session_id"]

        def works_in(name: str) -> str:
            at = f"/api/sessions/{running()}/creatures/{name}/working-dir"
            return server.get(at)["pwd"]

        def stop() -> None:
            server.http.delete(f"/api/sessions/active/{running()}").raise_for_status()

        def resume(*given, **options) -> None:
            with at_the_terminal(leaves):
                assert resume_cli(TITLE, *given, "INFO", **options) == 0
            assert f'Resuming "{TITLE}" on desk' in capsys.readouterr().err

        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
            monkeypatch.setenv(name, host.env[name])
        monkeypatch.setenv("KT_SERVER_URL", server.url)
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"], what="desk to join"
        )
        solo = start("solo", "_host", host.work)["session_id"]
        bay = start("bay", "desk", left)["session_id"]
        ids = {
            one["name"]: one["creature_id"]
            for session in (solo, bay)
            for one in server.get(f"/api/sessions/active/{session}/creatures")
        }
        server.post(
            f"/api/sessions/topology/{solo}/connect",
            {"sender": ids["solo"], "receiver": ids["bay"], "channel": "quay"},
        )
        title = f"/api/sessions/{running()}/title"
        server.http.put(title, json={"title": TITLE}).raise_for_status()
        stop()
        shutil.rmtree(left)

        asked = []
        monkeypatch.setattr("builtins.input", lambda q: asked.append(q) or str(new))
        resume(None)
        assert len(asked) == 1
        assert (works_in("bay"), works_in("solo")) == (str(new), str(host.work))
        stop()

        # A folder named from here is that one, not one beside the KT of the machine; a
        # model there is not keeps nobody out of what runs by then.
        resume(".", llm="nobody/has-this")
        assert works_in("bay") == str(Path.cwd())
        stop()


def test_a_team_on_two_machines_while_one_goes_and_comes(tmp_path, monkeypatch):
    host = Kt(tmp_path / "host", ["Noted here."])
    script = [
        {"match": "first file", "response": WRITES.format("one.txt")},
        {"match": "second file", "response": WRITES.format("two.txt")},
        {"match": "third file", "response": WRITES.format("three.txt")},
        {"match": "fourth file", "response": WRITES.format("four.txt")},
        "Noted on the desk.",
    ]
    desk = Kt(tmp_path / "desk", script)
    creatures, berth = tmp_path / "creatures", tmp_path / "berth"
    berth.mkdir()
    (berth / "wait.py").write_text(WAITS, encoding="utf-8")
    for name in ("lead", "bay"):
        (creatures / name).mkdir(parents=True)
        config = creatures / name / "config.yaml"
        config.write_text(ASKS_FIRST.format(name), encoding="utf-8")
    door = free_port()
    lab = ("--mode", "lab-host", "--lab-token", TOKEN)
    lab += ("--lab-bind", f"127.0.0.1:{door}")

    with host.serve("--dev", *lab) as server, Cable(door) as cable:
        join = ("--host", f"ws://127.0.0.1:{cable.port}", "--token", TOKEN)
        workers = [desk.start("lab-client", *join, "--name", "desk")]

        def session() -> dict:
            teams = server.get("/api/sessions/active")
            return next(row for row in teams if lead_of(row))

        def lead_of(row: dict) -> bool:
            path = f"/api/sessions/active/{row['session_id']}/creatures"
            return "lead" in [one["name"] for one in server.get(path)]

        def rows() -> dict[str, dict]:
            at = f"/api/sessions/active/{session()['session_id']}/creatures"
            return {one["name"]: one for one in server.get(at)}

        def states() -> list[str]:
            return [one["status"] for one in server.get("/api/nodes")["nodes"]]

        async def sees(seen: Callable[[], bool], what: str) -> None:
            await wait_until(seen, what=what, timeout=60)

        async def to(screen: Screen, name: str) -> None:
            screen.app.inject({"key": "alt+down" if name == "bay" else "alt+up"})
            await screen.shows(f"message {name}")

        async def answers_the_question(screen: Screen) -> None:
            await screen.shows("F2 to answer")
            # A key that was on its way when the question came answers nothing.
            await asyncio.sleep(1)
            # What a part on another machine asks is asked in this session.
            assert gone_from(screen, "in another session")
            screen.app.inject({"key": "f2"})
            await allows_once(screen)

        async def allows_once(screen: Screen, who: str = "bay · desk") -> None:
            """At the open question, which says who asks and on which machine, and takes
            no key in its first moment."""
            await screen.shows(f"?  ({who})")
            await screen.shows("Allow once")
            await asyncio.sleep(0.5)
            screen.app.inject({"key": "down"}, {"key": "enter"})

        def gone_from(screen: Screen, words: str) -> bool:
            return words not in "\n".join(screen.app.screen())

        async def adds(screen: Screen) -> None:
            app = screen.app
            await screen.shows("Settings", "tasks")
            app.inject({"key": "alt+2"})
            await sees(lambda: gone_from(screen, "message lead"), "the Graph page")
            app.inject({"text": "a"})
            await screen.shows("Where it runs", "the server", "desk")
            app.inject({"key": "down"}, {"key": "enter"})
            await screen.shows("a config path")
            await screen.type("a config path")
            await screen.shows("Creature config path")
            await screen.type(str(creatures / "bay"))
            await screen.shows("Name (empty: the config's)")
            screen.enter("")
            await screen.shows("Its folder on desk")
            app.inject({"key": "ctrl+u"})
            await screen.type("nowhere")
            await screen.shows("nowhere is not there", "Its folder on desk")
            app.inject({"key": "ctrl+u"})
            await screen.type(str(berth))
            await screen.shows("added bay")
            assert session()["name"] == before
            app.inject({"key": "alt+1"})
            await to(screen, "bay")

        async def while_it_is_away(screen: Screen) -> None:
            await screen.type("!python wait.py")
            await sees((berth / "runs").exists, "the command")
            await screen.type("The first file, please")
            await screen.shows("F2 to answer")
            cable.pull()
            later = "desk gets the answer once it is back"
            await screen.shows("waiting for desk", later)
            await screen.type("!python wait.py")
            await screen.shows("not run: desk is away")
            await screen.type("And good night")
            await screen.shows(
                "the message arrives there once it is back", "queued · And good night"
            )
            await to(screen, "lead")
            await screen.type("Are you there?")
            await screen.shows("Noted here.")
            await to(screen, "bay")
            await answers_the_question(screen)
            await screen.shows("Allow once · desk gets the answer")
            (berth / "go").touch()
            cable.plugged = True
            await sees((berth / "one.txt").exists, "what was allowed")
            await screen.shows("ended well", "› And good night", "Noted on the desk.")
            assert (berth / "runs").read_text() == "x"

        async def when_it_is_started_again(screen: Screen) -> None:
            await screen.type("The second file, please")
            await screen.shows("F2 to answer")
            told = []

            def is_back() -> bool:
                told.append("\n".join(screen.app.screen()))
                return "away_since" not in rows()["bay"]

            await starts_again()
            await sees(is_back, "bay to be back")
            # Its tab was not closed for a moment: the focus is where it was.
            assert not [one for one in told if "message bay" not in one]
            assert not [one for one in told if "bay left" in one]
            # The server was there all the time.
            assert not [one for one in told if "reconnected" in one]
            await sees(lambda: gone_from(screen, "F2 to answer"), "no old question")
            await screen.type("Is all well?")
            await screen.shows("› Is all well?")
            await sees(lambda: gone_from(screen, "esc esc"), "the answer")
            assert not (berth / "two.txt").exists()

        async def while_it_does_not_answer(screen: Screen) -> None:
            """What stands there stays, though the history cannot be read, and so do the
            channels of the team."""
            graphs = {one["graph_id"] for one in rows().values()}
            cable.passes.clear()
            await sees(lambda: "unreachable" in states(), "the silence")
            for graph in graphs:
                at = f"/api/sessions/topology/{graph}/channels"
                there = await asyncio.to_thread(server.get, at)
                assert "tasks" in [one["name"] for one in there]
            # As when the line of the terminal breaks at such a moment.
            await links[-1].drop()
            await screen.shows("history of bay not read")
            await to(screen, "lead")
            await screen.type("And you?")
            await screen.shows("› And you?")
            await sees(lambda: gone_from(screen, "esc esc"), "lead to answer")
            await to(screen, "bay")
            assert not gone_from(screen, "two.txt? · cancelled")
            cable.passes.set()
            await sees(lambda: "unreachable" not in states(), "desk to answer")
            await screen.type("Are you there again?")
            await screen.shows("› Are you there again?")
            await sees(lambda: gone_from(screen, "esc esc"), "the answer")

        async def answers_across_sessions(screen: Screen) -> None:
            """What another device answers leaves the queue; what a session asks of which
            nothing runs is answered from this one."""
            await screen.type("The third file, please")
            await screen.shows("F2 to answer")
            body = {"config_path": str(creatures / "bay"), "pwd": str(berth)}
            body |= {"on_node": "desk", "name": "Harbour"}
            other = server.post("/api/sessions/active/creature", body)["session_id"]
            said = {"content": "The fourth file, please", "event_id": "fourth"}
            server.post(f"/api/sessions/{other}/creatures/Harbour/input", said)

            def asked() -> dict[str, dict]:
                return {
                    one["text"]: {**one, "row": row}
                    for row in server.get("/api/sessions/open")
                    for one in row["questions"]
                    if one.get("away_at") == "desk"
                }

            def waiting() -> set[str]:
                listed = server.get("/api/sessions/open")
                return {name for row in listed for name in row["waiting"]}

            await sees(lambda: waiting() == {"bay", "Harbour"}, "both to ask")
            cable.pull()
            await sees(
                lambda: set(asked()) == {"three.txt", "four.txt"}, "both to wait"
            )
            await screen.shows("1 in another session")
            frame = {
                "type": "ui_reply",
                "event_id": asked()["three.txt"]["id"],
                "action_id": "allow_once",
                "target": "bay",
            }
            at = f"/api/sessions/{session()['session_id']}/creatures/bay/input/answers"
            server.post(at, {"answers": [frame]})
            await screen.shows("three.txt? · answered elsewhere")
            # With nothing left to answer here, the same key opens the one elsewhere.
            screen.app.inject({"key": "f2"})
            await screen.shows("Allow it to write four.txt?")
            await allows_once(screen, "Harbour")
            await sees(lambda: not asked(), "nothing to wait for an answer")
            await sees(lambda: gone_from(screen, "in another session"), "the count")
            cable.plugged = True
            for name in ("three.txt", "four.txt"):
                await sees((berth / name).exists, name)
            row = next(r for r in server.get("/api/sessions/open") if not lead_in(r))
            server.post(f"/api/sessions/open/{row['conversation_id']}/end", {})

        async def parts_from_it(screen: Screen) -> None:
            """The user disconnects the other machine and takes it back."""

            def is_there() -> bool:
                return bool(server.get("/api/lab/status")["clients"])

            await screen.type("/machines")
            await screen.shows("desk: connected", "m change one")
            screen.app.inject({"text": "m"})
            await screen.shows("Disconnect desk", "its creatures go on there")
            screen.app.inject({"key": "enter"})
            await screen.shows("desk: disconnected since")
            assert not is_there()
            screen.app.inject({"text": "m"})
            await screen.shows("Connect desk again", "Take desk off this list")
            screen.app.inject({"key": "enter"})
            await sees(is_there, "desk to be back")
            await sees(lambda: not gone_from(screen, "m change one"), "the panel")
            screen.app.inject({"key": "esc"})
            await sees(lambda: not gone_from(screen, "> message bay"), "the input")

        def lead_in(row: dict) -> bool:
            return "lead" in [one["name"] for one in row["creatures"]]

        async def starts_again() -> None:
            workers[-1].kill()
            await sees(lambda: "away_since" in rows()["bay"], "desk to be away")
            workers.append(desk.start("lab-client", *join, "--name", "desk"))

        async def works(screen: Screen) -> None:
            await screen.shows("message lead")
            screen.app.inject({"key": "ctrl+t"})
            await adds(screen)
            await while_it_is_away(screen)
            await when_it_is_started_again(screen)
            await while_it_does_not_answer(screen)
            await answers_across_sessions(screen)
            await parts_from_it(screen)
            screen.enter("/exit")

        async def loses_its_folder(screen: Screen) -> None:
            await screen.shows("message lead")
            screen.app.inject({"key": "ctrl+t"})
            await screen.shows("Settings", "tasks")
            await to(screen, "bay")
            workers[-1].kill()
            await sees(lambda: "away_since" in rows()["bay"], "desk to be away")
            berth.rename(tmp_path / "elsewhere")
            workers.append(desk.start("lab-client", *join, "--name", "desk"))
            await screen.shows("did not come back on desk")
            screen.app.inject({"key": "alt+2"})
            await screen.shows("did not come back")
            screen.app.inject({"key": "alt+1"})
            await to(screen, "lead")
            await screen.type("Then without it")
            await screen.shows("› Then without it")
            screen.enter("/exit")

        links = []

        class Link(ktui_remote.RemoteSession):
            """The line of a terminal to the server, which this test can break."""

            def __init__(self, *args) -> None:
                super().__init__(*args)
                links.append(self)

        monkeypatch.setattr(ktui_remote, "RemoteSession", Link)
        for name in ("KT_CONFIG_DIR", "KT_SESSION_DIR"):
            monkeypatch.setenv(name, host.env[name])
        monkeypatch.setenv("KT_SERVER_URL", server.url)
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        try:
            wait_until_sync(
                lambda: server.get("/api/lab/status")["clients"], what="desk to join"
            )
            body = {"config_path": str(creatures / "lead"), "pwd": str(host.work)}
            lead = server.post("/api/sessions/active/creature", body)["session_id"]
            server.post(f"/api/sessions/topology/{lead}/channels", {"name": "tasks"})
            before = session()["name"]
            with at_the_terminal(works):
                assert attach_cli(lead) == 0
            # Reached by the id of the part that does not come back.
            with at_the_terminal(loses_its_folder):
                assert attach_cli(rows()["bay"]["graph_id"]) == 0
        finally:
            for worker in workers:
                worker.kill()
