"""E2E journey: a KT that was used without accounts gets them, and loses them again.

One home and one port, four real ``kt serve`` processes after each other.

1. Without accounts: two sessions, one with a Drive, a Gem, and an agent from outside that manages KT.
2. ``KT_AUTH_MULTI_USER=true``: the server names the command that makes an
   administrator, and nothing of before runs. The person at the computer makes the first
   one on the page; the sessions and the Gem are theirs at once and the agent's key
   still opens KT. One session answers, the other one is stopped.
3. The same after a restart: what is stopped stays so.
4. Without accounts again: everything is as before. No file has moved in all that time.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

from pathlib import Path

import httpx
import pytest

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY
from kohakuterrarium.studio.sessions.live.registry import LiveSessions
from tests.e2e._kt import Kt, free_port
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

SCRIPT = [
    {"match": "say hello", "response": "Hello from before."},
    {"match": "still there", "response": "Still here."},
    {"response": "Nothing to do."},
]
COMMAND = "kt admin users add NAME --role admin"


def _ruby(folder: Path) -> Path:
    creature = folder / "ruby"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: ruby\nsystem_prompt: You help.\ntools: [{name: web_search}]\n",
        encoding="utf-8",
    )
    return creature


def _start(server, kt, creature: Path, name: str) -> None:
    start = {"config_path": str(creature), "pwd": str(kt.work), "name": name}
    server.post("/api/sessions/active/agents", start)
    assert _says(server, name, "say hello") == "Hello from before."


def _running(server) -> dict[str, dict]:
    return {row["name"]: row for row in server.get("/api/sessions/active")}


def _says(server, name: str, text: str) -> str:
    session = _running(server)[name]["session_id"]
    [creature] = server.get(f"/api/sessions/active/{session}/creatures")
    chat = f"/api/sessions/{session}/creatures/{creature['creature_id']}/chat"
    return server.post(chat, {"message": text})["response"]


def _unusable_searches(server, name: str) -> dict[str, dict]:
    """What the page is told of the web searches that lack a key or a login."""
    session = _running(server)[name]["session_id"]
    [creature] = server.get(f"/api/sessions/active/{session}/creatures")
    path = f"/api/sessions/{session}/creatures/{creature['creature_id']}/modules"
    [tool] = [m for m in server.get(path)["modules"] if m["name"] == "web_search"]
    return tool["schema"]["backend"]


def _gives_a_key_as_told(server, kt, name: str) -> None:
    """The page hears the command, not the folder; with the folder it works anywhere."""
    told = _unusable_searches(server, name)
    assert "kt login codex --home-dir FOLDER" in told["disabled_values"]["codex"]
    assert str(kt.home) not in str(told).replace("\\\\", "\\")
    command = told["disabled_reasons"]["deepseek"]["command"]
    assert command.endswith(" --home-dir FOLDER")
    folder = kt.env.pop("KT_CONFIG_DIR")
    _, *words = command.removesuffix("FOLDER").split()
    made = kt.run(*words, folder, "not-a-key")
    kt.env["KT_CONFIG_DIR"] = folder
    assert made.returncode == 0, made.stderr
    assert "deepseek" not in _unusable_searches(server, name)["disabled_values"]


def _drives(server, name: str) -> list[tuple[str, str]]:
    session = _running(server)[name]["session_id"]
    drives = server.get(f"/api/sessions/{session}/drives")["drives"]
    return [(drive["title"], drive["status"]) for drive in drives]


def _joined_and_divided(server, one: str, other: str) -> None:
    ids = [_running(server)[name]["session_id"] for name in (one, other)]
    server.post(f"/api/sessions/topology/{ids[0]}/merge/{ids[1]}?channel=cord", {})
    [joined] = {row["session_id"] for row in _running(server).values()} & set(ids)
    path = f"/api/sessions/topology/{joined}/channels/cord"
    assert server.http.delete(path).is_success


def _live(kt) -> dict[str, dict]:
    """What KT knows to be running, by the names of the files."""
    live = LiveSessions(kt.home / "kt" / "runtime" / "live.kvault")
    rows = {Path(row["path"]).name: row for row in live.rows()}
    live.close()
    return rows


def _as_an_older_kt_left_it(kt) -> int:
    """List what was joined as still running, as KT 2.2.7 did; how many there are."""
    rows = _live(kt)
    row = next(iter(rows.values()))
    live = LiveSessions(kt.home / "kt" / "runtime" / "live.kvault")
    left = [
        path
        for path in kt.sessions(".kohakutr")
        if path.name not in rows and _successor(path)
    ]
    for path in left:
        live.add(
            path,
            session_id=path.stem,
            session_dir=row["session_dir"],
            boot_id=row["boot_id"],
            server=row["server"],
        )
    live.close()
    return len(left)


def _successor(path) -> bool:
    return bool(read_session_meta(path, keys=(SUCCESSOR_KEY,)))


def _failed(server) -> list[str]:
    """The sessions a page offers to try again."""
    state = server.get("/api/sessions/restore-state")
    return [row["failed"] for row in state["rows"] if row["failed"]]


def _gem_rests(server) -> dict:
    [gem] = server.get("/api/gems")
    assert gem["name"] == "Ruby"
    path = f"/api/gems/{gem['id']}"
    wait_until_sync(
        lambda: server.get(f"{path}/diary")["entries"]
        and server.get(path)["state"] != "working",
        what="the wake of the Gems to end",
        timeout=60,
    )
    return gem


def _agent_joins(server) -> str:
    """An agent from outside manages this KT from now on; its key."""
    code = server.post("/api/symbionts/invitations", {})["code"]
    return server.post("/api/link/join", {"code": code, "name": "claude"})["key"]


def _agent(server, key: str, verb: str, **body) -> dict:
    """What the agent with that key is answered."""
    answer = httpx.post(
        f"{server.url}/api/link/call",
        json={"verb": verb, "body": body},
        headers={"X-KT-Link-Key": key},
        timeout=60,
    )
    assert answer.is_success, answer.text
    return answer.json()


def _kept(kt) -> set[str]:
    """The files of the sessions, the Gem and the agent from before."""
    found = kt.sessions(".kohakutr")
    found += [
        path for name in ("gem.json", "symbiont.json") for path in kt.sessions(name)
    ]
    return {path.relative_to(kt.home).as_posix() for path in found}


@pytest.mark.parametrize("process", ["separate", "same"])
def test_accounts_are_switched_on_and_off_again(tmp_path, browser, process):
    creature = _ruby(tmp_path)
    kt = Kt(tmp_path / "home", SCRIPT)
    kt.env["KT_NODE_PROCESS"] = process
    port = free_port()

    with kt.serve(port=port) as server:
        for name in ("first", "second"):
            _start(server, kt, creature, name)
        drive = {"kind": "generic", "title": "watch deploy", "spec": {}}
        _gives_a_key_as_told(server, kt, "first")
        session = _running(server)["first"]["session_id"]
        server.post(f"/api/sessions/{session}/drives", drive)
        assert _drives(server, "first") == [("watch deploy", "active")]
        server.post("/api/gems", {"name": "Ruby", "creature": str(creature)})
        gem = _gem_rests(server)
        key = _agent_joins(server)
        before = _kept(kt)
    assert len(before) >= 5

    def agent_sees(server) -> str:
        return _agent(server, key, "call", tool="kt_look", args={})["text"]

    kt.env["KT_AUTH_MULTI_USER"] = "true"
    account = {"username": "mira", "password": "garden-pass-1"}
    with kt.serve(port=port) as server:
        assert COMMAND in server.said()
        assert server.http.get("/api/sessions/active").status_code == 401
        page = browser.new_page(locale="en-US")
        page.goto(server.url)
        page.locator("[data-test=login-first-admin]").wait_for(timeout=30_000)
        page.locator("[data-test=login-username]").fill(account["username"])
        page.locator("[data-test=login-password]").fill(account["password"])
        page.locator("[data-test=login-submit]").click()
        page.locator("[data-test=login-pane]").wait_for(state="detached")
        again = server.http.post("/api/auth/first-admin", json=account)
        assert again.status_code == 404
        page.close()

        server.post("/api/auth/login", account)
        # On the page the new administrator sees first, none of the two is cut off: what
        # is not in the list of open sessions yet is on its way.
        rows = server.get("/api/sessions", refresh="true")["sessions"]
        opened = {row["saved_name"] for row in server.get("/api/sessions/open")}
        told = {r["title"]: r["stop_reason"] for r in rows if r["name"] not in opened}
        assert {told.get(name, "coming") for name in ("first", "second")} == {"coming"}
        wait_until_sync(
            lambda: {"first", "second"} <= set(_running(server)),
            what="the sessions of before to come back",
            timeout=60,
        )
        assert _says(server, "first", "are you still there") == "Still here."
        assert _drives(server, "first") == [("watch deploy", "active")]
        assert _gem_rests(server)["id"] == gem["id"]
        seen = agent_sees(server)
        assert "first" in seen and "second" in seen
        stopped = _running(server)["second"]["session_id"]
        assert server.http.delete(f"/api/sessions/active/{stopped}").is_success
        listed = server.get("/api/sessions", limit=20)["sessions"]
        assert len(listed) == 3

    with kt.serve(port=port) as server:
        server.post("/api/auth/login", account)
        wait_until_sync(lambda: "first" in _running(server), what="first", timeout=60)
        assert "second" not in _running(server)
        assert _gem_rests(server)["id"] == gem["id"]

    del kt.env["KT_AUTH_MULTI_USER"]
    with kt.serve(port=port) as server:
        wait_until_sync(lambda: "first" in _running(server), what="first", timeout=60)
        assert "second" not in _running(server)
        assert _says(server, "first", "are you still there") == "Still here."
        assert _drives(server, "first") == [("watch deploy", "active")]
        assert _gem_rests(server)["id"] == gem["id"]
        assert "first" in agent_sees(server)
    assert _kept(kt) == before


@pytest.mark.parametrize("process", ["separate", "same"])
def test_who_works_already_is_made_administrator(tmp_path, process):
    """What ran before there were accounts comes to one whose own session runs on.

    ``kt admin migrate`` moves the files to the account; everything runs again there.
    """
    creature = _ruby(tmp_path)
    kt = Kt(tmp_path / "home", SCRIPT)
    kt.env["KT_NODE_PROCESS"] = process
    port = free_port()
    with kt.serve(port=port) as server:
        for name in ("one", "other"):
            _start(server, kt, creature, name)
        _joined_and_divided(server, "one", "other")
        server.post("/api/projects", {"path": str(kt.work), "name": "My work"})
        server.post("/api/gems", {"name": "Ruby", "creature": str(creature)})
        gem = _gem_rests(server)
        key = _agent_joins(server)
        _agent(server, key, "listen", channel="one", on=True)
    assert _as_an_older_kt_left_it(kt) == 2

    kt.env.update(KT_AUTH_MULTI_USER="true", KT_AUTH_REGISTRATION="open")
    with kt.serve(port=port) as server:
        account = {"username": "mira", "password": "garden-pass-1"}
        server.post("/api/auth/register", account)
        _start(server, kt, creature, "own")
        own = _running(server)["own"]["session_id"]
        assert set(_running(server)) == {"own"}
        # The line of the console works in a terminal that knows nothing of the folder.
        *_, told = (row for row in server.said().splitlines() if COMMAND in row)
        where = told.partition(COMMAND)[2].split()
        folder = kt.env.pop("KT_CONFIG_DIR")
        made = kt.run("admin", "users", "grant", "mira", *where)
        kt.env["KT_CONFIG_DIR"] = folder
        assert made.returncode == 0, made.stderr
        wait_until_sync(
            lambda: {"one", "other"} <= set(_running(server))
            and not server.get("/api/sessions/restore-state")["running"],
            what="the sessions of before to come to the administrator",
            timeout=60,
        )
        state = server.get("/api/sessions/restore-state")
        assert sorted(one["status"] for one in state["outcomes"]) == [
            *["merged"] * 2,
            *["restored"] * 2,
        ]
        assert _failed(server) == []
        assert _running(server)["own"]["session_id"] == own
        assert _says(server, "one", "are you still there") == "Still here."
        _gem_rests(server)
        [project] = server.get("/api/projects")["projects"]
        assert project["running_count"] == 3
        listed = server.get("/api/sessions", project=project["id"])["total"]
        assert project["session_count"] == listed >= 3
        migrate = "admin", "migrate", "--from-shared-state", "--to-user", "mira"
        opened = [Path(row["path"]) for row in _live(kt).values()]
        early = kt.run(*migrate)
        assert (early.returncode, early.stderr) == (1, "")
        assert all(path.is_file() for path in opened), "what is open stays"
    assert _as_an_older_kt_left_it(kt) == 2

    names = sorted(path.name for path in kt.sessions(".kohakutr"))
    assert len(names) == len({*names})
    moved = kt.run(*migrate)
    assert moved.returncode == 0, moved.stderr
    with kt.serve(port=port) as server:
        server.post("/api/auth/login", account)
        wait_until_sync(
            lambda: not server.get("/api/sessions/restore-state")["running"],
            what="the sessions to come back under their new place",
            timeout=60,
        )
        running = [row["name"] for row in server.get("/api/sessions/active")]
        assert sorted({*running} - {"Ruby"}) == ["one", "other", "own"]
        assert len(running) == len({*running}), "what was joined came back twice"
        assert _failed(server) == []
        heard = _agent(server, key, "wait", cursor={"seq": 0})["cursor"]
        assert _says(server, "one", "are you still there") == "Still here."
        news = _agent(server, key, "wait", cursor=heard, timeout=30)["messages"]
        assert "Still here." in str(news), "the agent still listens to it"
        assert _gem_rests(server)["id"] == gem["id"]
        [project] = server.get("/api/projects")["projects"]
        assert (project["name"], project["saved"]) == ("My work", True)
    kept = kt.sessions(".kohakutr")
    assert sorted(path.name for path in kept) == names, "nobody began a new one"
    assert len({path.parent for path in kept}) == 1
