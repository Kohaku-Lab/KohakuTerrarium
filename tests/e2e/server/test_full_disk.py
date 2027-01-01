"""A KT whose disk is full when it starts: everything can be read, and it goes on once
there is room.

Three people have accounts. Ada stopped her session, the one of Mira still ran when KT
ended or the power went, and Jo has not done anything yet. It takes a small disk of its
own, which ``KT_TEST_SMALL_DISK`` names: ``mount -t tmpfs -o size=80m tmpfs FOLDER``.
"""

import contextlib
import os
import re
import sqlite3
import uuid
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from kohakuterrarium.api.auth import migrations
from kohakuterrarium.api.auth.accounts.users import list_users
from kohakuterrarium.api.auth.db import ensure_migrated, open_connection
from tests.e2e._kt import Kt
from tests.helpers.network.ports import OWN_CONNECTIONS, free_port
from tests.helpers.waiting import wait_until_sync

DISK = os.environ.get("KT_TEST_SMALL_DISK", "")
pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(not DISK, reason="KT_TEST_SMALL_DISK names no small disk"),
    # Each test fills the one disk.
    pytest.mark.xdist_group("small-disk"),
]

ANSWER = "Water it in the morning."
FERN = "name: fern\nsystem_prompt: You help.\ntools: []\n"


class Person:
    """The browser of one account; it keeps its cookie when the server starts again."""

    def __init__(self, name: str) -> None:
        self.account = {"username": name, "password": f"{name}-pass-1"}
        self.cookies = httpx.Cookies()
        self.http: httpx.Client | None = None

    def at(self, server) -> "Person":
        self.http = httpx.Client(
            base_url=server.url,
            timeout=90,
            cookies=self.cookies,
            trust_env=False,
            limits=OWN_CONNECTIONS,
        )
        return self

    def signs_in(self) -> "Person":
        self.does("/api/auth/login", self.account)
        self.cookies = self.http.cookies
        return self

    def get(self, path: str):
        answer = self.http.get(path)
        assert answer.is_success, (path, answer.status_code, answer.text)
        return answer.json()

    def does(self, path: str, body: dict | None = None):
        answer = self.http.post(path, json=body or {})
        assert answer.is_success, (path, answer.status_code, answer.text)
        return answer.json()

    def tries(self, path: str, body: dict | None = None) -> None:
        """It works in the little room there may be, or the answer names the disk."""
        answer = self.http.post(path, json=body or {})
        if not answer.is_success:
            assert answer.status_code == 507, (path, answer.status_code, answer.text)
            assert answer.json()["code"] == "no_space"

    def goes_on(self, name: str) -> str:
        """Open a saved session and say something in it; the answer."""
        self.does(f"/api/sessions/{name}/resume")
        [row] = self.get("/api/sessions/active")
        session = f"/api/sessions/active/{row['session_id']}/creatures"
        [creature] = self.get(session)
        path = f"/api/sessions/{row['session_id']}/creatures/{creature['creature_id']}"
        return self.does(f"{path}/chat", {"message": "And in winter?"})["response"]

    def starts(self, folder: Path) -> dict:
        config = {"config_path": str(folder), "pwd": str(folder), "name": "garden"}
        return self.does("/api/sessions/active/agents", config)

    def talks(self, folder: Path) -> str:
        """Start a session with one answer and one Pearl in it; its id."""
        made = self.starts(folder)
        creature = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"
        self.does(f"{creature}/chat", {"message": "When do I water the fern?"})
        pearl = {"kind": "doc", "title": "Plan", "content": "# Plan"}
        self.does(f"{creature}/pearls", pearl)
        return made["session_id"]

    def names(self, search: str = "") -> list[str]:
        found = self.get(f"/api/sessions?refresh=true&search={search}")
        return [row["name"] for row in found["sessions"]]

    def disk_is_full(self) -> bool:
        return self.get("/api/node")["disk_full"]


def _fill(disk: Path) -> list[Path]:
    """Take every byte that is left; the files that have them."""
    made = []
    for size in (1 << 20, 1 << 16, 1 << 12, 1):
        with contextlib.suppress(OSError):
            while True:
                made.append(disk / f"fill-{uuid.uuid4().hex}")
                with open(made[-1], "wb", buffering=0) as file:
                    if file.write(bytes(size)) < size:
                        break
    return made


def _indexes(kt: Kt) -> dict[Path, int]:
    return {path: path.stat().st_size for path in kt.sessions(".kt-index.kvault")}


def _ends(kt: Kt, server) -> None:
    """The server stops in order: its databases are closed, with nothing beside them."""
    server.process.terminate()
    server.process.wait(60)
    wait_until_sync(lambda: not kt.runs(), what="the last process", timeout=60)


def test_everything_can_be_read_while_the_disk_is_full(tmp_path):
    # One after the other, for each fills the disk.
    for name, ends in (("ended", _ends), ("cut", lambda kt, _: kt.power_off())):
        (tmp_path / name).mkdir()
        _lives_through_it(Path(DISK) / uuid.uuid4().hex, tmp_path / name, ends)


def test_a_first_start_in_the_background_on_a_full_disk():
    """Nothing can be made, not even the record of the server: it says where it is."""
    disk = Path(DISK) / uuid.uuid4().hex
    kt = Kt(disk / "home", [])
    filled = _fill(disk)
    try:
        made = kt.run("serve", "start", "--port", str(free_port()), lines="")
        assert made.returncode == 0, made.stdout + made.stderr
        [url] = re.findall(r"http://127[.0-9]+:\d+", made.stdout)
        with httpx.Client(base_url=url, timeout=90, trust_env=False) as page:
            assert page.get("/api/node").json()["disk_full"]
            assert page.get("/api/sessions?refresh=true").json()["sessions"] == []
        assert re.search(r"kill \d+", made.stdout)
    finally:
        kt.power_off()
        for path in filled:
            path.unlink(missing_ok=True)


def test_accounts_of_an_older_kt_are_read_on_a_full_disk():
    """KT was updated: the change to its accounts waits for room, and people get in."""
    disk = Path(DISK) / uuid.uuid4().hex
    disk.mkdir()
    accounts = disk / "auth.db"
    first = Path(migrations.__file__).with_name("001_initial.sql")
    with closing(open_connection(accounts)) as db:
        db.executescript(first.read_text(encoding="utf-8"))
        db.execute("INSERT INTO schema_version VALUES (1, '2026-01-01')")
        db.execute(
            "INSERT INTO users (username, password_hash, role, created_at) "
            "VALUES ('ada', 'x', 'admin', '2026-01-01')"
        )
        assert not migrations.is_current(db)
    filled = _fill(disk)
    try:
        ensure_migrated(accounts)
        with closing(open_connection(accounts)) as db:
            assert migrations.is_current(db)
            assert [user.username for user in list_users(db)] == ["ada"]
            with pytest.raises(sqlite3.OperationalError, match="disk is full"):
                db.execute("UPDATE users SET username = 'mira'")
    finally:
        for path in filled:
            path.unlink(missing_ok=True)
    with closing(open_connection(accounts)) as db:
        db.execute("UPDATE users SET username = 'mira'")
    with closing(sqlite3.connect(accounts)) as db:
        assert migrations.is_current(db)
        assert db.execute("SELECT username FROM users").fetchall() == [("mira",)]


def _fills_up_meanwhile(disk: Path, kt: Kt, ada: Person, saved: str) -> None:
    """The lists of a KT that runs show what they had, though they cannot be renewed."""
    [file] = [path for path in kt.sessions(".kohakutr") if path.stem == saved]
    for index in _indexes(kt):
        # Its log has no room of its own left to write into.
        with closing(sqlite3.connect(index)) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    filled = _fill(disk)
    try:
        for asked in (
            "/api/sessions/open",
            "/api/pearls?refresh=true",
            "/api/pearls?refresh=true&search=plan",
            "/api/usage/report",
            "/api/sessions?refresh=true&search=water",
        ):
            # Every list finds a file that is not as the index knows it.
            os.utime(file)
            assert ada.get(asked), asked
            os.utime(file)
            assert ada.names() == [saved]
    finally:
        for path in filled:
            path.unlink(missing_ok=True)
    wait_until_sync(lambda: not ada.disk_is_full(), what="room to be seen")
    assert ada.names() == [saved]


def _lives_through_it(disk: Path, logs: Path, ends: Callable) -> None:
    kt = Kt(disk / "home", [{"response": ANSWER}] * 9, logs=logs)
    kt.env["KT_AUTH_MULTI_USER"] = "required"
    fern = kt.work / "fern"
    fern.mkdir()
    (fern / "config.yaml").write_text(FERN, encoding="utf-8")
    ada, mira, jo = people = [Person(name) for name in ("ada", "mira", "jo")]

    with kt.serve() as server:
        for one in people:
            one.at(server)
        ada.does("/api/auth/first-admin", ada.account)
        ada.signs_in()
        for one in (mira, jo):
            ada.does("/api/auth/users", one.account)
        stopped = ada.talks(fern)
        assert ada.http.delete(f"/api/sessions/active/{stopped}").is_success
        [of_ada] = ada.names()
        mira.signs_in().talks(fern)
        [of_mira] = mira.names()
        _fills_up_meanwhile(disk, kt, ada, of_ada)
        ends(kt, server)

    filled = _fill(disk)
    before = _indexes(kt)
    with kt.serve() as server:
        for one in people:
            assert one.at(server).signs_in().disk_is_full()
        assert ada.names() == ada.names("water") == [of_ada]
        assert mira.names() == [of_mira]
        assert jo.names() == [] and jo.get("/api/pearls?refresh=true")["pearls"] == []
        assert [p["title"] for p in ada.get("/api/pearls")["pearls"]] == ["Plan"]
        for one, name in ((ada, of_ada), (mira, of_mira)):
            assert ANSWER in str(one.get(f"/api/sessions/{name}/history/garden"))
        new = {"config_path": str(fern), "pwd": str(fern), "name": "moss"}
        jo.tries("/api/sessions/active/agents", new)
        ada.tries(f"/api/sessions/{of_ada}/resume")
        now = _indexes(kt)
        assert before and all(now.get(one, 0) >= size for one, size in before.items())

        for path in filled:
            path.unlink(missing_ok=True)
        wait_until_sync(lambda: not jo.disk_is_full(), what="room to be seen")
        jo.talks(fern)
        assert ada.goes_on(of_ada) == ANSWER and ada.names() == [of_ada]
        wait_until_sync(
            lambda: "accounts.unsaved_logins" not in str(ada.get("/api/audit")),
            what="the logins to be saved",
        )

    # Those who logged in while it was full still are.
    kt.power_off()
    with kt.serve() as server:
        assert ada.at(server).names() == [of_ada]
        said = str(ada.get(f"/api/sessions/{of_ada}/history/garden"))
        assert "And in winter?" in said
        assert mira.at(server).names() == [of_mira] and jo.at(server).names()
    kt.power_off()
