"""The guest's door: codes, keys, accounts and sessions that open and close."""

import ast
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.gates.launch_token import (
    LaunchGate,
    LaunchTokenMiddleware,
)
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terrarium import (
    LocalTerrariumService,
    MultiNodeTerrariumService,
    Terrarium,
)
from kohakuterrarium.utils.limits import current_limits

from tests.helpers.network.one_loop_client import one_loop_client


def _config(name, folder):
    return AgentConfig(
        name=name,
        model="scripted",
        system_prompt="x",
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        include_hints_in_prompt=False,
    )


@pytest.fixture
def server(tmp_path, monkeypatch):
    """A client on one loop, its engine, and a call that adds a session."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    set_service(LocalTerrariumService(engine))
    app = create_app()
    with one_loop_client(app) as client:

        def run(call, *args, **kwargs):
            async def go():
                return await call(*args, **kwargs)

            return client.portal.call(go)

        def session(name):
            creature = run(
                engine.add_creature, _config(name, tmp_path), pwd=str(tmp_path)
            )
            return creature.graph_id

        yield client, engine, run, session
        run(engine.shutdown)
    set_service(None)


def invite(client, session, **body):
    answer = client.post(f"/api/sessions/{session}/guests/invitations", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def join(client, code, name="claude"):
    return client.post("/api/link/join", json={"code": code, "name": name})


def call(client, key, verb, **body):
    return client.post(
        "/api/link/call",
        json={"verb": verb, "body": body},
        headers={"X-KT-Link-Key": key},
    )


class TestInvitation:
    def test_the_session_lists_codes_then_guests(self, server):
        client, _engine, _run, session = server
        sid = session("ada")
        made = invite(client, sid, privileged=True)
        listed = client.get(f"/api/sessions/{sid}/guests").json()
        assert listed["guests"] == []
        [open_code] = listed["invitations"]
        assert open_code["guest_id"] == made["guest_id"]
        assert "code" not in open_code

        seat = join(client, made["code"]).json()
        assert (seat["name"], seat["privileged"]) == ("claude", True)
        listed = client.get(f"/api/sessions/{sid}/guests").json()
        assert listed["invitations"] == []
        [guest] = listed["guests"]
        assert (guest["name"], guest["here"]) == ("claude", True)
        assert guest["waiting"] is False

    def test_a_wrong_code_and_a_wrong_key_open_nothing(self, server):
        client, engine, _run, session = server
        session("ada")
        nowhere = "/api/sessions/nowhere/guests/invitations"
        closed = client.post(nowhere, json={})
        assert (closed.status_code, closed.json()["detail"]["code"]) == (
            404,
            "not_running",
        )
        assert "nowhere" not in closed.text
        assert join(client, "aaaa-bbbb-cccc-dddd").status_code == 403
        assert call(client, "nonsense", "who").status_code == 403
        assert call(client, "", "who").status_code == 403
        assert len(engine.list_creatures()) == 1

    def test_a_stranger_cannot_make_the_server_read_much(self, server):
        client, _engine, _run, session = server
        read = []

        def much():
            for _ in range(64):
                read.append(1)
                yield b" " * 1024 * 1024

        answer = client.post("/api/link/join", content=much())
        assert answer.status_code == 413
        # No key: the answer does not depend on what the body says.
        assert client.post("/api/link/call", content=b"{").status_code == 403

        key = join(client, invite(client, session("ada"))["code"]).json()["key"]
        with_key = {"X-KT-Link-Key": key}
        answer = client.post("/api/link/call", content=much(), headers=with_key)
        assert answer.status_code == 413
        broken = client.post("/api/link/call", content=b"{", headers=with_key)
        assert broken.status_code == 422
        assert call(client, key, "send", to="@ada", text="x" * 200_000).is_success

    def test_a_taken_back_code_is_void(self, server):
        client, _engine, _run, session = server
        sid = session("ada")
        made = invite(client, sid)
        gone = client.delete(f"/api/sessions/{sid}/guests/{made['guest_id']}")
        assert gone.status_code == 200
        assert join(client, made["code"]).status_code == 403

    def test_a_guest_of_another_session_is_not_removed_from_here(self, server):
        client, _engine, _run, session = server
        first, second = session("ada"), session("eve")
        seat = join(client, invite(client, first)["code"]).json()
        path = f"/api/sessions/{second}/guests/{seat['guest_id']}"
        refused = client.delete(path)
        assert refused.status_code == 404 and seat["guest_id"] not in refused.text
        assert call(client, seat["key"], "who").status_code == 200
        assert client.delete(f"/api/sessions/{first}/guests/ada").status_code == 404

    @pytest.mark.parametrize("at", ["before", "in the same moment"])
    def test_a_guest_that_is_gone_already_is_removed(self, server, monkeypatch, at):
        """Two windows show the guest, and it is taken out in both."""
        client, engine, run, session = server
        sid = session("ada")
        seat = join(client, invite(client, sid)["code"]).json()
        path = f"/api/sessions/{sid}/guests/{seat['guest_id']}"
        if at == "before":
            assert client.delete(path).status_code == 200
        else:
            forget = LinkKeys.forget

            def other_was_first(keys, *guests):
                run(engine.remove_creature, seat["guest_id"])
                forget(keys, *guests)

            monkeypatch.setattr(LinkKeys, "forget", other_was_first)
        assert client.delete(path).json() == {"removed": seat["guest_id"]}
        assert len(engine.list_creatures()) == 1

    def test_the_code_survives_a_session_that_is_closed(self, server):
        client, engine, run, session = server
        sid = session("ada")
        code = invite(client, sid)["code"]
        run(engine.remove_creature, engine.list_creatures()[0])
        refused = join(client, code)
        assert refused.status_code == 409
        assert "not open" in refused.json()["detail"]
        assert join(client, code).status_code == 409


class TestCalls:
    def test_a_guest_reaches_its_own_session_only(self, server):
        client, _engine, _run, session = server
        first, second = session("ada"), session("eve")
        one = join(client, invite(client, first)["code"]).json()["key"]
        two = join(client, invite(client, second)["code"]).json()
        assert two["name"] == "claude_2"
        here = call(client, one, "who").json()
        assert [c["name"] for c in here["creatures"]] == ["ada"]
        missing = call(client, one, "send", to="@eve", text="hi")
        assert missing.status_code == 404
        assert "Here: ada" in missing.json()["detail"]
        bad = call(client, one, "send", to="@ada", text=" ")
        assert bad.status_code == 400

    def test_removing_it_from_the_graph_ends_its_key_too(self, server):
        client, engine, run, session = server
        sid = session("ada")
        seat = join(client, invite(client, sid)["code"]).json()
        run(engine.remove_creature, seat["guest_id"])
        refused = call(client, seat["key"], "who")
        assert refused.status_code == 403
        detail = refused.json()["detail"]
        assert detail["code"] == "link_void"
        assert "removed from this session" in detail["message"]
        assert client.get(f"/api/sessions/{sid}/guests").json()["guests"] == []

    @pytest.mark.parametrize("page", ["guests", "active creatures"])
    def test_removing_it_on_the_web_page_ends_its_key_at_once(self, server, page):
        client, engine, _run, session = server
        sid = session("ada")
        seat = join(client, invite(client, sid)["code"]).json()
        path = f"/api/sessions/{sid}/guests/{seat['guest_id']}"
        if page != "guests":
            path = f"/api/sessions/active/{sid}/creatures/{seat['guest_id']}"
        assert client.delete(path).status_code == 200
        assert client.get(f"/api/sessions/{sid}/guests").json()["guests"] == []
        assert call(client, seat["key"], "who").status_code == 403
        assert len(engine.list_creatures()) == 1

    def test_leaving_gives_the_key_back(self, server):
        client, engine, _run, session = server
        seat = join(client, invite(client, session("ada"))["code"]).json()
        assert call(client, seat["key"], "leave").json() == {"left": True}
        assert call(client, seat["key"], "who").status_code == 403
        assert len(engine.list_creatures()) == 1

    def test_the_program_is_served(self, server):
        client, *_ = server
        answer = client.get("/api/link/kt-link.py")
        assert answer.status_code == 200
        names = []
        for part in ast.parse(answer.text).body:
            names += [part.name] if hasattr(part, "name") else []
            names += [name.id for name in getattr(part, "targets", ())]
        assert len(names) == len(set(names)), "a part replaces a name of another"
        assert "kohakuterrarium.link" not in answer.text.replace("\\\\", "/")


class TestGates:
    """A code or key is a login of its own, and it opens no other route."""

    @pytest.fixture
    def accounts(self, server, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
        _reset_migration_state_for_tests()
        ensure_migrated()
        with connection() as conn:
            user = create_user(conn, "ann", "x", bcrypt_rounds=4)
            token, _row = create_token(conn, user.id, "test")
        client, _engine, run, _session = server
        client.app.state.auth_config = AuthConfig(multi_user="required")
        pool = client.app.state.scopes

        async def running_loop():
            return asyncio.get_running_loop()

        # As the startup does, which this client leaves out.
        pool.loop = run(running_loop)
        own = pool.get_or_create(user.id, is_admin=False).engine
        ada = run(own.add_creature, _config("ada", tmp_path), pwd=str(tmp_path))
        yield {"Authorization": f"Bearer {token}"}, ada.graph_id, own
        run(pool.evict_all_async)
        _reset_migration_state_for_tests()

    def test_the_guest_acts_for_the_account_that_invited_it(self, server, accounts):
        client, shared, _run, _session = server
        login, sid, own = accounts
        path = f"/api/sessions/{sid}/guests/invitations"
        assert client.post(path, json={}).status_code == 401
        answer = client.post(path, json={}, headers=login)
        assert answer.status_code == 200, answer.text
        made = answer.json()
        seat = join(client, made["code"]).json()
        assert call(client, seat["key"], "who").status_code == 200
        assert seat["guest_id"] in own and seat["guest_id"] not in shared
        with_key = {"X-KT-Link-Key": seat["key"]}
        assert client.get("/api/sessions/active", headers=with_key).status_code == 401

        with connection() as conn:
            conn.execute("UPDATE users SET is_active = 0")
        refused = call(client, seat["key"], "who")
        assert refused.status_code == 403
        assert refused.json()["detail"]["code"] == "link_refused"
        with connection() as conn:
            conn.execute("UPDATE users SET is_active = 1")
        assert call(client, seat["key"], "who").status_code == 200

    @pytest.mark.parametrize(
        ("method", "change", "status", "code"),
        [
            ("PATCH", {"is_active": False}, 403, "link_refused"),
            ("DELETE", None, 403, "link_void"),
            # Its creatures stop, and with them its sessions.
            ("PATCH", {"kind": "limited"}, 409, None),
        ],
    )
    def test_a_change_of_the_account_ends_an_open_wait(
        self, server, accounts, method, change, status, code
    ):
        client = server[0]
        login, sid, _own = accounts
        with connection() as conn:
            admin = create_user(conn, "root", "x", role="admin", bcrypt_rounds=4)
            token, _row = create_token(conn, admin.id, "test")
            ann = conn.execute("SELECT id FROM users WHERE username='ann'").fetchone()
        made = client.post(
            f"/api/sessions/{sid}/guests/invitations", json={}, headers=login
        )
        seat = join(client, made.json()["code"]).json()
        guests = f"/api/sessions/{sid}/guests"
        with ThreadPoolExecutor(1) as thread:
            waiting = thread.submit(
                call, client, seat["key"], "wait", cursor=seat["cursor"], timeout=20
            )
            deadline = time.monotonic() + 10
            while not client.get(guests, headers=login).json()["guests"][0]["waiting"]:
                assert time.monotonic() < deadline
                time.sleep(0.02)
            started = time.monotonic()
            changed = client.request(
                method,
                f"/api/auth/users/{ann[0]}",
                json=change,
                headers={"Authorization": f"Bearer {token}"},
            )
            assert changed.status_code == 200, changed.text
            ended = waiting.result(15)
        assert time.monotonic() - started < 10
        assert ended.status_code == status, ended.text
        if code:
            assert ended.json()["detail"]["code"] == code
        assert call(client, seat["key"], "who").status_code == status

    def test_the_limits_of_that_account_hold_while_its_guest_acts(
        self, server, accounts, monkeypatch
    ):
        client = server[0]
        login, sid, _own = accounts
        in_force = []
        served = MultiNodeTerrariumService.guest_request

        async def watched(self, creature_id, **kwargs):
            in_force.append(current_limits())
            return await served(self, creature_id, **kwargs)

        monkeypatch.setattr(MultiNodeTerrariumService, "guest_request", watched)
        path = f"/api/sessions/{sid}/guests/invitations"
        code = client.post(path, json={}, headers=login).json()["code"]
        key = join(client, code).json()["key"]
        assert call(client, key, "who").status_code == 200
        with connection() as conn:
            conn.execute("UPDATE users SET kind = 'limited'")
        call(client, key, "who")
        assert in_force[0] is None and in_force[1] is not None

    def test_a_host_token_does_not_stop_a_guest(self, server):
        client, _engine, _run, session = server
        made = invite(client, session("ada"))
        client.app.state.auth_config = AuthConfig(
            host_token="secret", loopback_bypass=False
        )
        assert client.get("/api/sessions/active").status_code == 401
        assert join(client, made["code"]).status_code == 200

    async def test_the_desktop_window_token_does_not_stop_a_guest(self):
        passed = []

        async def app(scope, receive, send):
            passed.append(scope["path"])

        async def send(message):
            pass

        gate = LaunchTokenMiddleware(app, LaunchGate("token"))
        for path in ("/api/link/join", "/api/link/call", "/api/link/x", "/api/setup"):
            scope = {
                "type": "http",
                "method": "POST",
                "path": path,
                "headers": [(b"host", b"127.0.0.1:8001")],
            }
            await gate(scope, None, send)
        foreign = [(b"host", b"127.0.0.1:8001"), (b"origin", b"https://evil.example")]
        await gate({**scope, "path": "/api/link/join", "headers": foreign}, None, send)
        assert passed == ["/api/link/join", "/api/link/call"]
