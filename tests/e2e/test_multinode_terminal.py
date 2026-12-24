"""E2E journey: a person in a terminal of the host works with a session that a worker has.

The host and the worker are real ``kt`` processes with homes of their own. ktui runs in
this process on emulated screens, everything it shows comes from the server. The person sees
the session with its machine, goes on with it there from ktui, from ``kt resume`` and with
``kt attach``, and renames it. In the launcher a
saved session is deleted and one that runs is stopped. While the machine is away, or no KT runs, one sentence says so,
and the session can go on on the host instead. Where a folder is gone, another one is asked
for, and only who worked there moves.
"""

import asyncio
import shutil
import sys
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, Server, free_port
from tests.helpers.waiting import finish_within, wait_until, wait_until_sync

pytest.importorskip("kohakutui")

from kohakutui import App  # noqa: E402

from kohakuterrarium.builtins.ktui import launcher  # noqa: E402
from kohakuterrarium.builtins.ktui import shell as ktui_shell  # noqa: E402
from kohakuterrarium.cli.resume import resume_cli  # noqa: E402
from kohakuterrarium.terrarium.engine.cli.ktui_remote import attach_cli  # noqa: E402

pytestmark = pytest.mark.timeout(300)

TOKEN = "for-this-test"
TITLE = "Harbour plan"


class Screen:
    """An emulated terminal and the person before it."""

    def __init__(self, app: App) -> None:
        self.app = app

    def __contains__(self, words: str) -> bool:
        return words in "\n".join((*self.app.history(), *self.app.screen()))

    async def shows(self, *words: str) -> None:
        for one in words:
            try:
                await wait_until(lambda: one in self, what=repr(one), timeout=40)
            except AssertionError as late:
                raise AssertionError(
                    f"{late}, on the screen: {self.app.screen()}"
                ) from late

    async def type(self, text: str) -> None:
        self.enter(text)
        # The composer takes typed text at the pace of a person.
        await asyncio.sleep(0.05 + 0.012 * len(text))

    def enter(self, text: str) -> None:
        """Type what ends this screen."""
        self.app.inject({"text": text}, {"key": "enter"})


@contextmanager
def _at_the_terminal(*sittings: Callable[[Screen], Awaitable[None]]):
    """Each screen that ktui opens is used by the next of ``sittings``."""
    left, ran = list(sittings), []

    def terminal(**given) -> App:
        app = App(backend="test", size=(110, 32), **given)
        ran.append(asyncio.ensure_future(left.pop(0)(Screen(app))))
        return app

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ktui_shell, "App", terminal)
        patch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
        yield
    assert not left
    for sitting in ran:
        sitting.result()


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
        # From the section of what runs to that of what is saved.
        screen.app.inject({"key": "left"}, {"key": "down"}, {"key": "right"})
        await screen.shows("nothing said yet")
        rows = "\n".join(screen.app.screen())
        if rows.index(other) < rows.index(wanted):
            screen.app.inject({"key": "down"})
        screen.app.inject({"key": "enter"})
        await screen.shows("rename", "‹ back")

    async def renames_and_deletes(app: App) -> None:
        screen = Screen(app)
        await screen.shows("recent", "on desk")
        await saved(screen, TITLE, "nothing said yet")
        app.inject({"key": "down"}, {"key": "enter"})
        await screen.shows("New title")
        await screen.type("Pier plan")
        await screen.shows("renamed: Pier plan", "type to search")
        await saved(screen, "nothing said yet", "Pier plan")
        app.inject({"key": "down"}, {"key": "down"}, {"key": "enter"})
        await screen.shows("This cannot be undone.")
        app.inject({"key": "left"}, {"key": "enter"})
        await screen.shows("deleted ", "running    1", "recent     1")
        app.inject({"key": "esc"})

    async def stops(app: App) -> None:
        screen = Screen(app)
        await screen.shows("Pier plan", "running    1")
        app.inject({"key": "enter"})
        await screen.shows("attach", "‹ back")
        app.inject({"key": "down"}, {"key": "enter"})
        # Nobody works in it, so nothing is asked.
        await screen.shows("stopped Pier plan")

        def listed_again() -> bool:
            rows = "\n".join(app.screen())
            return "type to search" in rows and "running    1" not in rows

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
            [row] = [line for line in listed.stdout.splitlines() if TITLE in line]
            assert row.endswith("on desk"), listed.stdout
            assert homes(server) == {solo: "_host"}

            with _at_the_terminal(from_another_session, asks):
                assert attach_cli("solo") == 0
            assert homes(server) == {solo: "_host", bay: "desk"}
            with _at_the_terminal(reads):
                assert attach_cli(TITLE) == 0
            [solo_file] = (host.home / "sessions").glob("solo*.kohakutr")
            with _at_the_terminal(from_another_session, reads):
                assert attach_cli(solo_file.stem) == 0
            stop(server, bay)
            with _at_the_terminal(reads):
                assert resume_cli(TITLE, None, "INFO") == 0
            assert homes(server)[bay] == "desk"

            async def in_the_launcher(person: Callable[[App], Awaitable[None]]) -> None:
                app = App(backend="test", size=(110, 32), interrupt="event")
                opened = asyncio.ensure_future(launcher.launch(server.url, app))
                try:
                    await person(app)
                    assert await finish_within(opened, "the launcher", 40) is None
                finally:
                    # A person who gave up leaves no open screen that holds the test.
                    app.stop()
                    opened.cancel()

            asyncio.run(in_the_launcher(renames_and_deletes))
            [running] = server.get("/api/sessions/active")
            assert running["name"] == "Pier plan"
            asyncio.run(in_the_launcher(stops))
            assert homes(server) == {}
            idle = host.run("attach", "Pier plan")
            assert idle.returncode == 1 and f"kt resume {bay}" in idle.stderr
        finally:
            worker.kill()
        wait_until_sync(lambda: not machines(server), what="desk to be away")
        away = host.run("resume", "Pier plan")
        assert away.returncode == 1
        assert '"Pier plan" is on desk, which is ' in away.stdout
        assert "once desk is back" in away.stdout
        assert 'kt resume "Pier plan" --here' in away.stdout
        assert homes(server) == {}

    off = host.run("resume", "Pier plan")
    assert off.returncode == 1 and "only a running KT reaches desk" in off.stdout
    here = host.run("resume", "Pier plan", "--here", "--pwd", ".", lines="Hello\n")
    assert here.returncode == 0 and "Noted here." in here.stdout, here.stderr
    [row] = [
        line for line in host.run("resume").stdout.splitlines() if "Pier plan" in line
    ]
    assert "on desk" not in row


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
            with _at_the_terminal(leaves):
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
