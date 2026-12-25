"""E2E journey: a person who only uses ktui works with an agent from outside KT.

Their session runs in ktui itself. Asked for an agent, ktui lets the session go on in the KT
server, which it starts, and shows it again there; while that server cannot start, the session
goes on in ktui, which says so. The agent runs the line it is given, asks,
and gets its answer from ktui. The server is a real process of its own. `kt resume` shows the
session from there while it runs, a script's task is done there, and `kt web` opens the page
of that server instead of starting another one. Once it has ended,
the session is resumed without one, and what the agent asked last still stands there.
"""

import asyncio
import re
import sys
import webbrowser
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, free_port, wait_until_free
from tests.helpers.managers.outside_agent import Machine
from tests.helpers.waiting import wait_until

pytest.importorskip("kohakutui")

from kohakuterrarium.cli import main
from kohakuterrarium.cli.entry.follow import run_and_follow  # noqa: E402
from kohakuterrarium.cli.resume import there as resume_there  # noqa: E402
from kohakuterrarium.cli.resume.resume import resume_cli  # noqa: E402
from kohakuterrarium.cli.run.run import run_agent_cli  # noqa: E402
from kohakuterrarium.terminal.ktui.asked import interactions  # noqa: E402
from tests.e2e._terminal import Screen, at_the_terminal  # noqa: E402

pytestmark = pytest.mark.timeout(240)


def test_an_agent_is_invited_from_a_session_in_ktui_itself(
    tmp_path, monkeypatch, capsys
):
    kt = Kt(tmp_path / "home", ["Noted here."] * 9)
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    port = free_port()
    for name, value in kt.env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("KT_HTTP_PORT", str(port))
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    kt.env["KT_HTTP_PORT"] = str(port)
    monkeypatch.chdir(kt.work)
    alice = kt.work / "alice"
    alice.mkdir()
    (alice / "config.yaml").write_text(
        "name: alice\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    agent = Machine(tmp_path / "agent")

    begins = resume_there.server_for_daemon

    def does_not_start():
        monkeypatch.setattr(resume_there, "server_for_daemon", begins)
        raise RuntimeError("the KT server did not start")

    monkeypatch.setattr(resume_there, "server_for_daemon", does_not_start)

    async def is_put_off(screen: Screen) -> None:
        await screen.shows("message alice")
        await screen.type("remember the harbour")
        await screen.shows("OK")
        await asks_for_an_agent(screen)

    async def tries_again(screen: Screen) -> None:
        await screen.shows("remember the harbour", "The KT server did not take it")
        await asks_for_an_agent(screen)

    async def asks_for_an_agent(screen: Screen) -> None:
        await screen.type("/invite")
        await into_this_session(screen)
        await screen.shows("Go on there", "kt attach comes back")
        screen.app.inject({"key": "enter"})

    async def into_this_session(screen: Screen) -> None:
        await screen.shows("Come into this session")
        screen.app.inject({"key": "down"})
        screen.app.inject({"key": "enter"})

    async def works_with_it(screen: Screen) -> None:
        # The list of agents opens by itself, over the session as it was.
        await screen.shows("remember the harbour")
        await into_this_session(screen)
        await screen.shows("What may it do in this session?")
        screen.app.inject({"key": "enter"})
        await screen.shows("kt-link join")
        shown = "\n".join(screen.app.screen())
        code, at = re.search(r"kt-link join (\S+) --at (http://\S+)", shown).groups()
        assert at.endswith(f":{port}")
        done, said = await agent.run("join", code, "--at", at, "--name", "Codex")
        assert done == 0, said
        # The card with the line closes once it was used.
        await wait_until(
            lambda: "kt-link join" not in "\n".join(screen.app.screen()),
            what="the invitation to close",
        )
        await agent.run("ask", "user", "Is the harbour ready?")
        await screen.shows("Is the harbour ready?")
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        screen.app.inject({"key": "f2"})
        await screen.shows("1 Yes")
        screen.app.inject({"text": "1"})
        assert "yes" in (await agent.run("wait", "--for", "30"))[1]
        await agent.run("ask", "user", "Is the pier long?")
        await screen.shows("Is the pier long?")
        screen.enter("/exit")

    async def finds_the_question(screen: Screen) -> None:
        await screen.shows("remember the harbour", "Is the pier long?", "Codex")
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        screen.app.inject({"key": "f2"})
        await screen.shows("1 Yes")
        screen.app.inject({"text": "1"})
        await wait_until(
            lambda: "Is the pier long?" not in "\n".join(screen.app.screen()),
            what="the answered question to go",
        )
        screen.enter("/exit")

    async def looks_again(screen: Screen) -> None:
        await screen.shows("remember the harbour", "Is the pier long?")
        screen.enter("/exit")

    def start() -> int:
        return run_agent_cli(
            str(alice), "INFO", session="__auto__", io_mode="ktui", log_stderr="off"
        )

    try:
        with at_the_terminal(is_put_off, tries_again, works_with_it):
            assert run_and_follow(start) == 0
        # It goes on without the terminal, as one session.
        listed = kt.run("link", "list")
        assert "Codex" in listed.stdout, listed.stdout + listed.stderr
        files = Path(kt.env["KT_SESSION_DIR"]).glob("*.kohakutr*")
        [file] = [one for one in files if one.suffix in (".kohakutr", ".kohakutr-v4")]
        # Resumed while the server has it, it is shown from there.
        with at_the_terminal(looks_again):
            assert resume_cli(file.stem, None, "INFO", io_mode="ktui") == 0
        assert f":{port}" in capsys.readouterr().err
        done = kt.run("resume", file.stem, "--task", "go on")
        assert (done.returncode, done.stdout) == (0, "Noted here.\n"), done.stderr
        monkeypatch.setattr(webbrowser, "open", lambda url: True)
        monkeypatch.setattr("sys.argv", ["kt", "web"])
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert main() == 0
        assert f"http://127.0.0.1:{port}" in capsys.readouterr().out
        assert "Codex" in kt.run("link", "list").stdout
    finally:
        kt.run("serve", "stop")
    wait_until_free(file)
    with at_the_terminal(finds_the_question):
        assert resume_cli(file.stem, None, "INFO", io_mode="ktui") == 0
