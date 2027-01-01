"""Three people with accounts at one server give each other copies and look after their own.

Ada runs it, Mira may do everything, Jo is limited. Mira gives Jo a page, a text with a
picture, and a session that runs; each goes on alone from there. Mira's new password ends
her other browsers, everybody has a Studio project, and Ada says whom to ask. The phone of
Mira comes in through the address that Ada opened, and so does a computer that runs her
creatures.
"""

import asyncio
import itertools
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user, set_kind
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.config import ClientConfig
from kohakuterrarium.laboratory.pairing.joined import JoinedFile
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.machines.joined.asking import answer_to, ask
from kohakuterrarium.packages.locations import project_dir
from kohakuterrarium.session.files import newest_sessions
from kohakuterrarium.studio.usage.spent import spent
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.deleted import studio_shelf
from tests.helpers.network.kt.tunnel import Way
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(120)

PICTURE = b"\x89PNG\r\n\x1a\n" + b"a small picture"
POT = b"\x89PNG\r\n\x1a\n" + b"a pot in the folder of Mira"
USED = {"prompt_tokens": 70, "completion_tokens": 7, "total_tokens": 77}
PHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)


class Browser:
    """One browser of the account ``name``; all of them share the server's one client."""

    def __init__(self, client: TestClient, user, agent: str = "") -> None:
        self.client, self.name, self.id, self.agent = client, user.username, user.id, {}
        if agent:
            self.agent = {"User-Agent": agent}
        self.password, self.cookies = f"{self.name}-pass-1", {}

    def signs_in(self) -> "Browser":
        account = {"username": self.name, "password": self.password}
        assert self.asks("POST", "/api/auth/login", json=account).is_success
        self.cookies = dict(self.client.cookies)
        return self

    def asks(self, method: str, path: str, **body):
        self.client.cookies.clear()
        self.client.cookies.update(self.cookies)
        return self.client.request(method, path, headers=self.agent, **body)

    def get(self, path: str, **params):
        answer = self.asks("GET", path, params=params)
        assert answer.is_success, answer.text
        return answer.json()

    def does(self, path: str, body: dict | None = None, method: str = "POST"):
        answer = self.asks(method, path, json=body)
        assert answer.is_success, answer.text
        return answer.json() if answer.content else None

    @property
    def folder(self) -> Path:
        return user_session_dir(self.id)

    def saved(self) -> list[dict]:
        return self.get("/api/sessions", refresh=True)["sessions"]

    def pearls(self) -> dict[str, dict]:
        """The pearls of all sessions by their title, each with the row of its session."""
        found = self.get("/api/pearls", refresh=True)
        return {
            one["title"]: one | {"from": found["sessions"][one["session"]]}
            for one in found["pearls"]
        }

    def used(self) -> int:
        rows = spent([self.folder], datetime.now(timezone.utc)).rows
        return sum(used.tokens_in + used.tokens_out for _session, used in rows)


def _pot(browser: Browser, session: str, creature: str = "fern") -> httpx.Response:
    """The picture that fern shows from the folder it works in, as the page asks for it."""
    params = {"path": "pot.png", "session": session, "creature": creature}
    return browser.asks("GET", "/api/files/raw", params=params)


def _writers(browser: Browser, creature: str) -> dict[str, str]:
    """Every message of the user in a conversation, and whose name it carries."""
    return {
        event["content"]: event.get("written_by") or ""
        for event in browser.get(f"{creature}/history")["events"]
        if event["type"] == "user_message"
    }


def _at(pearl: dict) -> str:
    return f"/api/pearls/{pearl['session']}/{pearl['creature']}/{pearl['pearl_id']}"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "kt" / "sessions"))
    first = ScriptEntry("Look: ![pot](pot.png)", usage=USED)
    llm = ScriptedLLM([first, *[ScriptEntry("Fine.", usage=USED)] * 20])
    for module in (bootstrap_llm, agent_init):
        monkeypatch.setattr(module, "create_llm_provider", lambda *_a, **_k: llm)
    _reset_migration_state_for_tests()
    ensure_migrated()
    deps.set_service(None)
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    with TestClient(app) as client:
        yield client
    deps.set_service(None)
    _reset_migration_state_for_tests()


@pytest.fixture
def people(client):
    with connection() as conn:
        made = {
            name: create_user(conn, name, f"{name}-pass-1", role=role, bcrypt_rounds=4)
            for name, role in (("ada", "admin"), ("mira", "user"), ("jo", "user"))
        }
        set_kind(conn, made["jo"].id, "limited")
    return made


def _session_with_pearls(mira: Browser, tmp_path: Path) -> tuple[str, str]:
    """Mira's session of fern: the path of its creature, and its saved name."""
    creature = tmp_path / "fern"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: fern\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    start = {"config_path": str(creature), "pwd": str(tmp_path), "name": "garden"}
    made = mira.does("/api/sessions/active/agents", start)
    live = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"
    mira.does(f"{live}/chat", {"message": "hello"})
    [row] = mira.saved()
    [file] = newest_sessions(mira.folder)
    pictures = artifacts_folder(file) / "generated_images"
    pictures.mkdir(parents=True, exist_ok=True)
    (pictures / "leaf.png").write_bytes(PICTURE)
    leaf = f"/api/sessions/{row['name']}/artifacts/generated_images/leaf.png"
    (tmp_path / "pot.png").write_bytes(POT)
    for kind, title, content in (
        ("doc", "Plan", f"# Plan\n\n![leaf]({leaf}) ![pot](pot.png)"),
        ("page", "Clock", "<p>noon</p><script>show('pot.png')</script>"),
    ):
        pearl = {"kind": kind, "title": title, "content": content}
        mira.does(f"{live}/pearls", pearl)
    mira.does(f"{live}/chat", {"message": "go on"})
    return live, leaf


def test_people_give_copies_and_go_on_alone(client, people, tmp_path):
    ada, mira, jo = (Browser(client, one).signs_in() for one in people.values())
    live, leaf = _session_with_pearls(mira, tmp_path)
    mine = mira.pearls()
    mira.does(f"{_at(mine['Clock'])}/state", {"state": {"tab": 2}})

    # A pearl goes to somebody by their name; nobody else hears of it.
    wrong = mira.asks("POST", f"{_at(mine['Plan'])}/give", json={"to": "joe"})
    assert wrong.status_code == 404
    assert wrong.json()["detail"]["error"] == "no_such_person"
    for title in ("Plan", "Clock"):
        told = mira.does(f"{_at(mine[title])}/give", {"to": " jo "})
        assert (told["to"], told["pictures"], told["away"]) == ("jo", [], "")
    given = jo.pearls()
    assert set(given) == {"Plan", "Clock"} and ada.pearls() == {}
    assert {one["from"]["given"]["by"] for one in given.values()} == {"mira"}
    assert jo.saved() == [], "a pearl is no session"
    plan = jo.get(_at(given["Plan"]))["pearl"]["versions"]
    assert len(plan) == 1
    text = jo.get(f"{_at(given['Plan'])}/versions/{plan[0]['version_id']}")["text"]
    assert leaf in text
    assert jo.asks("GET", leaf).content == PICTURE
    assert ada.asks("GET", leaf).status_code == 404
    for one in given.values():
        assert _pot(jo, one["session"]).content == POT
        assert not _pot(ada, one["session"]).is_success
        assert one["by"] == "mira"

    # What Jo does with the copy stays with Jo.
    assert jo.get(_at(given["Clock"]))["state"] == {"tab": 2}
    jo.does(f"{_at(given['Clock'])}/state", {"state": {"tab": 5}})
    assert mira.get(_at(mine["Clock"]))["state"] == {"tab": 2}
    change = {"based_on": plan[0]["version_id"], "content": "# Mine now"}
    jo.does(f"{_at(given['Plan'])}/versions", change)
    assert len(mira.get(_at(mine["Plan"]))["pearl"]["versions"]) == 1

    # A session that runs is given as it is now.
    [garden] = mira.saved()
    before = mira.used()
    assert before == 2 * USED["total_tokens"] and jo.used() == 0
    gift = f"/api/sessions/{garden['name']}/give"
    assert jo.asks("POST", gift, json={"to": "ada"}).status_code == 404
    assert mira.does(gift, {"to": "jo"})["to"] == "jo"
    (tmp_path / "pot.png").unlink()
    [copy] = jo.saved()
    assert (copy["title"] or copy["name"], copy["given"]["by"]) == (
        garden["title"] or garden["name"],
        "mira",
    )
    assert jo.used() == 0, "what Mira used is not Jo's"
    assert copy["given"]["asked"] == "mira" and _pot(jo, copy["name"]).content == POT
    assert set(jo.pearls()) == {"Plan", "Clock"}
    assert mira.get("/api/sessions/active")[0]["name"] == "garden"

    # Jo goes on in it while Mira deletes hers with everything.
    mira.does(f"{live}/chat", {"message": "only for Mira"})
    resumed = jo.does(f"/api/sessions/{copy['name']}/resume")["instance_id"]
    [creature] = jo.get(f"/api/sessions/active/{resumed}/creatures")
    own = f"/api/sessions/{resumed}/creatures/{creature['creature_id']}"
    jo.does(f"{own}/chat", {"message": "only for Jo"})
    assert _pot(jo, resumed, creature["creature_id"]).content == POT
    theirs = {"hello": "mira", "go on": "mira", "only for Jo": ""}
    assert _writers(jo, own) == theirs
    assert not jo.saved()[0]["given"]["asked"]
    assert jo.used() == USED["total_tokens"]
    assert set(_writers(mira, live).values()) == {""}

    # Words stay whose they are when they are asked again, and are Jo's once Jo changes them.
    jo.does(f"{own}/regenerate", {"turn_index": 2})
    assert _writers(jo, own) == theirs
    jo.does(f"{own}/messages/0/edit", {"content": "hi", "turn_index": 1})
    assert _writers(jo, own) == theirs | {"hi": ""}
    mira.does(f"/api/sessions/active/{live.split('/')[3]}", method="DELETE")
    mira.does(f"/api/sessions/{garden['name']}?artifacts=true", method="DELETE")
    assert mira.asks("GET", leaf).status_code == 404
    assert jo.asks("GET", leaf).content == PICTURE

    # A pearl that was given goes with its whole file.
    files = {path.name for path in jo.folder.iterdir()}
    alone = [one for one in given.values() if one["title"] == "Plan"]
    jo.does(_at(alone[0]), method="DELETE")
    gone = files - {path.name for path in jo.folder.iterdir()}
    name = alone[0]["session"]
    assert {f"{name}.kohakutr-v4", f"{name}.kohakutr.artifacts"} <= gone


def test_people_log_in_while_the_disk_is_full(client, people):
    """Each login holds, can be seen and ended, and is saved once there is room."""
    ada = Browser(client, people["ada"]).signs_in()

    def unsaved() -> list[str]:
        findings = ada.get("/api/audit")["findings"]
        wanted = "accounts.unsaved_logins"
        return [one["values"]["count"] for one in findings if one["id"] == wanted]

    with connection() as conn:
        conn.execute(
            "CREATE TRIGGER full BEFORE INSERT ON sessions "
            "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
        )
    mira, phone = (Browser(client, people["mira"]).signs_in() for _ in range(2))
    account = {"username": "jo", "password": "jo-pass-1", "client_kind": "api"}
    made = Browser(client, people["jo"]).does("/api/auth/login", account)
    program = {"Authorization": f"Bearer {made['token']}"}

    def jo_gets_in() -> bool:
        client.cookies.clear()
        return client.get("/api/auth/me", headers=program).is_success

    assert mira.get("/api/auth/me")["username"] == "mira" and jo_gets_in()
    assert unsaved() == ["3"]
    logins = mira.get("/api/auth/logins")["logins"]
    assert sorted(one["this"] for one in logins) == [False, True]
    phone.does("/api/auth/logout")
    assert not phone.asks("GET", "/api/auth/me").is_success
    assert unsaved() == ["2"]

    with connection() as conn:
        conn.execute("DROP TRIGGER full")
        assert conn.execute("SELECT count(*) FROM api_tokens").fetchone()[0] == 0
    assert unsaved() == []
    with connection() as conn:
        assert conn.execute("SELECT count(*) FROM api_tokens").fetchone()[0] == 1
    assert mira.asks("GET", "/api/auth/me").is_success and jo_gets_in()
    assert [one["this"] for one in mira.get("/api/auth/logins")["logins"]] == [True]


def test_a_new_password_ends_the_other_browsers(client, people):
    mira = Browser(client, people["mira"]).signs_in()
    phone = Browser(client, people["mira"], agent=PHONE).signs_in()
    account = {"username": "mira", "password": mira.password, "client_kind": "api"}
    program = {
        "Authorization": "Bearer " + phone.does("/api/auth/login", account)["token"]
    }
    token = mira.does("/api/auth/tokens", {"name": "backup"})["token"]
    token = {"Authorization": f"Bearer {token}"}

    def opens(proof: dict) -> bool:
        client.cookies.clear()
        return client.get("/api/auth/me", headers=proof).is_success

    logins = mira.get("/api/auth/logins")["logins"]
    kinds = [one["kind"] for one in logins]
    assert sorted(kinds) == ["browser", "browser", "program", "token"]
    [here] = [one for one in logins if one["this"]]
    assert here["kind"] == "browser" and "iPhone" not in here["name"]
    assert any("iPhone" in one["name"] for one in logins)

    new = {"current_password": mira.password, "new_password": "roses-pass-2"}
    told = mira.does("/api/auth/me/password", new)
    assert told["ended"] == 1
    assert {one["kind"] for one in told["left"]} == {"program", "token"}
    assert mira.asks("GET", "/api/auth/me").is_success
    assert phone.asks("GET", "/api/auth/me").status_code == 401
    assert opens(program) and opens(token)

    # What the password left is ended one by one, by whom it belongs to.
    path = "/api/auth/logins/"
    ada = Browser(client, people["ada"]).signs_in()
    for one in told["left"]:
        assert ada.asks("DELETE", path + one["id"]).status_code == 404
        mira.does(path + one["id"], method="DELETE")
    assert not opens(program) and not opens(token)
    assert [one["this"] for one in mira.get("/api/auth/logins")["logins"]] == [True]


def test_a_project_of_ones_own_and_whom_to_ask(client, people):
    ada, mira, jo = (Browser(client, one).signs_in() for one in people.values())
    path = "/api/studio/workspace/open"
    shown = {}
    for one in (ada, mira, jo):
        opened = one.does(path, {"path": "@"})
        assert opened["is_project"], one.name
        assert opened["own_project"] is (one is not ada)
        one.does("/api/studio/creatures", {"name": f"by-{one.name}"})
        listed = one.get("/api/configs/creatures")
        shown[one.name] = {row["name"] for row in listed} & {
            "by-ada",
            "by-mira",
            "by-jo",
        }
    assert shown["ada"] == {"by-ada"}
    assert "by-mira" in shown["mira"] and "by-jo" in shown["jo"]
    assert "by-jo" not in shown["mira"] and "by-mira" not in shown["jo"]
    servers = mira.does(path, {"path": "@/"})
    assert not servers["is_project"]
    assert [row["name"] for row in mira.get("/api/studio/creatures")] == ["by-ada"]

    # Each deletes in a folder of their own, and nobody else is told of it or brings it back.
    jo.does(path, {"path": "@/"})
    delete, kept = "/api/studio/creatures/", "/api/studio/deleted"
    assert jo.asks("DELETE", f"{delete}by-ada").status_code == 403
    assert not jo.get("/api/studio/workspace")["writable"]
    jo.does(path, {"path": "@"})
    gone = jo.does(f"{delete}by-jo", method="DELETE")
    assert [row["title"] for row in jo.get(kept)["items"]] == ["by-jo"]
    assert not ada.get(kept)["items"] and not mira.get(kept)["items"]
    body = {"ids": [gone["aside"]]}
    assert mira.asks("POST", f"{kept}/restore", json=body).status_code == 404
    # No id leads to what another account deleted, or to a place outside.
    ada.does(path, {"path": "@/"})
    hers = ada.does(f"{delete}by-ada", method="DELETE")["aside"]
    [lies] = studio_shelf(ada.folder).glob("* by-ada")
    ids = [hers, lies.name, str(lies), os.path.relpath(lies, studio_shelf(jo.folder))]
    for way, one in itertools.product(("restore", "delete"), ids):
        tried = jo.asks("POST", f"{kept}/{way}", json={"ids": [one]})
        assert tried.status_code in (403, 404), (way, one)
    ada.does(f"{kept}/restore", {"ids": [hers]})
    assert jo.does(f"{kept}/restore", body)["restored"][0]["name"] == "by-jo"

    # Jo may only read there: a face Jo picks is Jo's, and no file of it changes.
    creature = project_dir() / "creatures" / "by-ada"
    recipe = project_dir() / "terrariums" / "pair" / "terrarium.yaml"
    recipe.parent.mkdir(parents=True)
    ref = "../../creatures/by-ada"
    twice = [{"name": name, "base_config": ref} for name in ("one", "two")]
    body = {"terrarium": {"name": "pair", "creatures": twice}}
    recipe.write_text(yaml.safe_dump(body), encoding="utf-8")
    faces = "/api/studio/raise/faces"
    [hers] = ada.get(faces).values()
    jo.does(path, {"path": "@/"})
    jo.get(faces), jo.get("/api/studio/raise/teams/pair")
    before = [one.read_bytes() for one in (creature / "config.yaml", recipe)]
    picked = "shell" if hers != "shell" else "onyx"
    for kind, folder in (("creature", creature), ("terrarium", recipe.parent)):
        made = jo.does(f"/api/sessions/active/{kind}", {"config_path": str(folder)})
        last = made["creatures"][-1]["creature_id"]
        at = f"/api/sessions/active/{made['session_id']}/creatures/{last}/look"
        assert jo.does(at, {"look": picked})["look"] == picked
        assert jo.get(faces) == {"by-ada": picked}
    pair = jo.get("/api/studio/raise/teams/pair")["looks"]
    assert pair[made["creatures"][-1]["name"]] == picked
    assert [one.read_bytes() for one in (creature / "config.yaml", recipe)] == before
    assert ada.get(faces) == {"by-ada": hers}

    body = {"contact": "Ann,\n ann@example.com "}
    asked = mira.asks("PUT", "/api/auth/contact", json=body)
    assert asked.status_code in (401, 403)
    ada.does("/api/auth/contact", body, method="PUT")
    client.cookies.clear()
    told = client.get("/api/auth/capabilities").json()
    assert told["auth"]["contact"] == "Ann, ann@example.com"


def test_somebody_without_rights_brings_their_own_phone(client, people, tmp_path):
    ada, mira, jo = (Browser(client, one).signs_in() for one in people.values())
    base, mine = "/api/remote-access", "/api/remote-access/mine"
    remote = client.app.state.remote_access
    remote._ways["home"] = HomeWay(tmp_path / "remote", lambda: "127.0.0.1")

    # Nothing is open: a phone in the same network can use the address of the page.
    reached = mira.get(mine, page="http://192.168.1.5:8001")
    assert reached["address"] == "" or reached["address"] is None
    assert reached["here"]["link"] == "http://192.168.1.5:8001"
    assert mira.get(mine, page="http://localhost:8001")["here"] is None
    assert mira.asks("POST", f"{mine}/code", json={"page": ""}).status_code == 409
    assert mira.asks("POST", f"{base}/open", json={"way": "home"}).status_code == 403

    ada.does(f"{base}/open", {"way": "home"})
    wait_until_sync(lambda: mira.get(mine)["address"], what="the address", timeout=20)
    code = mira.does(f"{mine}/code", {"page": ""})["code"]
    address, _, secret = code["link"].partition("/#pair=")
    assert ada.get(base)["code"]["link"] != code["link"]
    with httpx.Client(base_url=address, trust_env=False, timeout=20) as phone:
        assert phone.get("/api/auth/capabilities").status_code == 401
        started = phone.post("/pair/start", json={"code": secret}).json()
        asked = mira.get(mine)["request"]
        assert asked["number"] == started["number"]
        answer = f"{mine}/requests/{asked['id']}"
        assert jo.get(mine)["request"] is None and ada.get(base)["request"] is None
        assert jo.asks("POST", answer, json={"allow": True}).status_code == 409
        mira.does(answer, {"allow": True})
        waited = phone.post("/pair/wait", json={"ticket": started["ticket"]})
        assert waited.json() == {"state": "allowed"}

        # It gets to the login, and there is what the account may do.
        assert phone.get("/api/sessions/active").status_code == 401
        account = {"username": "mira", "password": mira.password}
        assert phone.post("/api/auth/login", json=account).is_success
        assert phone.get("/api/sessions/active").is_success
        assert phone.post(f"{base}/close").status_code == 403

        [device] = mira.get(mine)["devices"]
        assert jo.get(mine)["devices"] == []
        [listed] = ada.get(base)["devices"]
        assert (listed["id"], listed["owner"]) == (device["id"], "mira")
        gone = f"{mine}/devices/{device['id']}"
        assert jo.asks("DELETE", gone).status_code == 404
        mira.does(gone, method="DELETE")
        assert phone.get("/api/auth/capabilities").status_code == 401
    ada.does(f"{base}/close")


def test_a_paired_machine_works_for_one_account(client, people, monkeypatch, tmp_path):
    """Ada lets one in for Mira, one for herself, and nobody else may; with the account
    of Mira its machine goes."""
    ways = client.app.state.remote_access._ways
    monkeypatch.setitem(ways, "cloudflare_quick", Way("cloudflare_quick", 0))
    ada, mira = (Browser(client, people[name]).signs_in() for name in ("ada", "mira"))
    remote = "/api/remote-access"
    assert mira.asks("POST", f"{remote}/machines/code", json={}).status_code == 403
    assert mira.asks("GET", "/api/lab/joined").status_code == 403
    ada.does(f"{remote}/machines/open", {"way": "cloudflare_quick"})

    def side() -> dict:
        return ada.get(remote)["machines"]

    wait_until_sync(lambda: side()["state"] == "open", what="the address")

    async def joins(name: str, code: str) -> ClientConnector:
        asked = await ask(side()["address"], code, name)
        request = ada.get(remote)["request"]
        assert request["number"] == asked.number
        allow = f"{remote}/requests/{request['id']}"
        assert mira.asks("POST", allow, json={"allow": True}).status_code == 403
        ada.does(allow, {"allow": True})
        joined, given = await answer_to(asked)
        file = JoinedFile(tmp_path / name)
        file.write(joined)
        config = ClientConfig(given, "", "")
        machine = ClientConnector(config, WebSocketTransport(), joined=file)
        await asyncio.wait_for(machine.start(), 20)
        return machine

    def here(browser: Browser) -> list[str]:
        clients = browser.get("/api/lab/status")["clients"]
        return [one["node_id"] for one in clients]

    async def day() -> None:
        shown = ada.does(f"{remote}/machines/code", {"account": mira.id})
        attic = await joins("attic", shown["machines"]["code"]["text"])
        shown = ada.does(f"{remote}/machines/code", {})
        cellar = await joins("cellar", shown["machines"]["code"]["text"])
        assert (here(ada), here(mira)) == (["cellar"], ["attic"])
        ada.does(f"/api/auth/users/{mira.id}", method="DELETE")
        assert [one["name"] for one in side()["machines"]] == ["cellar"]
        assert here(ada) == ["cellar"]
        await asyncio.gather(attic.stop(), cellar.stop())

    asyncio.run(day())
