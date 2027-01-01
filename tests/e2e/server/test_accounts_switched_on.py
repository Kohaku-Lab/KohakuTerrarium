"""E2E journey: a KT that was used without accounts gets them, and loses them again.

One home and one port, four real ``kt serve`` processes after each other.

1. Without accounts: two sessions, one with a Drive, a Gem, and an agent from outside that manages KT.
2. ``KT_AUTH_MULTI_USER=true``: the server names the command that makes an
   administrator, and nothing of before runs. The person at the computer makes the first
   one on the page; the sessions and the Gem are theirs at once and the agent's key
   still opens KT. One session answers, the other one is stopped.
3. The same after a restart: what is stopped stays so.
4. Without accounts again: everything is as before. No file has moved in all that time.

The page does the same while the server runs, with a machine that is connected.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import contextlib
import json
import os
from pathlib import Path

import httpx
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.studio.sessions.live.registry import LiveSessions
from tests.e2e._kt import Kt, free_port
from tests.helpers.network.ports import OWN_CONNECTIONS
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

SCRIPT = [
    {"match": "say hello", "response": "Hello from before."},
    {"match": "still there", "response": "Still here."},
    {"response": "Nothing to do."},
]
COMMAND = "kt admin users add NAME --role admin"
MARKS = "/api/sessions/marks"
LARGE = 20_000_000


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


def _gem_rests(server, name: str = "Ruby") -> dict:
    [gem] = server.get("/api/gems")
    assert gem["name"] == name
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
        pinned = {"names": ["one"], "pinned": True}
        assert server.http.put(MARKS, json=pinned).is_success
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
        assert server.get(MARKS)["pinned"] == pinned["names"]
    kept = kt.sessions(".kohakutr")
    assert sorted(path.name for path in kept) == names, "nobody began a new one"
    assert len({path.parent for path in kept}) == 1


def _pair(folder: Path, creature: Path) -> Path:
    recipe = folder / "pair"
    recipe.mkdir()
    member = os.path.relpath(creature, recipe).replace("\\", "/")
    (recipe / "terrarium.yaml").write_text(
        "terrarium:\n  name: pair\n  creatures:\n"
        f"    - {{ name: gamma, base_config: '{member}' }}\n"
        f"    - {{ name: delta, base_config: '{member}' }}\n",
        encoding="utf-8",
    )
    return recipe


def _lab() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """What the server and the machine ``desk`` are started with to find each other."""
    door, token = f"127.0.0.1:{free_port()}", ("--token", "for-this-test")
    lab = ("--mode", "lab-host", "--lab-token", token[1], "--lab-bind", door)
    return lab, ("lab-client", "--host", f"ws://{door}", *token, "--name", "desk")


class _Person:
    """Somebody with a login of their own at one server."""

    def __init__(self, server, name: str) -> None:
        self.account = {"username": name, "password": f"{name}-pass-1"}
        self.http = httpx.Client(
            base_url=server.url, timeout=60, limits=OWN_CONNECTIONS
        )

    def signs_in(self) -> "_Person":
        self.http.post("/api/auth/login", json=self.account).raise_for_status()
        return self

    def get(self, path: str, **params):
        answer = self.http.get(path, params=params)
        assert answer.is_success, answer.text
        return answer.json()

    def post(self, path: str, body: dict):
        answer = self.http.post(path, json=body)
        assert answer.is_success, answer.text
        return answer.json()

    def saved(self) -> list[dict]:
        return self.get("/api/sessions", refresh="true")["sessions"]


def _commands(person: _Person) -> set[str]:
    """What the only creature of ``person`` offers after a slash."""
    [session] = person.get("/api/sessions/active")
    session = session["session_id"]
    [creature] = person.get(f"/api/sessions/active/{session}/creatures")
    path = f"/api/sessions/{session}/creatures/{creature['creature_id']}"
    told = person.get(f"{path}/command-inventory")
    return {command["name"] for command in told["commands"]}


# The server is slow to say how it takes logins, and ``knowsLogins`` tells when it has.
SLOW_TO_SAY = """
const ask = window.fetch
window.fetch = async (...asked) => {
  const late = String(asked[0]).includes("/api/auth/capabilities")
  if (late) await new Promise((go) => setTimeout(go, 700))
  const answer = await ask(...asked)
  if (late) window.knowsLogins = true
  return answer
}
"""


def _the_page_says(browser, server, person: _Person, password: str) -> str:
    """What the login of the page answers to ``person`` with ``password``.

    No form comes before the page knows which one: what is typed into one that is
    replaced would be gone.
    """
    page = browser.new_page(locale="en-US")
    page.add_init_script(SLOW_TO_SAY)
    page.goto(server.url)
    page.locator("[data-test=login-username]").wait_for()
    assert page.evaluate("window.knowsLogins")
    page.locator("[data-test=login-username]").fill(person.account["username"])
    page.locator("[data-test=login-password]").fill(password)
    page.locator("[data-test=login-submit]").click()
    said = page.locator("[data-test=login-pane] [role=alert]").inner_text()
    page.close()
    return said


def test_three_people_share_one_server(tmp_path, browser):
    """An administrator, one who may do everything and a limited one.

    A machine that came before there was an administrator waits for them. Each sees and
    counts the own sessions only, also what came back after a restart; a team is saved
    with its owner. Each does everything with the own sessions, the log of the server is
    the administrator's. Who forgot the password gets a new one; who leaves leaves a
    folder the administrator is told of. A copy of a session goes to somebody by name.
    A Gems lives by the clock of its browser. The limited one is offered no closed
    command, and reads that the account is off when it is.
    """
    creature = _ruby(tmp_path)
    recipe = _pair(tmp_path, creature)
    kt = Kt(tmp_path / "home", SCRIPT)
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    desk = Kt(tmp_path / "desk", SCRIPT)
    port, (lab, join) = free_port(), _lab()

    with kt.serve(*lab, port=port) as server:
        ada, mira, jo = (_Person(server, name) for name in ("ada", "mira", "jo"))
        with desk.start(*join) as machine:
            wait_until_sync(
                lambda: "no administrator yet" in machine.said(),
                what="the machine to be told that it has to wait",
                timeout=60,
            )
            ada.post("/api/auth/first-admin", ada.account)
            ada.signs_in()
            wait_until_sync(
                lambda: ada.get("/api/lab/status")["clients"],
                what="the machine to join the administrator",
                timeout=60,
            )
            assert machine.process.poll() is None
        ada.post("/api/auth/users", mira.account)
        limited = ada.post("/api/auth/users", {**jo.account, "kind": "limited"})["user"]
        mira.signs_in(), jo.signs_in()

        team = {"config_path": str(recipe), "pwd": str(kt.work), "name": "pair"}
        mira.post("/api/sessions/active/terrariums", team)
        [row] = mira.saved()
        assert row["agents"] == ["gamma", "delta"]
        assert ada.saved() == jo.saved() == []
        assert mira.get("/api/sessions/disk-usage")["count"] == 1
        assert ada.get("/api/sessions/disk-usage")["count"] == 0

        new = {"name": "Opal", "creature": str(creature)}
        gem = ada.post("/api/gems", {**new, "page_zone": "Pacific/Kiritimati"})
        assert gem["utc_offset"] == 14 * 60
        _switched_off_and_on(kt, server, ada, mira, creature)

        own = Path(jo.get("/api/auth/access")["folders"][0]["path"])
        mine = {"config_path": str(_ruby(own)), "pwd": str(own), "name": "jo's"}
        jo.post("/api/sessions/active/agents", mine)
        offered = _commands(jo)
        assert "clear" in offered and "env" not in offered

        _drives_of_their_own(mira)
        _servers_of_their_own(ada, mira)
        _the_log_is_for_administrators(server, ada, mira)
        _a_new_password(browser, server, ada, mira)
        _whom_to_ask(browser, server, ada)
        _gives_a_copy_and_leaves(browser, server, mira, jo)

        path = f"/api/auth/users/{limited['id']}"
        assert ada.http.patch(path, json={"is_active": False}).is_success
        password = jo.account["password"]
        assert "switched off" in _the_page_says(browser, server, jo, password)
        assert "switched off" not in _the_page_says(browser, server, jo, "a guess")
        assert ada.http.patch(path, json={"is_active": True}).is_success

    with kt.serve(*lab, port=port) as server:
        ada.http.base_url = mira.http.base_url = server.url
        ada.signs_in(), mira.signs_in()
        wait_until_sync(
            lambda: "pair" in {row["name"] for row in mira.get("/api/sessions/active")},
            what="the team to come back to its owner",
            timeout=60,
        )
        assert _state_paths(ada) == set()
        [came_back] = _state_paths(mira)
        refused = ada.http.post(
            "/api/sessions/restore-state/dismiss", json={"path": came_back}
        )
        assert refused.status_code == 404
        assert _state_paths(mira) == {came_back}

        assert ada.http.delete(path).is_success
        assert mira.http.get("/api/auth/users/space").status_code == 403
        folders = ada.get("/api/auth/users/space")["accounts"]
        [hers] = [row["folder"] for row in folders if row["username"] == "mira"]
        (Path(hers) / "large.bin").write_bytes(bytes(LARGE))
        rows = ada.get("/api/auth/users/space")["accounts"]
        space = {row["username"]: row for row in rows}
        assert rows[0]["username"] == "mira"
        assert space["mira"]["bytes"] > LARGE > space[None]["bytes"] > 0
        assert Path(space[None]["folder"]).is_dir()


def _drives_of_their_own(person: _Person) -> None:
    """``person``, no administrator, makes, reads and ends a Drive in the own session."""
    session = person.get("/api/sessions/active")[0]["session_id"]
    path = f"/api/sessions/{session}/drives"
    body = {"kind": "generic", "title": "water the garden", "spec": {}}
    made = person.post(path, body)
    one = f"{path}/{made['drive_id']}"
    assert person.get(f"{one}/audit")
    end = {"target_status": "cancelled", "expected_revision": made["revision"]}
    assert person.post(f"{one}/transition", end)["status"] == "cancelled"
    elsewhere = person.http.post("/api/sessions/none/drives", json=body)
    assert elsewhere.status_code == 404


def _servers_of_their_own(ada: _Person, mira: _Person) -> None:
    """``mira`` gives MCP servers to the own project, not to everybody's creatures."""
    session = mira.get("/api/sessions/active")[0]["session_id"]
    creature = mira.get(f"/api/sessions/active/{session}/creatures")[0]["creature_id"]
    path = f"/api/sessions/{session}/creatures/{creature}/mcp"
    choices = mira.get(path)
    assert choices["for_whom"] == ["creature", "session", "project"]
    body = {"servers": [{"name": "notes", "command": "no-such-program"}]}
    everyone = mira.http.post(path, json={**body, "whose": "everyone"})
    assert everyone.status_code == 403
    mira.post(path, {**body, "whose": "project"})
    move = {"whose": "project", "to": "everyone"}
    assert mira.http.put(f"{path}/notes", json=move).status_code == 403
    projects = f"/api/projects/{choices['project']['id']}/mcp"
    assert [one["name"] for one in mira.get(projects)["servers"]] == ["notes"]
    assert "notes" not in ada.http.get(projects).text


def _log_sources(server, person: _Person) -> set[str]:
    """Whose lines ``person`` is sent of the log."""
    cookies = "; ".join(
        f"{name}={value}" for name, value in person.http.cookies.items()
    )
    address = f"{server.url.replace('http', 'ws', 1)}/ws/logs"
    sources = set()
    with connect(address, additional_headers={"Cookie": cookies}) as log:
        with contextlib.suppress(TimeoutError):
            while "server" not in sources:
                sources.add(json.loads(log.recv(timeout=3))["source"])
    return sources


def _the_log_is_for_administrators(server, ada: _Person, mira: _Person) -> None:
    assert "server" in _log_sources(server, ada)
    assert "server" not in _log_sources(server, mira)


def _a_new_password(browser, server, ada: _Person, mira: _Person) -> None:
    """The page says whom to ask, and what the administrator sets is the only one."""
    [account] = [
        u for u in ada.get("/api/auth/users")["users"] if u["username"] == "mira"
    ]
    page = browser.new_page(locale="en-US")
    page.goto(f"{server.url}/#invite=old")
    page.locator("[data-test=login-closed]").wait_for(timeout=30_000)
    assert "invitation" in page.locator("[data-test=login-closed]").inner_text()
    page.locator("[data-test=login-username]").fill("mira")
    page.locator("[data-test=login-password]").fill("what was it")
    assert not page.locator("[data-test=login-forgot]").count()
    page.locator("[data-test=login-submit]").click()
    page.locator("[data-test=login-forgot]").wait_for()
    running = set(_running(mira))
    new = {"password": "roses-pass-2"}
    path = f"/api/auth/users/{account['id']}"
    assert mira.http.patch(path, json=new).status_code == 403
    assert ada.http.patch(path, json=new).is_success
    assert mira.http.get("/api/sessions/active").status_code == 401
    old = mira.http.post("/api/auth/login", json=mira.account)
    assert old.status_code == 401
    mira.account.update(new)
    page.locator("[data-test=login-password]").fill(new["password"])
    page.locator("[data-test=login-submit]").click()
    page.locator("[data-test=login-pane]").wait_for(state="detached")
    page.close()
    assert set(_running(mira.signs_in())) == running


def _page_of(browser, server, person: _Person):
    """A new browser in which ``person`` has logged in."""
    page = browser.new_context(locale="en-US").new_page()
    page.goto(server.url)
    _enters(page, person)
    return page


def _enters(page, person: _Person) -> None:
    for field, text in person.account.items():
        page.locator(f"[data-test=login-{field}]").fill(text)
    page.locator("[data-test=login-submit]").click()
    page.locator("[data-test=login-pane]").wait_for(state="detached")


def _whom_to_ask(browser, server, ada: _Person) -> None:
    """The administrator writes their name into a field, and the login shows it."""
    page = _page_of(browser, server, ada)
    page.locator("[data-test=rail-admin]").click()
    page.get_by_role("tab", name="Security").click()
    page.locator("[data-test=contact-text]").fill("Ada, kitchen table")
    page.locator("[data-test=contact-save]").click()
    page.locator("[data-test=contact-save]:disabled:not(.is-loading)").wait_for()
    page.context.close()


def _gives_a_copy_and_leaves(browser, server, mira: _Person, jo: _Person) -> None:
    """``mira`` gives a session to ``jo``, takes a new password and logs out in the page.

    The copy is ``jo``'s, who is told of it; the other browser of ``mira`` is asked for the password, and
    what she typed and did not send is not left in the first one.
    """
    session = _running(mira)["pair"]["session_id"]
    gamma = f"/api/sessions/{session}/creatures/gamma/chat"
    mira.post(gamma, {"message": "say hello"})
    page, other = _page_of(browser, server, mira), _page_of(browser, server, mira)
    page.locator("[data-test=rail-nav-history]").click()
    row = page.locator(".history-row", has_text="pair")
    row.get_by_title("More", exact=True).click()
    page.locator("[data-test=history-give]:visible").click()
    page.locator("[data-test=give-to-jo]").click()
    page.locator("[data-test=give-now]").click()
    page.locator("[data-test=give-dialog]").wait_for(state="hidden")
    assert [
        (saved["agents"], saved["given"]["by"])
        for saved in jo.saved()
        if saved.get("given")
    ] == [(["gamma", "delta"], "mira")]
    told = _page_of(browser, server, jo)
    told.get_by_text("mira gave you a copy of a session").wait_for()
    told.locator("[data-test=toast-action]").click()
    told.locator("[data-test=overview-give]").or_(
        told.get_by_text("gamma")
    ).first.wait_for()
    # What mira wrote is not shown as jo's own.
    told.get_by_text("Conversation", exact=True).first.click()
    told.locator(".kt-conversation-user-bubble", has_text="mira").first.wait_for()
    told.context.close()

    page.goto(f"{server.url}/?open=session/{session}")
    page.locator("textarea").first.fill("a secret plan")
    kept = "() => JSON.stringify(localStorage).includes('a secret plan')"
    wait_until_sync(lambda: page.evaluate(kept), what="the draft to be kept")

    page.goto(f"{server.url}/?open=settings/account")
    page.locator("[data-login=browser]").nth(1).wait_for()
    new = "violets-pass-3"
    fields = page.locator("input[type=password]")
    for i, text in enumerate((mira.account["password"], new, new)):
        fields.nth(i).fill(text)
    page.get_by_role("button", name="Change password").click()
    page.locator("[data-test=password-done]").wait_for()
    logins = page.locator("[data-login=browser]")
    wait_until_sync(lambda: logins.count() == 1, what="the other logins to end")
    other.locator("[data-test=login-pane]").wait_for(timeout=30_000)
    assert mira.http.get("/api/auth/me").status_code == 401
    mira.account["password"] = new

    with page.expect_navigation():
        page.get_by_role("button", name="Log out").click()
    page.locator("[data-test=login-username]").wait_for()
    assert not page.evaluate(kept)
    page.locator("[data-test=login-username]").fill("mira")
    page.locator("[data-test=login-password]").fill("what was it")
    page.locator("[data-test=login-submit]").click()
    page.locator("[data-test=login-forgot]", has_text="Ada, kitchen table").wait_for()
    page.context.close(), other.context.close()
    mira.signs_in()


def _switched_off_and_on(kt, server, ada: _Person, mira: _Person, creature) -> None:
    """The creatures and Gems of ``mira`` stop with the account, and run again after."""

    def teams() -> dict[str, bool]:
        rows = _live(kt).values()
        return {Path(r["path"]).stem: bool(r["boot_id"]) for r in rows}

    def works() -> set[str]:
        return {row["name"] for row in mira.get("/api/sessions/active")}

    mira.post("/api/gems", {"name": "Beryl", "creature": str(creature)})
    gem = _gem_rests(mira, "Beryl")
    diary = f"/api/gems/{gem['id']}/diary"
    [team] = [Path(row["path"]).stem for row in _live(kt).values()]
    assert teams() == {team: True}
    [account] = [
        user
        for user in ada.get("/api/auth/users")["users"]
        if user["username"] == "mira"
    ]
    path, said = f"/api/auth/users/{account['id']}", len(server.said())
    assert ada.http.patch(path, json={"is_active": False}).is_success
    wait_until_sync(lambda: not teams()[team], what="the creatures to stop", timeout=60)
    assert mira.http.get("/api/sessions/active").status_code == 401
    assert ada.http.patch(path, json={"is_active": True}).is_success
    wait_until_sync(
        lambda: teams()[team], what="the team to come back by itself", timeout=60
    )
    mira.signs_in()
    assert "pair" in works()
    written = len(mira.get(diary)["entries"])
    mira.post(f"/api/gems/{gem['id']}/wake", {})
    wait_until_sync(
        lambda: len(mira.get(diary)["entries"]) > written,
        what="the Gems to live again",
        timeout=60,
    )
    assert "Traceback" not in server.said()[said:]


def _state_paths(person: _Person) -> set[str]:
    """The sessions the page is told of that were open before the restart."""
    state = person.get("/api/sessions/restore-state")
    rows = [*state["rows"], *state["outcomes"]]
    return {row["path"] for row in rows if "gems" not in Path(row["path"]).parts}


def test_a_team_on_two_machines_comes_to_the_first_administrator(tmp_path):
    """Its members run again, here and there, after accounts were switched on."""
    creature = _ruby(tmp_path)
    kt, desk = Kt(tmp_path / "home", SCRIPT), Kt(tmp_path / "desk", SCRIPT)
    port, (lab, join) = free_port(), _lab()

    def named(server) -> dict[str, str]:
        """The running creatures, each with its machine."""
        sessions = server.get("/api/sessions/active")
        return {
            creature["name"]: creature["home_node"]
            for one in sessions
            for creature in server.get(
                f"/api/sessions/active/{one['session_id']}/creatures"
            )
        }

    with kt.serve(*lab, port=port) as server, desk.start(*join):
        wait_until_sync(
            lambda: server.get("/api/lab/status")["clients"],
            what="the machine to join",
            timeout=60,
        )
        start = {"config_path": str(creature), "pwd": str(tmp_path)}
        near, far = (
            server.post(
                "/api/sessions/active/creature", {**start, "name": name, **where}
            )
            for name, where in (("near", {}), ("far", {"on_node": "desk"}))
        )
        ends = {
            "sender": near["creatures"][0]["creature_id"],
            "receiver": far["creatures"][0]["creature_id"],
        }
        path = f"/api/sessions/topology/{near['session_id']}/connect"
        server.post(path, {**ends, "channel": "cord"})
        before = named(server)
        assert before == {"near": "_host", "far": "desk"}

    kt.env["KT_AUTH_MULTI_USER"] = "true"
    with kt.serve(*lab, port=port) as server, desk.start(*join):
        ada = _Person(server, "ada")
        ada.post("/api/auth/first-admin", ada.account)
        ada.signs_in()
        wait_until_sync(
            lambda: named(ada) == before, what="the team to come back", timeout=90
        )


@pytest.mark.parametrize("process", ["separate", "same"])
def test_the_page_gives_everybody_an_account_while_kt_runs(tmp_path, browser, process):
    """Settings asks for a login from now on, and later for none, without a restart.

    What ran goes on both times, for the new administrator and for everybody; a machine
    joins again by itself; who was connected without a login is not any more. What was
    made with an account waits in its folder. The new administrator has the projects,
    the marks, the looks and Studio of before, and what they change stays.
    """
    creature = _ruby(tmp_path)
    kt, desk = Kt(tmp_path / "home", SCRIPT), Kt(tmp_path / "desk", SCRIPT)
    kt.env["KT_NODE_PROCESS"] = process
    port, (lab, join) = free_port(), _lab()

    with kt.serve(*lab, port=port) as server, desk.start(*join) as machine:
        _start(server, kt, creature, "first")
        drive = {"kind": "generic", "title": "watch deploy", "spec": {}}
        session = _running(server)["first"]["session_id"]
        server.post(f"/api/sessions/{session}/drives", drive)
        server.post("/api/gems", {"name": "Ruby", "creature": str(creature)})
        gem = _gem_rests(server)
        server.post("/api/projects", {"path": str(kt.work), "name": "Harbour"})
        marks = {"names": ["first"], "pinned": True}
        assert server.http.put(MARKS, json=marks).is_success
        prefs = {"values": {"theme": "dark"}}
        server.post("/api/settings/ui-prefs", prefs)
        server.post("/api/studio/workspace/open", {"path": str(kt.work)})
        raised = server.post("/api/studio/raise/creatures", {})["name"]
        raised = f"/api/studio/raise/creatures/{raised}"
        trial = server.post(f"{raised}/open", {"kind": "trial"})["trial"]
        assert trial["apart"]
        key, before = _agent_joins(server), _kept(kt)
        ada, mira = _Person(server, "ada"), _Person(server, "mira")

        def goes_on(somebody) -> None:
            """Everything from before runs for ``somebody``, with the machine."""
            wait_until_sync(
                lambda: "first" in _running(somebody)
                and somebody.get("/api/lab/status")["clients"],
                what="the session and the machine to come back",
                timeout=60,
            )
            assert _says(somebody, "first", "are you still there") == "Still here."
            assert _drives(somebody, "first") == [("watch deploy", "active")]
            assert _gem_rests(somebody)["id"] == gem["id"]
            seen = _agent(server, key, "call", tool="kt_look", args={})["text"]
            assert "first" in seen
            assert machine.process.poll() is None

        def has_the_same(somebody, pinned: list[str]) -> None:
            """Projects, marks, looks and the creature in Studio are theirs."""
            projects = somebody.get("/api/projects")["projects"]
            assert "Harbour" in [one["name"] for one in projects if one["saved"]]
            assert somebody.get(MARKS)["pinned"] == pinned
            looks = somebody.get("/api/settings/ui-prefs")["values"]
            assert looks["theme"] == "dark"
            somebody.post("/api/studio/workspace/open", {"path": str(kt.work)})
            now = somebody.post(f"{raised}/open", {"kind": "trial"})["trial"]
            assert now["apart"] and now["works_in"] == trial["works_in"]

        goes_on(server)
        stranger = connect(f"ws://127.0.0.1:{port}/ws/page")
        page = browser.new_page(locale="en-US")
        page.goto(f"{server.url}/?open=settings/account/people")
        page.locator("[data-control='people.name']").fill("ada")
        page.locator("[data-control='people.password']").fill(ada.account["password"])
        page.locator("[data-control='people.on']").click()
        page.locator("[data-control='people.accounts']").wait_for(timeout=60_000)
        assert not page.locator("[data-test=login-pane]").count()

        assert server.http.get("/api/sessions/active").status_code == 401
        with pytest.raises(ConnectionClosed):
            while True:
                stranger.recv(timeout=10)
        goes_on(ada.signs_in())
        has_the_same(ada, ["first"])
        unpinned = {"names": ["first"], "pinned": False}
        assert ada.http.put(MARKS, json=unpinned).is_success
        ada.post("/api/auth/users", mira.account)
        mira.signs_in()
        assert _running(mira) == {}
        assert not mira.get("/api/lab/status")["clients"]
        tokens = [
            ada.get("/api/lab/joining/token", **whose)["token"]
            for whose in ({}, {"account": 2})
        ]
        assert len({*tokens}) == 2
        assert mira.http.get("/api/lab/joining/token").status_code == 403
        assert mira.http.post("/api/auth/accounts/off").status_code == 403
        _start(mira, kt, creature, "of mira")
        [made] = _kept(kt) - before
        theirs = _page_of(browser, server, mira)
        writing = theirs.locator("textarea:visible").last

        def opens() -> None:
            mine = _running(mira)["of mira"]["session_id"]
            theirs.goto(f"{server.url}/?open=session/{mine}")
            writing.wait_for(timeout=60_000)

        opens()
        writing.fill("not sent yet")

        page.locator("[data-control='people.off']").click()
        page.locator("[data-control='people.on']").wait_for(timeout=60_000)
        page.close()
        goes_on(server)
        has_the_same(server, [])
        assert "of mira" not in _running(server)
        assert _kept(kt) == before | {made}
        # The page of mira knows that nothing was deleted.
        theirs.locator("[data-test='attach-retry']").wait_for(timeout=60_000)

    with kt.serve(*lab, port=port) as server:
        wait_until_sync(lambda: "first" in _running(server), what="first", timeout=60)
        ada.http.base_url = mira.http.base_url = server.url
        server.post("/api/auth/accounts/on", ada.account)
        wait_until_sync(
            lambda: "of mira" in _running(mira.signs_in()),
            what="the session of mira to come back with the accounts",
            timeout=60,
        )
        opens()
        wait_until_sync(
            lambda: writing.input_value() == "not sent yet", what="the draft"
        )
        assert "Traceback" not in server.said()
