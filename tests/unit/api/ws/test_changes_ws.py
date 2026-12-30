"""WS — /ws/changes says which lists changed, to the account they belong to."""

import asyncio
import time
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.asked import Asked
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.push.push import Push
from kohakuterrarium.api.ws import changes as changes_mod
from kohakuterrarium.api.ws.changes import Caller, Kind
from kohakuterrarium.api.ws.sources import FOLDERS, PREFS, RUNS, SAVED
from kohakuterrarium.hosting.process_metrics import reset_aggregator_for_tests
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.utils.file.look import once

_ROUNDS = 4
URL = "/ws/changes"


class Lists:
    """What each fake kind answers; a test edits it to make a change."""

    def __init__(self):
        self.values = {"slow": 0, "fast": 0}
        self.reads: list[str] = []
        self.held: set[str] = set()

    def kind(self, name: str, **options) -> Kind:
        async def read(caller, session_id):
            self.reads.append(name)
            while name in self.held:
                await asyncio.sleep(0.01)
            value = self.values[f"{name}:{session_id}" if session_id else name]
            if isinstance(value, Exception):
                raise value
            return value

        return Kind(read, **options)


@pytest.fixture
def lists(monkeypatch):
    lists = Lists()
    monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 0.05)
    # The first answer waits for every reading, however slow the computer is.
    monkeypatch.setattr(changes_mod, "SETTLE_SECONDS", 20)
    monkeypatch.setattr(
        changes_mod,
        "KINDS",
        {
            "fast": lists.kind("fast"),
            "slow": lists.kind("slow", beats=3),
            "one": lists.kind("one", of_one=True),
        },
    )
    return lists


@pytest.fixture
def client(lists, tmp_path):
    set_service(None)
    app = FastAPI()
    app.state.auth_config = AuthConfig()
    app.state.push = Push(app, tmp_path)
    app.state.asked = Asked()
    app.include_router(changes_mod.router)
    with TestClient(app) as client:
        yield client
    set_service(None)


def _told(ws) -> dict:
    """The next message that says something, without its stamps; a slow computer sends
    signs of life first."""
    while (frame := ws.receive_json())["type"] == "alive":
        continue
    assert set(frame.pop("stamps")) == set(frame["kinds"])
    # By it a page knows a server that was started anew.
    assert bool(frame.pop("run", "")) == (frame["type"] == "watching")
    return frame


def _watch(ws, *names):
    ws.send_json({"watch": list(names)})
    return _told(ws)


class TestWatching:
    def test_only_known_kinds_are_accepted_once_each(self, client, lists):
        lists.values["one:g1"] = 0
        with client.websocket_connect(URL) as ws:
            answer = _watch(
                ws, "fast", "nope", "fast", "one", "one:", "one:g1", "fast:g1", 3
            )
        assert answer == {"type": "watching", "kinds": ["fast", "one:g1"]}

    def test_malformed_messages_watch_nothing_and_keep_the_socket(self, client):
        with client.websocket_connect(URL) as ws:
            for text in ("not json", "[]", '{"watch": "fast"}'):
                ws.send_text(text)
                assert _told(ws) == {"type": "watching", "kinds": []}
            assert _watch(ws, "fast")["kinds"] == ["fast"]

    def test_the_number_of_kinds_is_capped(self, client, lists, monkeypatch):
        monkeypatch.setattr(changes_mod, "MAX_KINDS", 2)
        lists.values.update({f"one:g{i}": 0 for i in range(4)})
        with client.websocket_connect(URL) as ws:
            assert len(_watch(ws, *(f"one:g{i}" for i in range(4)))["kinds"]) == 2


class TestChanges:
    def test_an_unchanged_list_is_never_reported(self, client, lists, monkeypatch):
        monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.3)
        with client.websocket_connect(URL) as ws:
            _watch(ws, "fast", "slow")
            assert ws.receive_json() == {"type": "alive"}
        assert lists.reads.count("fast") > lists.reads.count("slow") > 1

    def test_a_page_nobody_sees_has_its_lists_read_seldom(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.5)
        reads = {}
        for quiet in (False, True):
            with client.websocket_connect(URL) as ws:
                lists.reads.clear()
                ws.send_json({"watch": ["fast"], "quiet": quiet})
                assert _told(ws)["kinds"] == ["fast"]
                assert ws.receive_json() == {"type": "alive"}
                reads[quiet] = lists.reads.count("fast")
        assert reads[True] * 2 < reads[False]

    def test_many_changes_within_a_beat_are_one_message(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 0.4)
        monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.4)
        with client.websocket_connect(URL) as ws:
            _watch(ws, "fast")

            def change():
                lists.values["fast"] += 1

            async def changes():
                for _ in range(20):
                    change()
                    await asyncio.sleep(0)

            client.portal.call(changes)
            # The list itself is not in it.
            assert _told(ws) == {"type": "changed", "kinds": ["fast"]}
            assert ws.receive_json() == {"type": "alive"}

    def test_a_list_that_starts_failing_is_reported_once(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.3)
        lists.values["one:g1"] = {"id": "g1"}
        with client.websocket_connect(URL) as ws:
            _watch(ws, "one:g1")
            lists.values["one:g1"] = HTTPException(404, "gone")
            assert _told(ws) == {"type": "changed", "kinds": ["one:g1"]}
            assert ws.receive_json() == {"type": "alive"}

    def test_a_list_that_cannot_be_read_is_reported_until_it_can(self, client, lists):
        with client.websocket_connect(URL) as ws:
            _watch(ws, "fast")
            lists.values["fast"] = RuntimeError("worker gone")
            for _ in range(3):
                assert _told(ws) == {"type": "changed", "kinds": ["fast"]}

    def test_a_change_made_before_a_kind_is_added_again_is_not_lost(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 0.3)
        with client.websocket_connect(URL) as ws:
            _watch(ws, "fast")
            lists.values["fast"] = 1
            assert _watch(ws, "fast", "slow")["kinds"] == ["fast", "slow"]
            assert _told(ws) == {"type": "changed", "kinds": ["fast"]}

    def test_a_reading_that_hangs_holds_up_no_other_kind(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "SETTLE_SECONDS", 0.05)
        monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.4)
        lists.held.add("slow")
        with client.websocket_connect(URL) as ws:
            assert _watch(ws, "slow", "fast") == {"type": "watching", "kinds": ["fast"]}
            lists.values["fast"] = 1
            assert _told(ws) == {"type": "changed", "kinds": ["fast"]}
            assert ws.receive_json() == {"type": "alive"}
            assert lists.reads.count("slow") == 1
            lists.held.clear()
            assert _told(ws) == {"type": "watching", "kinds": ["slow", "fast"]}

    def test_after_a_gap_a_stamp_says_whether_a_list_is_the_same(self, client, lists):
        lists.values["one:g1"] = RuntimeError("worker gone")

        def stamps() -> dict:
            with client.websocket_connect(URL) as ws:
                ws.send_json({"watch": ["fast", "slow", "one:g1"]})
                return ws.receive_json()["stamps"]

        before = stamps()
        lists.values["fast"] = 1
        after = stamps()
        assert after["slow"] == before["slow"]
        assert after["fast"] != before["fast"]
        # Of one that cannot be read nobody knows.
        assert after["one:g1"] != before["one:g1"]


class TestNews:
    def test_much_news_is_few_readings_and_a_slow_one_is_told_when_it_is_there(
        self, client, lists, monkeypatch
    ):
        monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 30.0)
        monkeypatch.setattr(changes_mod, "SETTLE_SECONDS", 0.05)
        monkeypatch.setitem(changes_mod.KINDS, "slow", lists.kind("slow", news=True))
        directory = OwnDirectory()
        set_service(SimpleNamespace(directory=directory))
        report = {"graphs": {}, "about": {}, "stirs": 0, "full": True}
        began = time.monotonic()
        with client.websocket_connect(URL) as ws:
            _watch(ws, "slow", "fast")
            lists.held.add("slow")
            lists.values = {"slow": 1, "fast": 1}
            for _ in range(50):
                client.portal.call(directory.take, report)
            while lists.reads.count("slow") < 2:
                time.sleep(0.01)
            lists.held.clear()
            # Nobody looked at the other list, which has nothing to do with sessions.
            assert _told(ws) == {"type": "changed", "kinds": ["slow"]}
            assert lists.reads.count("slow") < 5 and lists.reads.count("fast") == 1
        assert time.monotonic() - began < 15
        assert directory.on_change == directory.on_start == []


class _Node(SimpleNamespace):
    """A server whose creatures run in a process that says when something moved there."""

    def __init__(self):
        super().__init__(directory=OwnDirectory(is_current=True), workers=())

    def connected_nodes(self):
        return self.workers

    def stir(self):
        now = {"graphs": {}, "about": {}, "stirs": self.directory.stirs + 1}
        self.directory.take(now)


class TestAtRest:
    """A beat reads a list only when something it is made of has moved."""

    @pytest.fixture
    def node(self, lists, monkeypatch):
        kinds = {
            "fast": lists.kind("fast"),
            "runs": lists.kind("runs", of=(RUNS,)),
            "saved": lists.kind("saved", of=(SAVED, FOLDERS)),
            "prefs": lists.kind("prefs", of=(PREFS,)),
            "timed": lists.kind("timed", of=(RUNS,), by_time=True),
        }
        monkeypatch.setattr(changes_mod, "KINDS", kinds)
        monkeypatch.setattr(changes_mod, "SELDOM", 1000)
        lists.values = {"fast": 0, "runs": 0, "saved": 0, "prefs": 0, "timed": []}
        return _Node()

    def _beats(self, lists, count=4, write=None, awaited=None):
        """The kinds that ``count`` more beats have read, and more of them until the
        ``awaited`` one is: a look at the files may take several beats.

        ``write`` changes a file once the reads are counted: the next one may come before
        it returns."""
        lists.reads.clear()
        if write is not None:
            write()
        deadline = time.monotonic() + 20
        while lists.reads.count("fast") < count or (
            awaited and awaited not in lists.reads
        ):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        return set(lists.reads) - {"fast"}

    def test_each_list_is_read_when_what_it_is_made_of_moved(
        self, client, lists, node, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
        (tmp_path / "sessions" / "mirror").mkdir(parents=True)
        set_service(node)
        with client.websocket_connect(URL) as ws:
            _watch(ws, *lists.values)
            self._beats(lists)
            assert self._beats(lists) == set()

            lists.values["runs"] = 1
            client.portal.call(node.stir)
            assert _told(ws)["kinds"] == ["runs"]
            assert "saved" not in lists.reads and "prefs" not in lists.reads

            self._beats(lists)
            for name, awaited in (
                ("sessions/one.kohakutr", "saved"),
                ("sessions/mirror/two.kohakutr", "saved"),
                ("config/ui_prefs.json", "prefs"),
            ):
                write = partial((tmp_path / name).write_text, "{}")
                assert self._beats(lists, write=write, awaited=awaited) == {awaited}

            # What it tells changes with the time, once there is something to tell.
            lists.values["timed"] = [{"until": "noon"}]
            client.portal.call(node.stir)
            self._beats(lists)
            assert self._beats(lists) == {"timed"}

    def test_where_nobody_tells_every_beat_reads(self, client, lists, node):
        set_service(node)
        with client.websocket_connect(URL) as ws:
            _watch(ws, "fast", "runs")
            self._beats(lists)
            assert self._beats(lists) == set()
            # Of another machine only its answers tell.
            node.workers = ("worker",)
            assert self._beats(lists) == {"runs"}
            node.workers = ()
            self._beats(lists)
            assert self._beats(lists) == set()
            # A request that is worked on may change something at any time.
            client.app.state.asked.begins()
            assert self._beats(lists) == {"runs"}
            client.app.state.asked.ends()
            # One that failed is read again until it can be read.
            lists.values["runs"] = RuntimeError("the node answers late")
            client.portal.call(node.stir)
            for _ in range(3):
                assert _told(ws)["kinds"] == ["runs"]


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    """The whole app with required accounts, a pool of engines and a fast beat."""
    host = tmp_path / "host"
    host.mkdir()
    monkeypatch.setenv("KT_AUTH_DB", str(host / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(host))
    monkeypatch.setenv("KT_SESSION_DIR", str(host / "sessions"))
    monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 0.1)
    monkeypatch.setattr(changes_mod, "ALIVE_SECONDS", 0.6)
    _reset_migration_state_for_tests()
    ensure_migrated()
    # What earlier tests did would leave the last five minutes one by one.
    reset_aggregator_for_tests()
    set_service(None)
    with connection() as conn:
        for name, role in (("alice", "admin"), ("bob", "user")):
            create_user(conn, name, "x", role=role, bcrypt_rounds=_ROUNDS)
    app = create_app()
    app.state.scopes = Scopes(max_active=4)
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=_ROUNDS)
    yield app
    set_service(None)
    _reset_migration_state_for_tests()


def _signed_in(app, name) -> TestClient:
    client = TestClient(app)
    answer = client.post("/api/auth/login", json={"username": name, "password": "x"})
    assert answer.status_code == 200
    return client


def _creature(tmp_path) -> Path:
    creature = tmp_path / "work" / "probe"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text(
        "name: probe\nsystem_prompt: hi\ninput: {type: none}\n"
        "output: {type: stdout}\n",
        encoding="utf-8",
    )
    return creature


def _runs(client, creature: Path) -> str:
    made = client.post(
        "/api/sessions/active/creature",
        json={"config_path": str(creature), "pwd": str(creature.parent)},
    )
    assert made.status_code == 200, made.text
    return made.json()["session_id"]


OF_CREATURE = ("modules", "triggers", "memory")


class TestEveryKind:
    def test_a_page_hears_of_what_was_set_in_another_window(
        self, accounts, tmp_path, monkeypatch
    ):
        # At once, not when their beat comes.
        for name, kind in changes_mod.KINDS.items():
            monkeypatch.setitem(changes_mod.KINDS, name, replace(kind, beats=10**9))
        with TestClient(accounts):
            alice = _signed_in(accounts, "alice")
            session_id = _runs(alice, _creature(tmp_path))
            of_probe = f"/api/sessions/{session_id}/creatures/probe"
            kinds = {name: f"{name}:{session_id}/probe" for name in OF_CREATURE}
            told_by = [
                # Its plugin says at once that the switch was turned on.
                (kinds["modules"], "put", "/api/settings/browser", {"open": True}),
                (
                    kinds["triggers"],
                    "post",
                    f"{of_probe}/triggers",
                    {"prompt": "Look.", "every_minutes": 60},
                ),
                (
                    kinds["memory"],
                    "put",
                    f"{of_probe}/memory",
                    {"name": "cats", "text": "two", "base": ""},
                ),
                (
                    "settings",
                    "post",
                    "/api/settings/keys",
                    {"provider": "openai", "key": "sk-of-a-test"},
                ),
                ("accounts", "post", "/api/auth/invitations", {}),
                ("audit", "post", "/api/setup/approvals", {"choice": "free"}),
                ("audit", "post", "/api/setup/approvals", {"choice": "ask"}),
            ]
            for kind, how, address, body in told_by:
                with alice.websocket_connect(URL) as ws:
                    frame = _watch(ws, kind)
                    while kind not in frame["kinds"]:
                        frame = _told(ws)
                    answer = getattr(alice, how)(address, json=body)
                    assert answer.is_success, (address, answer.text)
                    assert _told(ws) == {"type": "changed", "kinds": [kind]}

    def test_a_quiet_healthy_server_reports_nothing(self, accounts, tmp_path):
        creature = _creature(tmp_path)
        with TestClient(accounts):
            alice = _signed_in(accounts, "alice")
            session_id = _runs(alice, creature)
            names = [
                (
                    f"{name}:{session_id}" + "/probe" * (name in OF_CREATURE)
                    if kind.of_one
                    else name
                )
                for name, kind in changes_mod.KINDS.items()
            ]
            with alice.websocket_connect(URL) as ws:
                watching = _watch(ws, *names)["kinds"]
                # A list that cannot be read counts as changed on every beat.
                heard = []
                until = time.monotonic() + 10
                while (frame := ws.receive_json())["type"] != "alive":
                    watching = (
                        frame["kinds"] if frame["type"] == "watching" else watching
                    )
                    heard.append(frame)
                    assert time.monotonic() < until, heard[-5:]
                assert watching == names


class TestRemoteAccess:
    def test_a_page_hears_of_the_switch(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setattr(changes_mod, "BEAT_SECONDS", 0.05)
        app = create_app()
        with TestClient(app, client=("127.0.0.1", 5000)) as client:
            here = {"Host": "127.0.0.1:8001"}
            with client.websocket_connect(URL, headers=here) as page:
                _watch(page, "remote_access")
                client.portal.call(app.state.remote_access.close)
                assert _told(page) == {"type": "changed", "kinds": ["remote_access"]}


@pytest.fixture
def every_first_reading(monkeypatch):
    """An answer waits for every list, however busy the machine is."""
    monkeypatch.setattr(changes_mod, "SETTLE_SECONDS", 30.0)


@pytest.mark.usefixtures("every_first_reading")
class TestAccounts:
    def test_an_account_hears_only_about_its_own_lists(self, accounts, tmp_path):
        creature = _creature(tmp_path)
        kinds = ["active_sessions", "open_sessions", "runtime_graph"]
        with TestClient(accounts):
            alice, bob = _signed_in(accounts, "alice"), _signed_in(accounts, "bob")
            with (
                alice.websocket_connect(URL) as hers,
                bob.websocket_connect(URL) as theirs,
            ):
                assert _watch(hers, *kinds)["kinds"] == kinds
                assert _watch(theirs, *kinds)["kinds"] == kinds
                made = alice.post(
                    "/api/sessions/active/creature",
                    json={"config_path": str(creature), "pwd": str(creature.parent)},
                )
                assert made.status_code == 200, made.text
                session_id = made.json()["session_id"]
                heard = set()
                while heard != set(kinds):
                    frame = _told(hers)
                    assert frame["type"] == "changed", (frame, heard)
                    assert session_id not in str(frame)
                    heard |= set(frame["kinds"])
                assert theirs.receive_json() == {"type": "alive"}

                # Naming the other account's session tells nothing about it either.
                name = f"session:{session_id}"
                assert _watch(theirs, name)["kinds"] == [name]
                stopped = alice.delete(f"/api/sessions/active/{session_id}")
                assert stopped.status_code == 200, stopped.text
                assert theirs.receive_json() == {"type": "alive"}


async def test_readings_of_one_beat_share_one_look_and_the_next_beat_looks_again(
    monkeypatch,
):
    looked, answers = [], []

    async def read(caller, session_id):
        answers.append(once("settings", lambda: looked.append(1) or len(looked)))
        await asyncio.sleep(0)
        return 0

    monkeypatch.setattr(changes_mod, "KINDS", {"a": Kind(read), "b": Kind(read)})
    watch = changes_mod.Watch(Caller(None, None, None, ()), lambda: None)
    watch.choose(["a", "b"])
    await watch.settle()
    assert answers == [1, 1]
    watch.beat(1)
    await watch.settle()
    assert answers == [1, 1, 2, 2]
