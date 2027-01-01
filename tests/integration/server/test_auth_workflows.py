"""Integration tier — one fat workflow drives the full auth stack.

Per CLAUDE.md tier discipline ("one core-lib folder → one test-class;
each test method = one complete feature workflow end-to-end in a
single function"), this file is the cross-layer audit-protection net:
unit tier proves each module's contract; this tier proves the layers
COMPOSE correctly.

Workflow exercised in one function:

    1. Boot a fresh app with L2 (host token) + L3 (admin token)
       + L4 (multi_user=required) all enabled.
    2. ``/capabilities`` probe (unauthenticated, must pass L2).
    3. Anonymous chat-route call → 401 from L4.
    4. Wrong host-token → 401 from L2.
    5. Register the operator (admin role via direct DB seed).
    6. Login → session cookie.
    7. Authenticated read (host token + cookie) → 200.
    8. Config-mutation without ``X-Admin-Token`` → 401 from L3.
    9. Config-mutation WITH admin token → 200.
    10. ``POST /admin/rotate-host-token`` → live-updates host_token
        + the new value is what the next request must present.
    11. Old host token now 401s.
    12. Second user registers via invitation token.
    13. Each user's engine pool slot is distinct.
    13d. No route that takes a path opens another account's folder, the
        shared sessions or the server's settings; the user's own folder works.
    13e. A limited account has its named folder and no commands; a trusted one has
        everything; the administrator changes one into the other.
    14. Logout drops the session; subsequent /me → 401.
    15. Two signed-in users each subscribe to package:virtual-pet and
        only receive their own library pushes.
    16. The same accounts on a lab host: anonymous requests and sockets get the
        single host's 401, a worker joins without an account, a user gets in.
    17. Each user's saved list has the worker sessions they started, also after a
        fork and a merge; the operator's has all.

This is one regression-protection workflow against the four-layer
composition; unit tier covers each cell independently.
"""

import asyncio
import base64
import json
import os
import socket
import struct
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.auth.gates.login_tries import LoginTries
from kohakuterrarium.api.auth.nodes import scopes as scopes_module
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.remote_access.ways.cloudflare.quick import CloudflareQuickWay
from kohakuterrarium.api.remote_access.ways.download import ProgramDownload
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from kohakuterrarium.api.remote_access.ways.ngrok import NgrokWay
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.studio.deploy import StudioDeployAdapter
from kohakuterrarium.machines.answers.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.machines.answers.terrarium.files import TerrariumFilesAdapter
from kohakuterrarium.machines.answers.terrarium.node import TerrariumNodeAdapter
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.packages import locations as _pkg_locations
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.catalog.packages import scan as _packages_scan
from kohakuterrarium.studio.catalog.packages.packages import (
    install_package_op,
    uninstall_package_op,
)
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.terrarium import _FakeAgent

from tests.helpers.network.fake_internet import FakeInternet, name_known
from tests.helpers.network.stranger import got_in
from tests.helpers.network.fake_tunnel_programs import about, launcher
from tests.helpers.packages.git_tree import Tree
from tests.helpers.machines.lab_sockets import join
from tests.helpers.packages.pet_archive import pet_archive

_TEST_ROUNDS = 4


@pytest.fixture
def tmp_path(tmp_path):
    """A folder of its own, so the folder above it is also this test's."""
    inner = tmp_path / "host"
    inner.mkdir()
    return inner


@pytest.fixture
def app(tmp_path, monkeypatch):
    """Build a fresh FastAPI app with all four auth layers ON."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)

    # Use create_app so we exercise the production lifespan +
    # middleware + auth router wiring path.
    application = create_app()
    # Override the boot snapshot with the all-on configuration.
    application.state.auth_config = AuthConfig(
        host_token="HOST-TOKEN",
        admin_token="ADMIN-TOKEN",
        multi_user="required",
        registration="invite_only",
        loopback_bypass=False,
        bcrypt_rounds=_TEST_ROUNDS,
    )

    yield application
    set_service(None)
    _reset_migration_state_for_tests()


def _work_folder_of_an_account(client, headers, me, config):
    """User ``me`` has a folder to start in and to keep files in, and a Studio project."""

    def ask(method, path, **values):
        return client.request(method, path, headers=headers, **values)

    own = config / "users" / str(me) / "work"
    assert ask("GET", "/api/configs/server-info").json()["workdir"] == str(own)
    files, data = "/api/files", bytes(range(256))
    assert ask("GET", f"{files}/browse").json()["roots"][0]["path"] == str(own)
    at = str(own / "pictures")
    assert ask("POST", f"{files}/mkdir", json={"path": at}).is_success
    sent = {"path": os.path.join(at, "a.bin")}
    assert ask("POST", f"{files}/upload", params=sent, content=data).is_success
    assert ask("POST", f"{files}/upload", params=sent, content=b"").status_code == 409
    assert ask("GET", f"{files}/space", params=sent).json()["free"] > 0
    moved = {"path": os.path.join(at, "b.bin")}
    names = {"old_path": sent["path"], "new_path": moved["path"]}
    assert ask("POST", f"{files}/rename", json=names).is_success
    assert ask("GET", f"{files}/raw", params=moved).content == data
    assert ask("POST", f"{files}/delete", json={"path": at}).is_success
    assert list(own.iterdir()) == []

    # The open Studio project is the user's own, also when it is a shared folder.
    studio = "/api/studio/workspace"
    assert ask("POST", f"{studio}/open", json={"path": "@"}).is_success
    assert catalog_deps.open_workspace_of(me) is not None
    assert catalog_deps.open_workspace_of() is None
    assert ask("POST", f"{studio}/close").status_code == 204


def _an_account_does_what_its_administrator_chose(client, host, admin, folders):
    """Invite a limited account, use it beside a trusted one, and trust it later."""
    open_dir, other = folders("guest-folder"), folders("elsewhere")
    for folder in (open_dir, other):
        (folder / "note.txt").write_text("note", encoding="utf-8")
        (folder / "config.yaml").write_text(
            "name: helper\nsystem_prompt: probe\ninput: {type: none}\n"
            "output: {type: stdout}\ntools: [{name: read}, {name: bash}]\n",
            encoding="utf-8",
        )

    def joined(name, **choice):
        invited = client.post(
            "/api/auth/invitations", json={"role": "user", **choice}, headers=admin
        )
        account = {"username": name, "password": "x"}
        client.post(
            "/api/auth/register",
            json=account | {"invitation_token": invited.json()["token"]},
            headers={"X-KT-Host-Token": host},
        )
        issued = client.post(
            "/api/auth/tokens", json={"name": "t"}, headers={"X-KT-Host-Token": host}
        )
        client.cookies.clear()
        token = issued.json()["token"]
        return {"X-KT-Host-Token": host, "Authorization": f"Bearer {token}"}

    def start(who, folder):
        return client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(folder), "pwd": str(folder)},
            headers=who,
        )

    def tools(who, folder):
        made = start(who, folder)
        assert made.status_code == 200, made.text
        (creature,) = made.json()["creatures"]
        ended = client.delete(
            f"/api/sessions/active/{made.json()['session_id']}", headers=who
        )
        assert ended.status_code == 200
        return set(creature["tools"])

    def read(who, folder):
        query = {"path": str(folder / "note.txt")}
        return client.get("/api/files/read", params=query, headers=who)

    guest = joined("guest", kind="limited", folders=[str(open_dir)])
    friend = joined("friend")
    access = client.get("/api/auth/access", headers=guest).json()
    assert access["limited"] is True
    assert client.get("/api/auth/access", headers=friend).json()["limited"] is False

    assert read(guest, open_dir).json()["content"] == "note"
    for closed in (read(guest, other), start(guest, other)):
        assert closed.status_code == 403
        assert closed.json()["detail"]["error"] == "folder_not_open"
        # It is told the folders of its own, never those of others.
        own_work, *named = closed.json()["detail"]["folders"]
        assert Path(own_work).name == "work" and named == [str(open_dir)]
    assert "read" in tools(guest, open_dir) and "bash" not in tools(guest, open_dir)
    assert read(friend, other).json()["content"] == "note"
    assert {"read", "bash"} <= tools(friend, other)

    # Code in their Studio runs for the friend and not for the guest.
    for who, runs in ((guest, False), (friend, True)):
        studio, ran = "/api/studio", other / f"ran-{runs}"
        opened = client.post(
            f"{studio}/workspace/open", json={"path": "@"}, headers=who
        )
        assert opened.status_code == 200, opened.text
        made = client.post(f"{studio}/modules/tools", json={"name": "t"}, headers=who)
        assert made.status_code == 201, made.text
        source = f"open({str(ran)!r}, 'w').close()\n" + made.json()["raw_source"]
        saved = {"mode": "raw", "raw_source": source}
        url = f"{studio}/modules/tools/t"
        assert client.put(url, json=saved, headers=who).status_code == 200
        for asked in ("check", "try"):
            answer = client.post(f"{url}/{asked}", json={"args": {}}, headers=who)
            assert (answer.status_code, ran.exists()) == (200, runs), answer.text

    # The keys of the servers all accounts use are for who sets them up.
    servers = "/api/settings/mcp"
    for server in (
        {"name": "far", "transport": "http", "headers": {"X-Key": "KEY-1"}}
        | {"url": "https://me:KEY-2@mcp.example:8443/KEY-3?api_key=KEY-4"},
        {"name": "near", "transport": "stdio", "command": "tool"}
        | {"args": ["--key", "KEY-5"], "env": {"TOKEN": "KEY-6"}},
    ):
        added = client.post(servers, json=server, headers=admin)
        assert added.status_code == 200, added.text
    assert all(
        f"KEY-{n}" in client.get(servers, headers=admin).text for n in range(1, 7)
    )
    for who in (guest, friend):
        seen = client.get(servers, headers=who)
        rows = {row["name"]: row for row in seen.json()["servers"]}
        assert "KEY-" not in seen.text
        assert rows["far"]["url"] == "https://mcp.example:8443"
        assert rows["near"]["command"] == "tool"
    for name in ("far", "near"):
        assert client.delete(f"{servers}/{name}", headers=admin).status_code == 200

    def symbiont_adds(who, folder):
        """What an agent invited by ``who`` gets when it adds a creature there."""
        made = start(who, open_dir).json()["session_id"]
        code = client.post(
            f"/api/sessions/{made}/guests/invitations",
            json={"privileged": True},
            headers=who,
        ).json()["code"]
        joined_as = client.post("/api/link/join", json={"code": code, "name": "claude"})
        assert joined_as.status_code == 200, joined_as.text
        args = {"config_path": str(folder), "name": "kid", "pwd": str(folder)}
        answer = client.post(
            "/api/link/call",
            json={"verb": "call", "body": {"tool": "group_add_node", "args": args}},
            headers={"X-KT-Link-Key": joined_as.json()["key"]},
        ).json()
        session = client.get(f"/api/sessions/active/{made}", headers=who).json()
        client.delete(f"/api/sessions/active/{made}", headers=who)
        kid = [set(c["tools"]) for c in session["creatures"] if c["name"] == "kid"]
        return answer, (kid or [None])[0]

    answer, added = symbiont_adds(guest, open_dir)
    assert added is not None, answer
    assert "read" in added and "bash" not in added
    answer, added = symbiont_adds(guest, other)
    assert answer["failed"] and added is None
    assert "bash" in symbiont_adds(friend, other)[1]

    users = client.get("/api/auth/users", headers=admin).json()["users"]
    kinds = {user["username"]: (user["id"], user["kind"]) for user in users}
    assert kinds["guest"][1] == "limited"
    assert {kinds[name][1] for name in ("friend", "alice", "carol")} == {"trusted"}
    changed = client.patch(
        f"/api/auth/users/{kinds['guest'][0]}", json={"kind": "trusted"}, headers=admin
    )
    assert changed.status_code == 200, changed.text
    assert read(guest, other).json()["content"] == "note"
    assert {"read", "bash"} <= tools(guest, other)


def _paths_stay_inside_an_account(app, client, headers, me, other, config):
    """Try every route that takes a path as user ``me`` on user ``other``'s folder."""
    theirs, mine = config / "users" / str(other), config / "users" / str(me)
    for folder in (theirs, mine):
        art = folder / "sessions" / f"s{folder.name}.artifacts"
        art.mkdir(parents=True)
        (art / "a.png").write_bytes(b"png")
        (folder / "notes.txt").write_text("secret", encoding="utf-8")
        (folder / "agent").mkdir()
        (folder / "agent" / "config.yaml").write_text("name: x\n", encoding="utf-8")
    shared = config / "sessions" / "shared.artifacts"
    shared.mkdir(parents=True)
    (shared / "a.png").write_bytes(b"png")
    (config / "config.toml").write_text("secret", encoding="utf-8")
    code = Tree(config.parent / f"{config.name}-code")
    code.commit(**{"a.txt": "one\n"})
    code.write("a.txt", "one\ntwo\n")

    def snapshot():
        return {p: p.stat().st_size for p in sorted(theirs.rglob("*"))}

    def ask(method, path, **values):
        return client.request(method, path, headers=headers, **values)

    def refused(method, path, **values):
        answer = ask(method, path, **values)
        assert answer.status_code == 403, (path, values, answer.text)
        assert answer.json()["detail"]["error"] == "host_path_refused", path

    before = snapshot()
    engine = app.state.scopes.get_or_create(me).engine
    agent = _FakeAgent("mine")
    agent.executor = SimpleNamespace(_working_dir=str(code.root))
    creature = Creature(
        creature_id="mine", name="mine", agent=agent, build_pwd=str(code.root)
    )
    client.portal.call(engine.add_creature, creature)
    sid = creature.graph_id
    at = f"/api/sessions/{sid}/creatures/mine"

    # The earlier id of another user's creature leads nowhere, and never to it.
    stranger = Creature(creature_id="mine_2", name="lead", agent=_FakeAgent("lead"))
    stranger.former_ids = ("mine", "old")
    client.portal.call(
        app.state.scopes.get_or_create(other).engine.add_creature, stranger
    )
    for session, name in (
        (stranger.graph_id, "mine"),
        (stranger.graph_id, "old"),
        (sid, "old"),
        ("_", "old"),
    ):
        path = f"/api/sessions/{session}/creatures/{name}/working-dir"
        assert ask("GET", path).status_code == 404, (session, name)
    assert ask("GET", f"{at}/working-dir").json()["pwd"] == str(code.root)

    files = "/api/files"
    for target in (theirs, theirs / "notes.txt", config / "config.toml", shared):
        for route in ("read", "raw", "browse"):
            refused("GET", f"{files}/{route}", params={"path": str(target)})
        refused("GET", f"{files}/tree", params={"root": str(target)})
        new = {"path": str(target / "new")}
        refused("POST", f"{files}/write", json=new | {"content": "x"})
        refused("POST", f"{files}/mkdir", json=new)
        refused("POST", f"{files}/delete", json={"path": str(target)})
        out = {"old_path": str(target), "new_path": str(mine / "taken")}
        into = {"old_path": str(mine / "notes.txt"), "new_path": str(target / "n")}
        refused("POST", f"{files}/rename", json=out)
        refused("POST", f"{files}/rename", json=into)
    for above in (config, config.parent):
        refused("POST", f"{files}/delete", json={"path": str(above)})
        moved = {"old_path": str(above), "new_path": str(above) + "-moved"}
        refused("POST", f"{files}/rename", json=moved)

    source, folder = str(theirs / "agent"), str(theirs)
    active = "/api/sessions/active"
    for kind in ("creature", "terrarium", "agents", "terrariums"):
        refused("POST", f"{active}/{kind}", json={"config_path": source})
        started = {"config_path": str(mine / "agent"), "pwd": folder}
        refused("POST", f"{active}/{kind}", json=started)
    added = {"name": "x", "config_path": source}
    refused("POST", f"{active}/{sid}/creatures", json=added)
    inline = {"name": "x", "config_yaml": f"base_config: '{source}'\n"}
    refused("POST", f"{active}/{sid}/creatures", json=inline)
    beside = os.path.relpath(source, code.root)
    for named in (source, beside, f"@x/../{beside}"):
        refused("POST", f"{active}/{sid}/recipes", json={"config_path": named})
    refused("PUT", f"{at}/working-dir", json={"path": folder})
    refused("POST", f"{at}/command", json={"command": "workspace", "args": folder})
    # Typed into the chat, the command is refused as well; talk about a path is not.
    typed = f"/workspace {folder}"
    refused("POST", f"{at}/chat", json={"message": typed})
    chat = f"/ws/sessions/{sid}/creatures/mine/chat"
    token = headers["Authorization"].split()[1]
    with client.websocket_connect(f"{chat}?token={token}") as socket:
        for content in (typed, [{"type": "text", "text": typed}]):
            socket.send_json({"type": "input", "content": content})
            answers = [socket.receive_json()]
            while answers[-1]["type"] != "error":
                answers.append(socket.receive_json())
            assert answers[-1]["content"] == "this path belongs to the host's own data"
            assert "user_input" not in {a["type"] for a in answers}
        for content in (f"what is in {folder}?", f"/tmp/x is not {folder}"):
            socket.send_json({"type": "input", "content": content})
            while (answer := socket.receive_json())["type"] != "user_input":
                assert "host's own data" not in str(answer)
            assert answer["content"] == content
    refused("GET", f"{at}/changes", params={"root": folder})
    refused("GET", f"{at}/diff", params={"root": folder, "path": "notes.txt"})
    for base in ("/api/sessions", "/api/persistence/resume"):
        refused("POST", f"{base}/s{me}/resume", json={"pwd": folder})
        moves = {"workspace_overrides": {str(code.root): folder}}
        refused("POST", f"{base}/s{me}/resume/preflight", json=moves)
    refused("POST", "/api/projects", json={"path": folder})
    refused("POST", "/api/studio/workspace/open", json={"path": folder})
    opened = ask("POST", "/api/studio/workspace/open", json={"path": str(mine)})
    assert opened.is_success, opened.text
    beside = os.path.relpath(theirs / "agent" / "tool.py", mine)
    module = {"kind": "tools", "type": "custom", "module": beside}
    refused("POST", "/api/studio/module_schema", json=module)
    assert ask("POST", "/api/studio/workspace/close").status_code == 204
    refused("POST", "/api/app/open-session", json={"path": folder})
    row = str(theirs / "sessions" / f"s{other}.kohakutr.v2")
    for action in ("retry", "dismiss"):
        refused("POST", f"/api/sessions/restore-state/{action}", json={"path": row})
    live_sessions().add(row, session_id="t", session_dir=folder, boot_id="b")
    assert ask("GET", "/api/sessions/restore-state").json()["rows"] == []
    live_sessions().remove(row)
    for entry in ask("GET", "/api/settings/config-files").json():
        refused("GET", f"/api/settings/config-files/{entry['name']}/content")

    # Session names cannot step into another folder, and users do not share artifacts.
    step = f"..%5Cusers%5C{other}%5Csessions%5Cs{other}"
    refused("GET", f"/api/sessions/{step}/artifacts/a.png")
    for name in (f"s{other}", "shared"):
        for route in ("artifacts", "artifact-path"):
            answer = ask("GET", f"/api/sessions/{name}/{route}/a.png")
            assert answer.status_code == 404, (name, route)
    assert ask("GET", f"/api/sessions/s{me}/artifacts/a.png").content == b"png"

    # A saved session's name opens the user's own one, also when others use it too.
    for owner, home in (("me", mine), ("other", theirs), ("shared", config)):
        for name in ("plan", f"plan-of-{owner}"):
            store = SessionStore(home / "sessions" / f"{name}.kohakutr")
            store.init_meta(name, "agent", "", str(code.root), ["x"])
            text = {"content": f"written by {owner}"}
            store.append_event("x", "user_input", text, turn_index=1)
            store.close()
    before = snapshot()
    saved = "/api/sessions"
    listed = ask("GET", f"{saved}?refresh=true&search=written").json()["sessions"]
    assert {row["name"] for row in listed} == {"plan", "plan-of-me"}
    assert "written by me" in ask("GET", f"{saved}/plan/history/x").text
    assert ask("PUT", f"{saved}/plan/title", json={"title": "Mine"}).is_success
    assert ask("DELETE", f"{saved}/plan").is_success
    for name in ("plan-of-other", "plan-of-shared"):
        assert ask("GET", f"{saved}/{name}/history/x").status_code == 404
        assert ask("POST", f"{saved}/{name}/resume").status_code == 404
        assert ask("DELETE", f"{saved}/{name}").status_code == 404
    assert (config / "sessions" / "plan.kohakutr").exists()

    # A folder above shows everything but the refused one, also to the watcher.
    listed = ask("GET", f"{files}/browse", params={"path": str(config.parent)}).json()
    paths = [entry["path"] for entry in listed["directories"]]
    assert str(code.root) in paths and str(config) not in paths
    tree = ask("GET", f"{files}/tree", params={"root": str(config.parent)}).json()
    assert str(config) not in [entry["path"] for entry in tree["children"]]
    agent.executor._working_dir = folder
    with client.websocket_connect(f"/ws/files/mine?token={token}") as socket:
        assert socket.receive_json()["type"] == "error"

    # A creature working in a folder above opens none of it by a relative name.
    agent.executor._working_dir = str(config.parent)
    named = {"session": sid, "creature": "mine"}
    inside = config.relative_to(config.parent)
    for route in ("read", "raw"):
        for name in (f"users/{other}/notes.txt", "config.toml", "users/none.txt"):
            whole = named | {"path": (config / name).as_posix()}
            refused("GET", f"{files}/{route}", params=whole)
            query = named | {"path": (inside / name).as_posix()}
            answer = ask("GET", f"{files}/{route}", params=query)
            assert answer.status_code == 403, (query, answer.text)
            assert answer.json()["code"] == "denied"
        own = named | {"path": (inside / f"users/{me}/notes.txt").as_posix()}
        assert "secret" in ask("GET", f"{files}/{route}", params=own).text
    agent.executor._working_dir = str(code.root)

    # The user's own folder and ordinary folders work as before.
    note = {"path": str(mine / "notes.txt")}
    assert ask("GET", f"{files}/read", params=note).json()["content"] == "secret"
    kept = {"path": str(code.root / "b.txt"), "content": "x"}
    assert ask("POST", f"{files}/write", json=kept).status_code == 200
    changed = ask("GET", f"{at}/changes").json()
    assert [r["path"] for r in changed["files"]] == ["a.txt", "b.txt"]
    diff = ask("GET", f"{at}/diff", params={"path": "a.txt"})
    assert diff.status_code == 200 and diff.json()["hunks"]
    # Where the operator keeps keys and presets is told by the name of the file alone.
    for kept in ("keys", "backends"):
        place = ask("GET", f"/api/settings/{kept}").json()["stored_in"]
        assert place.endswith(".yaml") and place == Path(place).name
    assert snapshot() == before


class TestAuthIntegration:
    """One fat workflow.  No per-step assertions duplicated as
    separate test methods — that's the unit tier's job."""

    @pytest.mark.timeout(240)
    def test_full_lifecycle_register_login_mutate_rotate_logout(
        self, app, tmp_path, monkeypatch, tmp_path_factory
    ):
        host_bearer = {"Authorization": "Bearer HOST-TOKEN"}
        wrong_bearer = {"Authorization": "Bearer NOT-THE-RIGHT-ONE"}

        with TestClient(app) as client:
            # ── 1. /capabilities is always reachable ─────────────────
            r = client.get("/api/auth/capabilities")
            assert r.status_code == 200
            caps = r.json()["auth"]
            assert caps["host_token"]["enabled"] is True
            assert caps["admin_token"]["enabled"] is True
            assert caps["multi_user"]["mode"] == "required"

            # ── 2. Wrong host token → L2 rejects ─────────────────────
            r = client.get("/api/auth/me", headers=wrong_bearer)
            assert r.status_code == 401

            # ── 3. No host token → L2 rejects ────────────────────────
            r = client.get("/api/auth/me")
            assert r.status_code == 401

            # ── 4. Right host token but anonymous → L4 rejects ───────
            r = client.get("/api/auth/me", headers=host_bearer)
            assert r.status_code == 401
            # Distinguishable from L2 by the X-Auth-Required header.
            assert r.headers["X-Auth-Required"] == "user"

            # ── 5. Admin seeded directly via DB (registration is
            #     invite_only — no self-register without a token; the
            #     operator's CLI path is ``kt admin users add``) ─────
            with connection() as conn:
                operator = create_user(
                    conn,
                    "operator",
                    "ops-pw",
                    role="admin",
                    bcrypt_rounds=_TEST_ROUNDS,
                )

            # ── 6. Login with the right host token ───────────────────
            r = client.post(
                "/api/auth/login",
                json={"username": "operator", "password": "ops-pw"},
                headers=host_bearer,
            )
            assert r.status_code == 200, r.text
            assert "kt_session" in client.cookies
            operator_cookie = client.cookies["kt_session"]

            # ── 7. Authenticated /me works ───────────────────────────
            r = client.get("/api/auth/me", headers=host_bearer)
            assert r.status_code == 200
            assert r.json()["username"] == "operator"
            renewed = r.headers["set-cookie"]
            assert operator_cookie in renewed and "expires=" in renewed.lower()

            # ── 7b. The admin's engine may use host-wide resources ───
            client.get("/api/nodes", headers=host_bearer)
            assert app.state.scopes.peek(operator.id).engine.host_resources is True

            # ── 8. Config-mutation by nobody in particular → L3 rejects ──
            # ``/api/settings/keys`` is one of the L3-gated routes
            # (the identity api_keys router is mounted at
            # ``/api/settings`` by app.py:659).
            r = client.post(
                "/api/settings/keys",
                json={"provider": "openai", "key": "sk-x"},
                headers={**host_bearer, "Cookie": "kt_session=none"},
            )
            assert r.status_code == 401

            # ── 9. Same call by the admin account or the admin token ─
            # We only assert L3 auth resolution; anything that's NOT
            # 401 here means L3 let us through to the handler (the
            # handler's own success / business-error response is
            # outside this test's scope).
            for extra in ({}, {"X-Admin-Token": "ADMIN-TOKEN"}):
                r = client.post(
                    "/api/settings/keys",
                    json={"provider": "openai", "key": "sk-x"},
                    headers={**host_bearer, **extra},
                )
                assert r.status_code not in (401, 403)

            # ── 9b. Open registration shows on the audit page, whose button ends it
            def opened():
                r = client.get("/api/audit", headers=host_bearer)
                assert r.status_code == 200, r.text
                return {finding["id"] for finding in r.json()["findings"]}

            def registration(mode):
                r = client.put(
                    "/api/auth/admin/registration",
                    json={"mode": mode},
                    headers=host_bearer,
                )
                assert r.status_code == 200, r.text

            assert "accounts.open_registration" not in opened()
            registration("open")
            assert "accounts.open_registration" in opened()
            visitor = {"username": "visitor", "password": "x"}
            for status in (200, 400):
                r = client.post(
                    "/api/auth/register",
                    json=visitor,
                    headers={**host_bearer, "Cookie": "kt_session=none"},
                )
                assert r.status_code == status, r.text
                client.cookies.clear()
                client.cookies["kt_session"] = operator_cookie
                registration("invite_only")
                visitor = {"username": "latecomer", "password": "x"}
            assert "accounts.open_registration" not in opened()

            # ── 10. Rotate host token via admin route ────────────────
            r = client.post(
                "/api/auth/admin/rotate-host-token",
                headers={**host_bearer, "X-Admin-Token": "ADMIN-TOKEN"},
            )
            assert r.status_code == 200
            new_token = r.json()["token"]
            assert len(new_token) == 64
            assert new_token != "HOST-TOKEN"

            # ── 11. Old token no longer works ────────────────────────
            r = client.get("/api/auth/me", headers=host_bearer)
            assert r.status_code == 401
            new_bearer = {"Authorization": f"Bearer {new_token}"}
            r = client.get("/api/auth/me", headers=new_bearer)
            assert r.status_code == 200

            # ── 12. Issue an invitation, register a second user ──────
            r = client.post(
                "/api/auth/invitations",
                json={"role": "user"},
                headers={**new_bearer, "X-Admin-Token": "ADMIN-TOKEN"},
            )
            assert r.status_code == 200
            invite_token = r.json()["token"]
            # Second user registration via the invitation (new client
            # so we don't carry operator's cookie).
        # New TestClient = fresh cookie jar.
        with TestClient(app) as client2:
            new_bearer = {"Authorization": f"Bearer {new_token}"}
            r = client2.post(
                "/api/auth/register",
                json={
                    "username": "alice",
                    "password": "x",
                    "invitation_token": invite_token,
                },
                headers=new_bearer,
            )
            assert r.status_code == 200

            # ── 13. Anonymous slot stays out of the pool ─────────────
            # We can't easily exercise a ``Depends(get_service)`` route
            # without spinning up real session machinery; what we can
            # assert is the policy contract: under L4=required, no
            # request EVER lands the anonymous ``None`` slot in the
            # pool.  The pool may be empty (no routes touched
            # get_service in this client) — that's fine.  What matters
            # is the absence of ``None``.
            r = client2.get("/api/auth/me", headers=new_bearer)
            assert r.status_code == 200
            assert r.json()["username"] == "alice"

            live = set(app.state.scopes.live_user_ids())
            assert None not in live

            # ── 13a. Setup belongs to the host, not to its users ─────
            setup = client2.get("/api/setup", headers=new_bearer).json()
            assert setup["reason"] == "not_ready"
            refused = client2.post("/api/setup/detect", headers=new_bearer)
            assert refused.status_code == 401
            operator_view = client2.get(
                "/api/setup", headers={**new_bearer, "X-Admin-Token": "ADMIN-TOKEN"}
            )
            assert operator_view.json()["audience"] == "owner"

            # ── 13b. A non-admin user's engine gets no host resources ─
            alice_id = r.json()["id"]
            client2.get("/api/nodes", headers=new_bearer)
            assert app.state.scopes.peek(alice_id).engine.host_resources is False

            # ── 13c. One user cannot read what another's creature changed ─
            project = Tree(tmp_path / "operator-project")
            project.commit(**{"a.txt": "one\n"})
            project.write("a.txt", "private\n")
            owner_engine = app.state.scopes.get_or_create(operator.id).engine
            agent = _FakeAgent("worker")
            agent.executor = SimpleNamespace(_working_dir=str(project.root))
            worker = Creature(creature_id="worker", name="worker", agent=agent)
            client2.portal.call(owner_engine.add_creature, worker)
            asked = f"/api/sessions/{worker.graph_id}/creatures/worker"
            operator_login = {**new_bearer, "Cookie": f"kt_session={operator_cookie}"}
            for path in ("changes", "diff?path=a.txt"):
                assert (
                    client2.get(f"{asked}/{path}", headers=new_bearer).status_code
                    == 404
                )
            alice_cookies = dict(client2.cookies)
            client2.cookies.clear()
            assert (
                client2.get(f"{asked}/changes", headers=new_bearer).status_code == 401
            )
            seen = client2.get(f"{asked}/changes", headers=operator_login)
            assert [r["path"] for r in seen.json()["files"]] == ["a.txt"]
            client2.cookies.update(alice_cookies)

            # ── 13d. No route opens another account's folder ─────────
            with connection() as conn:
                carol = create_user(conn, "carol", "x", bcrypt_rounds=_TEST_ROUNDS)
                carol_token, _row = create_token(conn, carol.id, "test")
            _work_folder_of_an_account(client2, new_bearer, alice_id, tmp_path)
            _paths_stay_inside_an_account(
                app, client2, new_bearer, alice_id, carol.id, tmp_path
            )
            for name in (f"users/{carol.id}/notes.txt", "config.toml"):
                query = {"path": str(tmp_path / name)}
                client2.cookies.clear()
                seen = client2.get(
                    "/api/files/read", params=query, headers=operator_login
                )
                assert seen.json()["content"] == "secret"

            # ── 13e. The administrator chose what an account may do ──
            client2.cookies.clear()
            _an_account_does_what_its_administrator_chose(
                client2, new_token, operator_login, tmp_path_factory.mktemp
            )
            client2.cookies.update(alice_cookies)

            # ── 15. Two libraries, one package, no foreign push ─────
            # The operator cookie was saved before the first client
            # closed; this client stays open so both sockets are live.
            monkeypatch.setattr(_pkg_locations, "PACKAGES_DIR", tmp_path / "pkgs")
            _packages_scan.invalidate_scan_caches()
            pet_source = Path(__file__).parents[3] / "examples/packages/virtual_pet"
            ref = {"owner": "package:virtual-pet"}
            ws_headers = {
                "sec-websocket-protocol": f"kt-token.{new_token}",
                "Cookie": f"kt_session={operator_cookie}",
            }

            def archive(name):
                return base64.b64encode(
                    pet_archive(metadata={"displayName": name})
                ).decode()

            def owner_call(action, args, headers=None):
                return client2.post(
                    "/api/extensions/owner/call",
                    json={**ref, "action": action, "args": args},
                    headers=new_bearer if headers is None else headers,
                )

            operator_headers = {
                **new_bearer,
                "Cookie": f"kt_session={operator_cookie}",
            }
            installed = None
            try:
                installed = install_package_op(
                    str(pet_source), editable=True, deps="never"
                )
                enabled = client2.put(
                    "/api/extensions/ui/virtual-pet",
                    json={"enabled": True},
                    headers={**operator_headers, "X-Admin-Token": "ADMIN-TOKEN"},
                )
                assert enabled.status_code == 200, enabled.text
                with client2.websocket_connect(
                    "/ws/extensions/owner", headers=ws_headers
                ) as operator_ws:
                    operator_ws.send_json({"op": "subscribe", "id": "pets", **ref})
                    assert operator_ws.receive_json()["type"] == "subscribed"
                    with client2.websocket_connect(
                        "/ws/extensions/owner",
                        subprotocols=[f"kt-token.{new_token}"],
                    ) as alice_ws:
                        alice_ws.send_json({"op": "subscribe", "id": "pets", **ref})
                        assert alice_ws.receive_json()["type"] == "subscribed"
                        imported = owner_call(
                            "import",
                            {"archive": archive("Operator")},
                            operator_headers,
                        )
                        assert imported.status_code == 200, imported.text
                        key_a = imported.json()["result"]["selected"]
                        pushed = operator_ws.receive_json()["data"]
                        assert pushed["selected"] == key_a
                        assert [pet["key"] for pet in pushed["pets"]] == [key_a]
                        assert pushed["pets"][0]["gaze"] == {"directions": 16}
                        alice_state = client2.post(
                            "/api/extensions/owner/state",
                            json=ref,
                            headers=new_bearer,
                        )
                        assert alice_state.json()["state"]["pets"] == []
                        for action in ("select", "remove"):
                            denied = owner_call(action, {"key": key_a})
                            assert denied.status_code == 400
                            assert denied.json()["detail"]["error"] == "bad_request"
                        imported_b = owner_call("import", {"archive": archive("Alice")})
                        assert imported_b.status_code == 200, imported_b.text
                        key_b = imported_b.json()["result"]["selected"]
                        assert key_b != key_a
                        alice_push = alice_ws.receive_json()["data"]
                        assert alice_push["selected"] == key_b
                        assert [pet["key"] for pet in alice_push["pets"]] == [key_b]
                        assert alice_push["pets"][0]["gaze"] == {"directions": 16}
                        removed = owner_call("remove", {"key": key_a}, operator_headers)
                        assert removed.status_code == 200
                        assert operator_ws.receive_json()["data"]["pets"] == []
                        removed_b = owner_call("remove", {"key": key_b})
                        assert removed_b.status_code == 200
                        assert alice_ws.receive_json()["data"]["pets"] == []
                client2.post("/api/auth/logout", headers=new_bearer)
                relogin = client2.post(
                    "/api/auth/login",
                    json={"username": "alice", "password": "x"},
                    headers=new_bearer,
                )
                assert relogin.status_code == 200, relogin.text
                reloaded = client2.post(
                    "/api/extensions/owner/state", json=ref, headers=new_bearer
                )
                assert reloaded.status_code == 200
                assert reloaded.json()["state"]["pets"] == []
                assert reloaded.json()["state"]["selected"] is None
            finally:
                if installed:
                    uninstall_package_op(installed)
                _packages_scan.invalidate_scan_caches()

            # ── 13c. A file read is confined to the user's own creature ─
            config = tmp_path_factory.mktemp("alice-creature")
            (config / "config.yaml").write_text(
                "name: helper\nsystem_prompt: probe\ninput: {type: none}\n"
                "output: {type: stdout}\n",
                encoding="utf-8",
            )
            (config / "note.txt").write_text("alice only", encoding="utf-8")
            made = client2.post(
                "/api/sessions/active/creature",
                json={"config_path": str(config), "pwd": str(config)},
                headers=new_bearer,
            )
            assert made.status_code == 200, made.text
            session_id = made.json()["session_id"]
            scope = {
                "path": "note.txt",
                "session": session_id,
                "creature": made.json()["creatures"][0]["creature_id"],
            }
            r = client2.get("/api/files/read", params=scope, headers=new_bearer)
            assert r.json()["content"] == "alice only"
            sent = {**scope, "path": "big.bin"}
            r = client2.post(
                "/api/files/upload", params=sent, content=b"xy", headers=new_bearer
            )
            assert r.status_code == 200, r.text
            saved = Path(r.json()["path"])
            assert saved.parent.name == "attachments" and saved.read_bytes() == b"xy"
            r = client2.post(
                "/api/files/upload",
                params=sent,
                content=b"xy",
                headers=operator_headers,
            )
            assert r.json()["code"] == "not_running"
            for route in ("read", "raw"):
                r = client2.get(
                    f"/api/files/{route}", params=scope, headers=operator_headers
                )
                assert (r.status_code, r.json()["code"]) == (404, "not_running")
                r = client2.get(
                    f"/api/files/{route}",
                    params=scope,
                    headers={**new_bearer, "Cookie": "kt_session=none"},
                )
                assert r.status_code == 401
            # Nor can another account list, open, restore or delete what the creature made.
            pearls = f"/api/sessions/{session_id}/creatures/{scope['creature']}/pearls"
            r = client2.get(pearls, headers=new_bearer)
            assert r.json() == {
                "recorded": True,
                "pearls": [],
                "deleted": {},
                "returnable": {},
            }
            live = app.state.scopes.get_or_create(alice_id).engine.get_creature(
                scope["creature"]
            )

            async def make_picture(body: bytes) -> None:
                rel = f"canvas_images/{body.decode()}/chart.png"
                live.agent.session_store.write_artifact(rel, body)
                made = new_version("i_1", "image", "c.png", rel, media_type="image/png")
                await publish_version(live.agent, made)

            for body in (b"first", b"second"):
                client2.portal.call(make_picture, body)
            before = client2.get(pearls, headers=new_bearer).json()
            (pearl,) = before["pearls"]
            first = f"{pearls}/i_1/versions/{pearl['versions'][0]['version_id']}"
            saved_as = live.agent.session_store.artifacts_dir.stem
            artifact = f"/api/sessions/{saved_as}/artifacts/canvas_images/first"
            carol_headers = {
                "X-KT-Host-Token": new_token,
                "Authorization": f"Bearer {carol_token}",
                "Cookie": "kt_session=none",
            }
            asks = [("GET", pearls), ("GET", first), ("GET", f"{first}/content")]
            asks += [("POST", f"{first}/restore"), ("DELETE", f"{pearls}/i_1")]
            by_name = f"/api/pearls/{saved_as}/helper/i_1"
            asks += [("GET", by_name), ("DELETE", by_name)]
            assert client2.get(by_name, headers=new_bearer).status_code == 200
            for method, url in asks:
                for stranger in (operator_headers, carol_headers):
                    r = client2.request(method, url, headers=stranger)
                    assert r.status_code == 404, (method, url, r.text)
            r = client2.get(f"{artifact}/chart.png", headers=carol_headers)
            assert r.status_code == 404
            r = client2.get(f"{artifact}/chart.png", headers=new_bearer)
            assert r.content == b"first"
            assert client2.get(pearls, headers=new_bearer).json() == before
            r = client2.get(f"{first}/content", headers=new_bearer)
            assert r.content == b"first"
            assert client2.post(f"{first}/restore", headers=new_bearer).is_success
            r = client2.delete(f"/api/sessions/active/{session_id}", headers=new_bearer)
            assert r.status_code == 200

            # ── 14. Logout drops the session ─────────────────────────
            client2.post("/api/auth/logout", headers=new_bearer)
            r = client2.get("/api/auth/me", headers=new_bearer)
            assert r.status_code == 401
            single_host_refusal = client2.get(
                "/api/sessions/active", headers=new_bearer
            )

        # ── 16. The same accounts on a lab host with a worker ────────
        set_service(None)
        lab = create_app(
            lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="LAB-TOKEN"
        )
        lab.state.auth_config = app.state.auth_config
        host = {"X-KT-Host-Token": new_token}
        with TestClient(lab) as anonymous:
            # A worker with the token of the server is the first administrator's.
            door = lab.state.lab_door
            worker = anonymous.portal.call(join, door, "w1", "LAB-TOKEN")
            try:
                assert single_host_refusal.status_code == 401
                assert single_host_refusal.headers["X-Auth-Required"] == "user"
                for path in (
                    "/api/sessions/active",
                    "/api/runtime/graph",
                    "/api/nodes",
                    "/api/lab/status",
                    "/api/files/browse",
                    "/api/sessions/stats",
                    "/api/sessions/any/artifacts/a.png",
                ):
                    r = anonymous.get(path, headers=host)
                    assert r.status_code == 401, path
                    assert r.json() == single_host_refusal.json()
                    assert r.headers["X-Auth-Required"] == "user"
                sockets = (
                    "/ws/runtime/graph",
                    "/ws/logs",
                    "/ws/sessions/any/creatures/any/chat",
                    "/ws/sessions/any/creatures/any/pty",
                )
                for path in sockets:
                    with pytest.raises(WebSocketDenialResponse) as denied:
                        with anonymous.websocket_connect(f"{path}?token={new_token}"):
                            pass
                    assert denied.value.status_code == 401, path
                    assert denied.value.json() == single_host_refusal.json()

                login = {"username": "alice", "password": "x"}
                r = anonymous.post("/api/auth/login", json=login, headers=host)
                assert r.status_code == 200
                r = anonymous.get("/api/lab/status", headers=host)
                assert (r.json()["mode"], r.json()["clients"]) == ("lab-host", [])
                assert anonymous.get("/api/sessions/active", headers=host).json() == []

                # ── 17. Each account has its own workers and sessions ──
                cookies = dict(anonymous.cookies)
                anonymous.cookies.clear()
                _accounts_share_nothing(anonymous, host, door, alice_id, tmp_path)

                # ── 18. Guessing at a password gets slower, for that name only ──
                _guessing_gets_slower(anonymous, host)
                anonymous.cookies.clear()

                # ── 19. A window goes on only while its own login does ──
                _signing_out_ends_its_windows(anonymous, host)
                anonymous.cookies.clear()
                anonymous.cookies.update(cookies)
            finally:
                anonymous.portal.call(worker.stop)
            with anonymous.websocket_connect(
                f"/ws/runtime/graph?token={new_token}"
            ) as graph:
                assert graph.receive_json()["type"] == "subscribed"


async def _run_creatures_on(worker, session_dir):
    """Give a connected worker an engine, as ``kt lab-client`` does."""
    engine = Terrarium()
    attacher = WorkerSessionAttacher(engine, worker, session_dir=session_dir)
    TerrariumRuntimeAdapter(engine, worker, session_attacher=attacher)
    TerrariumNodeAdapter(engine, worker)
    files = TerrariumFilesAdapter(engine, worker)
    TerrariumSessionAdapter(engine, worker)
    TerrariumBroadcastAdapter(engine, worker)
    StudioDeployAdapter(engine, worker, files_adapter=files)
    return engine, attacher


def _signing_out_ends_its_windows(client, host):
    """Two browsers of alice watch for changes, and one of them signs out."""

    def signed_in():
        login = {"username": "alice", "password": "x"}
        assert client.post("/api/auth/login", json=login, headers=host).is_success
        cookie = client.cookies["kt_session"]
        client.cookies.clear()
        return {**host, "Cookie": f"kt_session={cookie}"}

    def watches(window):
        window.send_json({"watch": ["open_sessions"]})
        return window.receive_json()["type"] == "watching"

    desk, phone = signed_in(), signed_in()
    news = f"/ws/changes?token={host['X-KT-Host-Token']}"
    with (
        client.websocket_connect(news, headers=desk) as here,
        client.websocket_connect(news, headers=phone) as there,
    ):
        assert watches(here) and watches(there)
        assert client.post("/api/auth/logout", headers=desk).is_success
        with pytest.raises(WebSocketDisconnect):
            watches(here)
        assert watches(there)


def _guessing_gets_slower(client, host):
    """Wrong passwords for alice, then the right one."""
    time_now = [1000.0]
    client.app.state.login_tries = LoginTries(lambda: time_now[0])

    def enter(name, password):
        body = {"username": name, "password": password}
        r = client.post("/api/auth/login", json=body, headers=host)
        return r.status_code, r.json().get("detail", {}).get("wait_seconds")

    assert [enter("alice", "no") for _ in range(4)] == [(401, 0)] * 4
    status, wait = enter("alice", "no")
    assert status == 401 and wait > 0

    waits = [wait]
    for _ in range(14):
        # A try during the wait is not looked at and makes it no longer.
        time_now[0] += wait - 1
        assert enter(" ALICE ", "x") == (429, 1)
        time_now[0] += 1
        status, wait = enter("alice", "no")
        assert status == 401
        waits.append(wait)
    assert waits == sorted(waits) and waits[1] > waits[0]
    assert waits[-1] == 60

    # Somebody else is not held back; a name without an account is told the same.
    assert enter("operator", "ops-pw")[0] == 200
    assert [enter("nobody", "no") for _ in range(6)][3:] == [
        (401, 0),
        (401, waits[0]),
        (429, waits[0]),
    ]

    time_now[0] += wait
    assert enter("alice", "x")[0] == 200
    assert enter("alice", "no") == (401, 0)


def _accounts_share_nothing(client, host, door, alice_id, config):
    """Work here and on a worker as two users and the operator."""
    recipe = config.parent / f"{config.name}-creature"
    recipe.mkdir()
    (recipe / "config.yaml").write_text("name: solo\n", encoding="utf-8")

    def login(name, password):
        body = {"username": name, "password": password}
        r = client.post("/api/auth/login", json=body, headers=host)
        assert r.status_code == 200, r.text
        cookie = client.cookies["kt_session"]
        client.cookies.clear()
        return {**host, "Cookie": f"kt_session={cookie}"}

    people = {
        "alice": login("alice", "x"),
        "carol": login("carol", "x"),
        "operator": login("operator", "ops-pw"),
    }

    def get(name, path):
        r = client.get(path, headers=people[name])
        assert r.status_code == 200, r.text
        return r.json()

    def workers(name):
        return [one["node_id"] for one in get(name, "/api/lab/status")["clients"]]

    def listed(name):
        rows = get(name, "/api/sessions?refresh=true&limit=100")["sessions"]
        return {row["name"] for row in rows}

    # Only an administrator gives out tokens, and each names one account.
    rotate = "/api/lab/pairing-tokens/rotate"
    refused = client.post(rotate, headers=people["alice"])
    assert refused.headers["X-Auth-Required"] == "admin"
    made = client.post(f"{rotate}?account={alice_id}", headers=people["operator"])
    token = made.json()["token"]
    # What the page of the operator puts into the command for alice's machine.
    of_alice = f"/api/lab/joining/token?account={alice_id}"
    assert get("operator", of_alice)["token"] == token
    assert client.get(of_alice, headers=people["carol"]).status_code == 401
    with pytest.raises(Exception, match="(?i)pass code"):
        client.portal.call(join, door, "w9", "a guess")
    worker = client.portal.call(join, door, "w2", token)
    engine, attacher = client.portal.call(_run_creatures_on, worker, config / "w2")
    try:
        assert [workers(name) for name in people] == [["w2"], [], ["w1"]]
        # An operator reaches the workers of every account, also without a login.
        alone = {**host, "X-Admin-Token": "ADMIN-TOKEN"}
        for headers, query, status, nodes in (
            (people["operator"], f"?account={alice_id}", 200, ["w2"]),
            (people["operator"], "?account=999", 404, None),
            (alone, "", 200, ["w1"]),
            (alone, f"?account={alice_id}", 200, ["w2"]),
            (people["carol"], f"?account={alice_id}", 401, None),
        ):
            r = client.get(f"/api/lab/status{query}", headers=headers)
            assert r.status_code == status, (query, r.text)
            if nodes is not None:
                assert [one["node_id"] for one in r.json()["clients"]] == nodes
        before = {name: listed(name) for name in people}

        def start(name, node):
            body = {"config_path": str(recipe), "on_node": node, "name": f"{name}x"}
            return client.post(
                "/api/sessions/active/creature", json=body, headers=people[name]
            )

        started = {
            (name, node): start(name, node).json()["session_id"]
            for name, node in (("alice", "_host"), ("alice", "w2"), ("carol", "_host"))
        }
        assert not start("carol", "w2").is_success
        [creature] = engine.list_creatures()
        client.portal.call(creature.run, "hello")
        theirs = started["alice", "w2"]
        running = {
            name: {row["session_id"] for row in get(name, "/api/sessions/active")}
            for name in people
        }
        assert running == {
            "alice": {started["alice", "_host"], theirs},
            "carol": {started["carol", "_host"]},
            "operator": set(),
        }

        # The copy of what runs on the worker lands in the folder of its account.
        deadline = time.monotonic() + 10
        while theirs not in listed("alice") and time.monotonic() < deadline:
            time.sleep(0.05)
        new = {name: listed(name) - before[name] for name in people}
        assert theirs in new["alice"] and len(new["alice"]) == 2
        assert len(new["carol"]) == 1 and new["operator"] == set()
        for name in ("carol", "operator"):
            for method, path in (
                ("GET", f"/api/sessions/{theirs}/history"),
                ("GET", f"/api/sessions/active/{theirs}"),
                ("POST", f"/api/sessions/{theirs}/fork"),
                ("POST", f"/api/sessions/{theirs}/resume"),
            ):
                body = {"at_event_id": 1} if path.endswith("fork") else None
                r = client.request(method, path, json=body, headers=people[name])
                assert r.status_code == 404, (name, path, r.text)
        forked = client.post(
            f"/api/sessions/{theirs}/fork",
            json={"at_event_id": 1, "name": "copy"},
            headers=people["alice"],
        )
        assert forked.status_code == 201, forked.text
        assert f"{theirs}-copy" in listed("alice")
        marks = "/api/sessions/marks"
        pin = {"names": [f"{theirs}-copy"], "pinned": True}
        assert client.put(marks, json=pin, headers=people["alice"]).is_success
        assert [get(name, marks)["pinned"] for name in people] == [pin["names"], [], []]

        # The audit names what runs in the node of the operator who reads it.
        refused = client.get("/api/audit", headers=people["alice"])
        assert refused.headers["X-Auth-Required"] == "admin"
        own = start("operator", "_host").json()["session_id"]
        audit = get("operator", "/api/audit")
        [free] = [f for f in audit["findings"] if f["id"] == "creatures.free"]
        assert [item["session"] for item in free["items"]] == [own]
        for name, headers in people.items():
            for row in get(name, "/api/sessions/active"):
                r = client.delete(
                    f"/api/sessions/active/{row['session_id']}", headers=headers
                )
                assert r.is_success, r.text
        limit = f"/api/auth/users/{alice_id}"
        _limited_on_a_worker(client, engine, people, limit, config.parent)
    finally:
        client.portal.call(engine.shutdown)
        attacher.close_all()
        client.portal.call(worker.stop)


def _limited_on_a_worker(client, engine, people, account, root):
    """A limited account starts on its worker: in its folder there, without commands."""
    here, there, closed = (root / f"limited-{n}" for n in ("here", "there", "closed"))
    for folder in (here, there, closed):
        folder.mkdir()
        (folder / "note.txt").write_text("note", encoding="utf-8")
        (folder / "config.yaml").write_text(
            "name: kid\ninput: {type: none}\ntools: [{name: read}, {name: bash}]\n",
            encoding="utf-8",
        )
    choice = {"kind": "limited", "folders": [str(here), f"w2: {there}"]}
    changed = client.patch(account, json=choice, headers=people["operator"])
    assert changed.status_code == 200, changed.text

    def start(node, folder, config=None):
        body = {"config_path": str(config or folder), "on_node": node}
        return client.post(
            "/api/sessions/active/creature",
            json=body | {"pwd": str(folder)},
            headers=people["alice"],
        )

    async def read(creature, folder):
        tools = creature.agent.executor
        job = await tools.submit("read", {"path": str(folder / "note.txt")})
        return await tools.wait_for(job, timeout=10)

    # The change ended the connections of the account; the worker comes back.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        lab = client.get("/api/lab/status", headers=people["alice"]).json()
        if [one["node_id"] for one in lab["clients"]] == ["w2"]:
            break
        time.sleep(0.05)

    # A folder is open on the machine it was named for, and only there.
    for node, *asked in (
        ("w2", closed),
        ("w2", here),
        ("w2", there, closed),
        ("_host", there),
    ):
        refused = start(node, *asked)
        assert refused.status_code == 403, (node, asked, refused.text)
        assert refused.json()["detail"]["error"] == "folder_not_open"
        assert refused.json()["detail"]["node"] == node
    assert engine.list_creatures() == []

    made = start("w2", there)
    assert made.status_code == 200, made.text
    [creature] = engine.list_creatures()
    tools = set(creature.agent.executor.list_tools())
    assert "read" in tools and "bash" not in tools
    assert "note" in client.portal.call(read, creature, there).output

    # A recipe takes along the creature beside its folder, which may be read there.
    team = here / "teams" / "pair.yaml"
    for file, text in (
        (here / "kid" / "config.yaml", "name: kid\nsystem_prompt_file: who.md\n"),
        (here / "kid" / "who.md", "I am the kid."),
        (team, "creatures:\n  - {name: ann, base_config: ../kid}\n"),
        (team.with_name("notes.txt"), "not of the recipe"),
    ):
        file.parent.mkdir(exist_ok=True)
        file.write_text(text, encoding="utf-8")
    body = {"config_path": str(team), "on_node": "w2", "pwd": str(there)}
    made = client.post(
        "/api/sessions/active/terrarium", json=body, headers=people["alice"]
    )
    assert made.status_code == 200, made.text
    ann = engine.get_creature(made.json()["creatures"][0]["creature_id"])
    assert "I am the kid." in ann.agent.config.system_prompt
    assert client.portal.call(read, creature, closed).error


class _FastSleepAsyncio:
    """``asyncio`` whose ``sleep`` returns almost at once, so timer loops spin fast."""

    def __getattr__(self, name):
        return getattr(asyncio, name)

    @staticmethod
    async def sleep(_seconds, *args, **kwargs):
        await asyncio.sleep(0.005)


class TestScopesRetention:
    """Per-user engines that host agents stay alive through the app lifespan."""

    def test_running_agents_survive_idle_time_and_capacity_pressure(
        self, app, monkeypatch
    ):
        monkeypatch.setattr(scopes_module, "asyncio", _FastSleepAsyncio())
        clock = [1000.0]
        with connection() as conn:
            for number in range(1, 15):
                create_user(conn, f"user{number}", "x", bcrypt_rounds=_TEST_ROUNDS)
        with TestClient(app) as client:
            pool = app.state.scopes
            pool._monotonic = lambda: clock[0]
            busy = pool.get_or_create(1).engine
            creature = Creature(
                creature_id="waiter", name="waiter", agent=_FakeAgent("waiter")
            )
            client.portal.call(busy.add_creature, creature)
            pool.get_or_create(2)

            clock[0] += 6 * 3600
            time.sleep(0.5)
            assert set(pool.live_user_ids()) == {1, 2}

            for user_id in range(3, 3 + 12):
                pool.get_or_create(user_id)
            time.sleep(0.2)
            assert 1 in pool.live_user_ids()
            assert [c.name for c in busy.list_creatures()] == ["waiter"]


def _eventually(ask, seconds=20):
    until = time.monotonic() + seconds
    while not (answer := ask()):
        assert time.monotonic() < until
        time.sleep(0.05)
    return answer


def _a_phone_uses_this_computer(app, folder):
    """Open the home network, pair, work, be removed, and close; over real sockets."""
    base = "/api/remote-access"
    remote = app.state.remote_access
    # Any free port: after the end nobody else answers at the address.
    write_json(folder / "remote-access" / "home.json", {"port": 0})
    remote._ways["home"] = HomeWay(folder / "remote-access", lambda: "127.0.0.1")
    # A look for what another server removed must not be what ends a socket here.
    remote.connections._look = 600
    creature = folder / "probe"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: probe\nsystem_prompt: hi\ninput: {type: none}\noutput: {type: stdout}\n"
    )
    here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
    with TestClient(app, **here) as computer:

        def status():
            return computer.get(base).json()

        assert computer.post(f"{base}/open", json={"way": "home"}).status_code == 200
        link = _eventually(lambda: status()["code"])["link"]
        address, _, code = link.partition("/#pair=")
        with httpx.Client(base_url=address, trust_env=False, timeout=20) as phone:
            assert phone.get("/api/sessions/active").status_code == 401
            started = phone.post("/pair/start", json={"code": code}).json()
            asked = status()["request"]
            assert asked["number"] == started["number"]
            answer = {"allow": True}
            computer.post(f"{base}/requests/{asked['id']}", json=answer)
            ticket = {"ticket": started["ticket"]}
            assert phone.post("/pair/wait", json=ticket).json() == {"state": "allowed"}

            made = phone.post(
                "/api/sessions/active/creature",
                json={"config_path": str(creature), "pwd": str(folder)},
            )
            assert made.status_code == 200, made.text
            session = made.json()["session_id"]
            assert session in computer.get("/api/sessions/active").text
            key = {"provider": "openai", "key": "sk-from-the-phone"}
            assert phone.post("/api/settings/keys", json=key).status_code == 200
            assert "openai" in computer.get("/api/settings/keys").text
            assert len(phone.get(base).json()["devices"]) == 1
            # The phone lets a tablet in, while nobody is at the computer.
            shown = phone.post(f"{base}/code").json()["code"]["link"]
            with httpx.Client(base_url=address, trust_env=False) as tablet:
                code = {"code": shown.partition("#pair=")[2]}
                started = tablet.post("/pair/start", json=code).json()
                asked = phone.get(base).json()["request"]
                assert asked["number"] == started["number"]
                phone.post(f"{base}/requests/{asked['id']}", json=answer)
                ticket = {"ticket": started["ticket"]}
                paired = tablet.post("/pair/wait", json=ticket).json()
                assert paired == {"state": "allowed"}
                assert tablet.post(f"{base}/self/leave").json() == {"left": True}

            name, secret = next(iter(phone.cookies.items()))
            cookie = {"Cookie": f"{name}={secret}"}
            _the_phone_goes_to_another_network(address, cookie)
            url = address.replace("http", "ws", 1) + "/ws/changes"
            with connect(url, additional_headers=cookie, proxy=None) as socket:
                socket.send('{"watch": ["active_sessions"]}')
                assert "watching" in socket.recv(timeout=20)
                assert _eventually(lambda: status()["devices"][0]["connected"])
                device = status()["devices"][0]["id"]
                assert computer.delete(f"{base}/devices/{device}").status_code == 200
                with pytest.raises(ConnectionClosed) as closed:
                    socket.recv(timeout=20)
                assert closed.value.rcvd.code == 4401
            assert phone.get("/api/sessions/active").status_code == 401
        # The creature keeps running for the computer.
        assert session in computer.get("/api/sessions/active").text
        computer.delete(f"/api/sessions/active/{session}")
        assert computer.post(f"{base}/close").json()["state"] == "closed"
        with pytest.raises(httpx.ConnectError):
            httpx.get(address, trust_env=False)


def _the_phone_goes_to_another_network(address, cookie):
    """It has another IP address from one moment to the next: its socket dies without a
    word, and the same cookie opens the next one."""
    host, port = address.removeprefix("http://").split(":")
    url = f"ws://{host}:{port}/ws/changes"
    for own in ("127.0.0.1", "127.0.0.2", "127.0.0.1"):
        if own != host and sys.platform == "darwin":
            # A Mac has no second address of its own.
            continue
        line = socket.create_connection((host, int(port)), 20, source_address=(own, 0))
        changes = connect(url, sock=line, additional_headers=cookie, proxy=None)
        changes.send('{"watch": ["active_sessions"]}')
        assert "watching" in changes.recv(timeout=20)
        no_goodbye = struct.pack("ii" if os.name != "nt" else "hh", 1, 0)
        line.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, no_goodbye)
        line.close()
        way = httpx.HTTPTransport(local_address=own)
        with httpx.Client(transport=way, headers=cookie) as phone:
            assert phone.get(f"{address}/api/sessions/active").status_code == 200


def _the_same_phone_through_a_tunnel(app, folder):
    """A public address leads to the entrance only, and a paired phone works there."""
    base, fake = "/api/remote-access", folder / "fake-tunnel"
    program = SimpleNamespace(present=True, available=True)
    program.path = lambda: launcher(fake, "cloudflared")
    remote = app.state.remote_access
    way = CloudflareQuickWay(folder, ProgramDownload(program), name_known)
    remote._ways[way.id] = way
    here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
    with TestClient(app, **here) as computer:
        computer.post(f"{base}/open", json={"way": way.id})
        link = _eventually(lambda: computer.get(base).json()["code"])["link"]
        address, _, code = link.partition("/#pair=")
        assert asyncio.run(got_in(FakeInternet(fake), address)) == []
        public = {"Host": address.removeprefix("https://")}
        tunnel = f"http://127.0.0.1:{about(fake)['port']}"
        with httpx.Client(base_url=tunnel, headers=public, trust_env=False) as phone:
            assert phone.get("/api/sessions/active").status_code == 401
            started = phone.post("/pair/start", json={"code": code}).json()
            asked = computer.get(base).json()["request"]["id"]
            computer.post(f"{base}/requests/{asked}", json={"allow": True})
            allowed = phone.post("/pair/wait", json={"ticket": started["ticket"]})
            cookie = {"Cookie": allowed.headers["set-cookie"].partition(";")[0]}
            assert phone.get("/api/sessions/active", headers=cookie).status_code == 200
            assert phone.get(base, headers=cookie).json()["state"] == "open"
            url = f"ws://{public['Host']}/ws/changes"
            port = about(fake)["port"]

            def from_page(origin):
                sock = socket.create_connection(("127.0.0.1", port), 20)
                return connect(
                    url, sock=sock, origin=origin, additional_headers=cookie, proxy=None
                )

            with from_page(address) as changes:
                changes.send('{"watch": ["active_sessions"]}')
                assert "watching" in changes.recv(timeout=20)
            with pytest.raises(InvalidStatus):
                from_page("https://evil.example")
        closed = computer.post(f"{base}/close").json()
        assert closed["state"] == "closed" and closed["devices"] == []
        with pytest.raises(httpx.ConnectError):
            httpx.get(tunnel, trust_env=False)


def _a_fixed_address_comes_back(app, folder):
    """The server stops and starts; the phone gets in again without anybody's help."""
    base, fake = "/api/remote-access", folder / "fake-ngrok"
    program = str(launcher(fake, "ngrok"))
    remote = app.state.remote_access
    remote._ways["ngrok"] = NgrokWay(folder, lambda _: program)
    here = {"base_url": "http://127.0.0.1:8001", "client": ("127.0.0.1", 5000)}
    with TestClient(app, **here) as computer:
        key = {"key": "2abcDEF_" * 5}
        assert computer.post(f"{base}/ways/ngrok/setup", json=key).status_code == 200
        computer.post(f"{base}/open", json={"way": "ngrok"})
        address = _eventually(lambda: computer.get(base).json()["code"])["link"]
        address = address.partition("/#pair=")[0]
        _, secret = remote.devices.add("iPhone, Safari", address)
    phone = {
        "Host": address.removeprefix("https://"),
        "Cookie": f"__Host-kt_device={secret}",
    }
    (fake / "about.json").unlink()
    with TestClient(app, **here) as computer:
        _eventually(lambda: computer.get(base).json()["state"] == "open")
        tunnel = f"http://127.0.0.1:{about(fake)['port']}/api/sessions/active"
        assert httpx.get(tunnel, headers=phone, trust_env=False).status_code == 200
        # Nobody asked for one more device.
        assert computer.get(base).json()["code"] is None
        computer.post(f"{base}/close")
    with TestClient(app, **here) as computer:
        assert computer.get(base).json()["state"] == "closed"


def _a_page_of_another_website_is_let_in(client):
    """The page of another KT is refused, brings the code, works, and is removed."""
    base, page = "/api/remote-access", {"Origin": "https://kt.example.com"}
    read = "/api/sessions/active"
    # A look for what another server removed ends a socket too, but late.
    client.app.state.remote_access.pages.connections._look = 30
    refused = client.get(read, headers=page)
    assert refused.status_code == 403
    assert refused.json()["detail"]["error"] == "page_not_allowed"
    pages = client.get(base).json()["pages"]
    assert pages["refused"]["name"] == page["Origin"] and pages["code"] is None

    here = {"page": page["Origin"], "here": "http://localhost:8001"}
    shown = client.post(f"{base}/pages/code", json=here).json()["pages"]["code"]
    link = unquote(shown["link"].partition("#connect=")[2])
    code = parse_qs(urlsplit(link).query)["code"][0]
    start = client.post(f"{base}/pages/start", json={"code": code}, headers=page)
    # Whoever starts it needs somebody at the computer, whose pages see the question.
    computer = TestClient(
        client.app, base_url="http://127.0.0.1:8001", client=("127.0.0.1", 5000)
    )
    request = computer.get(base).json()["request"]
    assert request["number"] == start.json()["number"]
    computer.post(f"{base}/requests/{request['id']}", json={"allow": True})
    ticket = {"ticket": start.json()["ticket"]}
    key = client.post(f"{base}/pages/wait", json=ticket, headers=page).json()["key"]

    known = {**page, "X-KT-Page-Key": key}
    assert client.get(read, headers=known).status_code == 200
    path = "/ws/changes"
    asked = client.post("/api/auth/socket-ticket", json={"path": path}, headers=known)
    socket_path = f"{path}?kt_ticket={asked.json()['ticket']}"
    (device,) = client.get(base).json()["devices"]
    assert device["page"] == page["Origin"]
    with client.websocket_connect(socket_path, headers=page) as socket:
        socket.send_json({"watch": ["active_sessions"]})
        assert socket.receive_json()["type"] == "watching"
        client.delete(f"{base}/devices/{device['id']}")
        removed_at = time.monotonic()
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == 4401 and time.monotonic() - removed_at < 15
    assert client.get(read, headers=known).status_code == 403


def _the_creatures_of_the_build_are_there(client, tmp_path) -> None:
    """KT ships kt-biome with one creature; uninstalled, it does not come back."""
    build = tmp_path / "build"
    build.mkdir()
    with zipfile.ZipFile(build / "kt-biome.zip", "w") as archive:
        archive.writestr("creatures/general/config.yaml", "name: general\n")
        archive.writestr(
            "kohaku.yaml",
            "name: kt-biome\nversion: 1.0.0\ncreatures:\n  - name: general\n",
        )
    pin = {"repository": "https://x.test/b", "version": "v1.0.0", "commit": "ab"}
    (build / "index.json").write_text(json.dumps({"kt-biome": pin}), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_pkg_locations, "BUNDLE", build)
        patch.setattr(_pkg_locations, "PACKAGES_DIR", tmp_path / "packages")
        patch.setenv("PATH", str(tmp_path))
        assert client.get("/api/configs/creatures").json() == []
        assert client.post("/api/setup/detect").status_code == 200
        [general] = client.get("/api/configs/creatures").json()
        assert general["path"] == "@kt-biome/creatures/general"
        gone = client.post("/api/registry/uninstall", json={"name": "kt-biome"})
        assert gone.status_code == 200
        assert client.post("/api/setup/reopen").status_code == 200
        assert client.post("/api/setup/detect").status_code == 200
        assert client.get("/api/configs/creatures").json() == []


class TestAuthIntegrationOffMode:
    """A second workflow — all auth off → behaviour preserves the
    pre-1.5.0 single-user open-host contract.  This pins the
    "defaults don't surprise existing operators" promise."""

    def test_defaults_preserve_open_host(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        _reset_migration_state_for_tests()
        ensure_migrated()
        set_service(None)
        try:
            app = create_app()
            # Default AuthConfig — everything off.
            app.state.auth_config = AuthConfig()
            with TestClient(app) as client:
                # No auth headers anywhere — capabilities + reads work.
                assert client.get("/api/auth/capabilities").status_code == 200
                caps = client.get("/api/auth/capabilities").json()["auth"]
                assert caps["host_token"]["enabled"] is False
                assert caps["multi_user"]["mode"] == "off"
                # /me fails because there's no user concept, but it
                # fails with multi_user_disabled — not auth_required.
                r = client.get("/api/auth/me")
                assert r.status_code == 401
                assert r.json()["detail"]["error"] == "multi_user_disabled"
                # Whoever opens a host without accounts may set it up; who leaves
                # setup has the creatures of this build all the same, until they go.
                assert client.get("/api/setup").json()["needed"] is True
                _the_creatures_of_the_build_are_there(client, tmp_path)
                assert client.post("/api/setup/dismiss").status_code == 200
                assert client.get("/api/setup").json()["needed"] is False
                _a_page_of_another_website_is_let_in(client)

                # The internet is not the open host's network.
                public = {"Host": "blue-cat-1.trycloudflare.com"}
                refused = client.get("/api/auth/capabilities", headers=public)
                assert refused.json()["detail"]["error"] == "public_without_login"
            _a_phone_uses_this_computer(app, tmp_path)
            _the_same_phone_through_a_tunnel(app, tmp_path)
            _a_fixed_address_comes_back(app, tmp_path)
        finally:
            set_service(None)
            _reset_migration_state_for_tests()
