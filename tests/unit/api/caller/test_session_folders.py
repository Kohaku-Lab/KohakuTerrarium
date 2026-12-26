"""A saved-session name means the caller's own session, never another user's.

``TestEveryRoute`` compares the routes ``create_app`` mounts with ``ROUTES``: a new
route or socket that takes a ``{session_name}`` fails until it is listed there.
Each one is then asked for sessions of the caller, of another user and of the
operator, two of which have the same name.
"""

import itertools
import os
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from kohakuterrarium import api
from kohakuterrarium.api.caller import session_folders as folders_mod
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.persistence import pearls
from kohakuterrarium.api.routes.persistence.resume import resume as resume_mod
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.owners import add_owners
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.sessions.search import build as build_mod

pytestmark = pytest.mark.timeout(120)

ROUNDS = 4
ANN, BEN, BOSS = 1, 2, 3
PREFIX_RE = re.compile(r"^/(?:api|ws)/.*?\{session_name\}")

_PEARL = "/{creature}/{pearl_id}"
_VERSION = f"{_PEARL}/versions/{{version_id}}"
_OWN_VERSION = {"based_on": "v1", "content": "edited", "title": "edited"}
# What each route needs besides the name. ``{project}`` is a project of the caller.
ROUTES: dict[tuple[str, str], dict] = {
    ("GET", "/artifacts/{filepath:path}"): {"path": "/artifacts/a.png"},
    ("GET", "/artifact-path/{filepath:path}"): {"path": "/artifact-path/a.png"},
    ("GET", "/history"): {},
    ("GET", "/history/{target}"): {"path": "/history/alice"},
    ("GET", "/history/{target}/detail"): {
        "path": "/history/alice/detail",
        "params": {"stream": "nope", "ref": "x", "history_id": "x"},
    },
    ("GET", "/questions/since"): {},
    ("POST", "/questions/{question}/decline"): {"path": "/questions/q1/decline"},
    ("GET", "/tree"): {},
    ("GET", "/summary"): {},
    ("GET", "/exchanges"): {},
    ("GET", "/turns"): {},
    ("GET", "/timeline"): {},
    ("GET", "/events"): {},
    ("GET", "/export"): {},
    ("GET", "/file"): {},
    ("GET", "/diff"): {"params": {"other": "mine-too"}},
    ("GET", "/questions/since"): {},
    ("POST", "/questions/{question}/decline"): {"path": "/questions/q/decline"},
    ("POST", "/questions/{question}/answer"): {
        "path": "/questions/q/answer",
        "json": {"action": "submit", "values": {}, "ts": 1.0},
    },
    ("GET", "/drives"): {},
    ("GET", "/subagents"): {},
    ("GET", "/subagents/conversation"): {
        "params": {"parent": "alice", "name": "x", "run": 0}
    },
    ("GET", "/search/status"): {},
    ("GET", "/search"): {"params": {"q": "marker", "mode": "fts"}},
    ("POST", "/search/prepare"): {},
    ("POST", "/search/build"): {"json": {}},
    ("WS", "/search/build"): {},
    # Former names of the routes above, without prepare.
    ("GET", "/memory/status"): {},
    ("GET", "/memory/search"): {"params": {"q": "marker", "mode": "fts"}},
    ("POST", "/memory/build"): {"json": {}},
    ("WS", "/memory/build"): {},
    ("POST", "/resume/preflight"): {"json": {}},
    ("POST", "/resume"): {"json": {}},
    ("PUT", "/summary/text"): {"json": {"text": "edited"}},
    ("PUT", "/title"): {"json": {"title": "edited"}},
    ("POST", "/summary/refresh"): {},
    ("PUT", "/project"): {"json": {"project_id": "{project}"}},
    ("POST", "/fork"): {},
    ("GET", "/give"): {},
    ("POST", "/give"): {"json": {"to": "ann"}},
    ("GET", "/deletion"): {},
    ("DELETE", ""): {},
    ("GET", _PEARL): {"path": "/alice/p1"},
    ("DELETE", _PEARL): {"path": "/alice/p1"},
    ("GET", _VERSION): {"path": "/alice/p1/versions/v1"},
    ("GET", f"{_VERSION}/content"): {"path": "/alice/p1/versions/v1/content"},
    ("POST", f"{_PEARL}/versions"): {
        "path": "/alice/p1/versions",
        "json": _OWN_VERSION,
    },
    ("POST", f"{_VERSION}/restore"): {"path": "/alice/p1/versions/v1/restore"},
    ("POST", f"{_PEARL}/state"): {
        "path": "/alice/p1/state",
        "json": {"state": {"a": 1}},
    },
    ("POST", f"{_PEARL}/messages"): {
        "path": "/alice/p1/messages",
        "json": {"name": "x"},
    },
    ("GET", f"{_PEARL}/give"): {"path": "/alice/p1/give"},
    ("POST", f"{_PEARL}/give"): {"path": "/alice/p1/give", "json": {"to": "ann"}},
}
# The sessions of this test lack what these need, so their own answer is an error.
INCOMPLETE = {
    "/history/{target}/detail",
    "/subagents/conversation",
    "/project",
    "/questions/{question}/decline",
    *(rest for _, rest in ROUTES if rest.startswith(_PEARL)),
}
# Reads the caller's own running sessions and opens no file.
LIVE_ONLY = {("WS", "/events")}


def _session(folder: Path, name: str, owner: str, started_by=()) -> Path:
    path = folder / f"{name}.kohakutr"
    folder.mkdir(parents=True, exist_ok=True)
    store = SessionStore(str(path))
    try:
        store.init_meta(name, "agent", "/cfg.yaml", str(folder), ["alice"])
        text = {"content": f"marker of-{owner}", "round": 1}
        store.append_event("alice", "user_input", text, turn_index=1)
        store.meta["title"] = f"title of-{owner}"
        add_owners(store, started_by)
    finally:
        store.close()
    art = folder / f"{name}.artifacts"
    art.mkdir()
    (art / "a.png").write_text(f"of-{owner}", encoding="utf-8")
    return path


class _Embedder(BaseEmbedder):
    dimensions = 2

    def encode(self, texts):
        return np.ones((len(texts), 2), dtype=np.float32)


@pytest.fixture
def host(tmp_path, monkeypatch):
    """Three accounts and the shared folder, each with a session named ``same``."""
    root = tmp_path / "config"
    root.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(root))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    monkeypatch.setattr(build_mod, "create_embedder", lambda _config: _Embedder())

    async def resumed(name, request, req, path, session_dir, factory, work, present):
        return {"path": str(path), "session_dir": str(session_dir)}

    monkeypatch.setattr(resume_mod, "_resume_session", resumed)
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    with connection() as conn:
        create_user(conn, "ann", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "ben", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "boss", "x", role="admin", bcrypt_rounds=ROUNDS)
    folders = {
        "ann": root / "users/1/sessions",
        "ben": root / "users/2/sessions",
        "boss": root / "users/3/sessions",
        "shared": root / "sessions",
    }
    for owner, folder in folders.items():
        _session(folder, "same", owner)
        _session(folder, f"only-{owner}", owner)
    _session(folders["ann"], "mine-too", "ann")
    (tmp_path / "code").mkdir()
    yield SimpleNamespace(root=root, code=tmp_path / "code", **folders)
    set_service(None)
    close_session_index()
    _reset_migration_state_for_tests()


def _app(mode="required", lab_mode="standalone", **auth):
    app = create_app(lab_mode="standalone", lab_bind="127.0.0.1:0")
    app.state.lab_mode = lab_mode
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS, **auth)
    return app


def _bearer(user_id: int) -> dict[str, str]:
    with connection() as conn:
        token, _row = create_token(conn, user_id, "test")
    return {"Authorization": f"Bearer {token}"}


def _named_routes(app) -> dict[tuple[str, str], list[str]]:
    """``(method, part after the name)`` → the URL templates that serve it."""
    found: dict[tuple[str, str], list[str]] = {}

    def walk(routes, prefix):
        for route in routes:
            inner = getattr(route, "original_router", None)
            if inner is not None:
                walk(inner.routes, prefix + (route.include_context.prefix or ""))
                continue
            template = prefix + getattr(route, "path", "")
            if named := PREFIX_RE.match(template):
                for method in getattr(route, "methods", None) or {"WS"}:
                    rest = template[named.end() :]
                    found.setdefault((method, rest), []).append(named.group())

    walk(app.routes, "")
    return found


def _ask(client, headers, method, url, spec) -> tuple[int, str]:
    if method == "WS":
        with client.websocket_connect(url, headers=headers) as socket:
            while "status" not in (frame := socket.receive_json()):
                pass
        return (200 if frame["status"] == "ok" else 404), str(frame)
    sent = {key: spec[key] for key in ("params", "json") if key in spec}
    answer = client.request(method, url, headers=headers, **sent)
    return answer.status_code, answer.text


def _files(*folders: Path) -> dict[Path, bytes]:
    return {
        path: path.read_bytes()
        for folder in folders
        for path in sorted(folder.rglob("*"))
        if path.is_file() and ".kt-index" not in path.name
    }


def _owners(client, headers, *names) -> list[str]:
    """Whose session each name opens, by the owner its first message names."""
    found = []
    for name in names:
        answer = client.get(f"/api/sessions/{name}/history/alice", headers=headers)
        owners = set(re.findall(r"of-(\w+)", answer.text))
        found.append("/".join(sorted(owners)) if answer.status_code == 200 else "")
    return found


class TestEveryRoute:
    def test_the_table_is_complete(self, host):
        assert set(_named_routes(_app())) == set(ROUTES) | LIVE_ONLY

    def test_a_name_opens_only_the_callers_own_session(self, host):
        app, ann = _app(), _bearer(ANN)
        others = _files(host.ben, host.boss, host.shared)
        forks = itertools.count()
        named = _named_routes(app)
        with TestClient(app) as client:
            made = client.post(
                "/api/projects", json={"path": str(host.code)}, headers=ann
            )
            assert made.status_code == 200, made.text
            # What deletes a session comes after all that need it.
            for method, rest in sorted(ROUTES, key=lambda route: route[1] == ""):
                spec = dict(ROUTES[method, rest])
                if "project_id" in spec.get("json", {}):
                    spec["json"] = {"project_id": made.json()["id"]}
                for prefix in named[method, rest]:

                    def ask(name):
                        if rest == "/fork":
                            spec["json"] = {"at_event_id": 1, "name": f"f{next(forks)}"}
                        url = prefix.format(session_name=name) + spec.get("path", rest)
                        status, text = _ask(client, ann, method, url, spec)
                        return status, text.replace(name, "NAME")

                    where = f"{method} {prefix}{rest}"
                    nobody = ask("nobody")
                    assert nobody[0] == 404, (where, nobody)
                    for name in ("only-ben", "only-boss", "only-shared"):
                        assert ask(name) == nobody, (where, name)
                    if rest == "/diff":
                        for name in ("only-ben", "only-shared"):
                            spec["params"] = {"other": name}
                            assert ask("only-ann")[0] == 404
                        spec["params"] = {"other": "mine-too"}
                    for name in ("same", "only-ann"):
                        if (host.ann / f"{name}.kohakutr").exists():
                            answer = ask(name)
                            assert answer != nobody, (where, answer)
                            assert not re.search(r"of-(ben|boss|shared)", answer[1])
                            assert answer[0] < 300 or rest in INCOMPLETE, (
                                where,
                                answer,
                            )
        assert _files(host.ben, host.boss, host.shared) == others


class TestWhoSeesTheSharedFolder:
    NAMES = ("same", "only-shared", "only-ben")

    def test_operators_and_lab_users_after_their_own(self, host):
        with TestClient(_app(admin_token="secret")) as client:
            ann = _bearer(ANN)
            assert _owners(client, ann, *self.NAMES) == ["ann", "", ""]
            operator = ann | {"X-Admin-Token": "secret"}
            assert _owners(client, operator, *self.NAMES) == ["ann", "shared", ""]
            wrong = ann | {"X-Admin-Token": "wrong"}
            assert _owners(client, wrong, *self.NAMES) == ["ann", "", ""]
            assert _owners(client, _bearer(BOSS), *self.NAMES) == ["boss", "shared", ""]
        with TestClient(_app(lab_mode="lab-host")) as client:
            assert _owners(client, _bearer(ANN), *self.NAMES) == ["ann", "shared", ""]

    def test_an_exact_shared_name_goes_before_a_part_of_an_own_one(self, host):
        _session(host.shared, "plan", "shared")
        _session(host.boss, "plan-b", "boss")
        with TestClient(_app()) as client:
            boss = _bearer(BOSS)
            assert _owners(client, boss, "plan", "plan-", "only-sh") == [
                "shared",
                "boss",
                "shared",
            ]
            for route in ("artifacts", "artifact-path"):
                art = client.get(f"/api/sessions/plan/{route}/a.png", headers=boss)
                assert art.status_code == 200
            assert Path(art.json()["path"]).parent.name == "plan.artifacts"

    def test_changes_reach_the_folder_the_session_is_in(self, host):
        boss = _bearer(BOSS)
        with TestClient(_app()) as client:

            def do(method, name, rest="", **sent):
                url = f"/api/sessions/{name}{rest}"
                answer = client.request(method, url, headers=boss, **sent)
                assert answer.is_success, answer.text
                return answer.json()

            listed = client.get("/api/sessions?refresh=true", headers=boss).json()
            names = sorted(row["name"] for row in listed["sessions"])
            assert names == ["only-boss", "only-shared", "same"]
            resumed = do("POST", "only-shared", "/resume")
            assert Path(resumed["session_dir"]) == host.shared
            do("POST", "only-shared", "/fork", json={"at_event_id": 1, "name": "f"})
            assert list(host.shared.glob("only-shared-f.kohakutr*"))
            do("DELETE", "same")
            assert not (host.boss / "same.kohakutr").exists()
            assert (host.shared / "same.kohakutr").exists()
            listed = client.get("/api/sessions", headers=boss).json()
            rows = {row["name"]: row["preview"] for row in listed["sessions"]}
            rows.pop("only-shared-f", None)
            assert rows == {
                "only-boss": "marker of-boss",
                "only-shared": "marker of-shared",
                "same": "marker of-shared",
            }
            do("DELETE", "only-shared")
            assert not (host.shared / "only-shared.kohakutr").exists()


class TestLists:
    def test_shared_sessions_are_listed_for_operators_and_who_started_them(self, host):
        _session(host.shared, "by-ann", "ann", [str(ANN)])
        _session(host.shared, "by-ben", "ben", [str(BEN)])
        _session(host.shared, "by-two", "two", [str(ANN), str(BEN)])

        def listed(client, headers, query="refresh=true"):
            answer = client.get(f"/api/sessions?{query}", headers=headers)
            assert answer.status_code == 200, answer.text
            body = answer.json()
            rows = {row["name"]: row["preview"] for row in body["sessions"]}
            assert len(rows) == len(body["sessions"])
            opened = _owners(client, headers, *rows)
            assert list(rows.values()) == [f"marker of-{who}" for who in opened]
            assert "owners" not in answer.text
            return sorted(rows), body["total"]

        with TestClient(_app(lab_mode="lab-host")) as client:
            ann = _bearer(ANN)
            mine = ["mine-too", "only-ann", "same"]
            names, total = listed(client, ann)
            assert (names, total) == (sorted(["by-ann", "by-two", *mine]), 5)
            pages = [listed(client, ann, f"limit=3&offset={at}") for at in (0, 3)]
            assert sorted(pages[0][0] + pages[1][0]) == names
            assert [total for _, total in pages] == [5, 5]
            assert listed(client, ann, "search=marker") == (names, 5)
            assert listed(client, ann, "search=only") == (["only-ann"], 1)
            # What names no owner opens by its full name; another account's by none.
            names = ("only-shared", "only-shar", "by-ben", "by-be", "by-tw")
            assert _owners(client, ann, *names) == ["shared", "", "", "", "two"]
            for name in ("by-ben", "by-be"):
                art = client.get(f"/api/sessions/{name}/artifacts/a.png", headers=ann)
                assert art.status_code == 404
                gone = client.delete(f"/api/sessions/{name}", headers=ann)
                assert gone.status_code == 404
            art = client.get("/api/sessions/by-ann/artifacts/a.png", headers=ann)
            assert art.status_code == 200
            for name in ("by-ann", "by-ben", "only-shared"):
                row = {"session_id": name, "session_dir": host.shared, "boot_id": "b"}
                live_sessions().add(host.shared / f"{name}.kohakutr", **row)

            def were_open(headers):
                answer = client.get("/api/sessions/restore-state", headers=headers)
                return sorted(row["session_id"] for row in answer.json()["rows"])

            # What runs from the shared folder is of the first administrator.
            assert were_open(ann) == []
            assert were_open(_bearer(BOSS)) == ["by-ann", "by-ben", "only-shared"]
            theirs = str(host.shared / "by-ben.kohakutr")
            for action in ("retry", "dismiss"):
                url = f"/api/sessions/restore-state/{action}"
                refused = client.post(url, json={"path": theirs}, headers=ann)
                assert refused.status_code == 403
            everything = ["by-ann", "by-ben", "by-two", "only-shared"]
            assert listed(client, _bearer(BOSS)) == (
                sorted([*everything, "only-boss", "same"]),
                6,
            )
        # A guest of a lab host starts sessions in nobody's name.
        with TestClient(_app("optional", lab_mode="lab-host")) as client:
            assert listed(client, {}) == ([], 0)
        with TestClient(_app("optional")) as client:
            assert listed(client, {}) == (sorted([*everything, "same"]), 5)
        with TestClient(_app(admin_token="secret")) as client:
            ann = _bearer(ANN)
            assert listed(client, ann) == (mine, 3)
            assert listed(client, ann | {"X-Admin-Token": "secret"}) == (
                sorted([*everything, *mine]),
                7,
            )

    def test_pearls_are_those_of_the_listed_sessions(self, host, monkeypatch):
        # On a slow computer one look does not read every session.
        monkeypatch.setattr(pearls, "READ_SECONDS", 60)
        owners = {"ann": [], "boss": [], "shared": [], "by-ann": [str(ANN)]}
        for owner, started_by in owners.items():
            folder = getattr(host, owner, host.shared)
            path = _session(folder, f"pearl-{owner}", owner, started_by)
            store = SessionStore(path)
            rel = store.write_artifact("pearls/docs/x.md", b"text of-" + owner.encode())
            rel = rel.relative_to(store.artifacts_dir).as_posix()
            title, kind = f"Doc of-{owner}", "text/markdown"
            version = new_version("p1", "doc", title, rel, media_type=kind)
            store.append_event("alice", "pearl_version", version, turn_index=1)
            store.close()

        def seen(client, headers):
            answer = client.get("/api/pearls?refresh=true", headers=headers)
            assert answer.status_code == 200, answer.text
            assert answer.json()["unread"] == 0
            assert not re.search("owners", answer.text)
            return sorted(set(re.findall(r"(?:Doc|text) of-([\w-]+)", answer.text)))

        with TestClient(_app(lab_mode="lab-host")) as client:
            assert seen(client, _bearer(ANN)) == ["ann", "by-ann"]
            assert seen(client, _bearer(BEN)) == []
            assert seen(client, _bearer(BOSS)) == ["boss", "by-ann", "shared"]
        with TestClient(_app()) as client:
            assert seen(client, _bearer(ANN)) == ["ann"]
            assert client.get("/api/pearls").status_code == 401
            # A session without a title is known by what was asked in it.
            asked = {"search": "doc marker", "kind": "doc"}
            found = client.get("/api/pearls", params=asked, headers=_bearer(ANN)).json()
            assert found["total"] == 1
            assert found["sessions"]["pearl-ann"]["agents"] == ["alice"]

    def test_no_row_count_or_snippet_of_another_user(self, host):
        lists = (
            "/api/sessions?refresh=true",
            "/api/sessions?search=marker",
            "/api/sessions?search=title",
            "/api/persistence/saved?full_rescan=true",
            "/api/sessions/open",
            "/api/projects",
        )
        with TestClient(_app()) as client:
            ann = _bearer(ANN)
            for url in lists:
                answer = client.get(url, headers=ann)
                assert answer.status_code == 200, url
                assert not re.search(r"(of|only)-(ben|boss|shared)", answer.text), url
            # The list of the administrator shows one of two files with the same name.
            for user, listed, files in ((ANN, 3, 3), (BOSS, 3, 4)):
                login = _bearer(user)
                assert client.get(lists[0], headers=login).json()["total"] == listed
                for base in ("/api/sessions", "/api/persistence/saved"):
                    for sums, count in (("stats", listed), ("disk-usage", files)):
                        told = client.get(f"{base}/{sums}", headers=login).json()
                        assert told["count"] == count, (user, sums)


class TestWithoutAccounts:
    def test_one_folder_and_one_lookup(self, host, monkeypatch):
        looked = []
        real = folders_mod.resolve_session_path

        def count(name, folder, **options):
            looked.append((name, Path(folder), options.get("partial", True)))
            return real(name, folder, **options)

        monkeypatch.setattr(folders_mod, "resolve_session_path", count)
        with TestClient(_app("off")) as client:
            assert _owners(client, {}, "only-sh", "only-ann") == ["shared", ""]
            assert looked == [
                ("only-sh", host.shared, True),
                ("only-ann", host.shared, True),
            ]
            looked.clear()
            stats = client.get("/api/sessions/stats").json()
            assert stats["count"] == 2 and looked == []


def test_a_folder_given_twice_is_one(tmp_path):
    folders = SessionFolders(tmp_path, tmp_path / "x" / "..")
    assert folders.attempts() == [(tmp_path, True)]
    assert folders.own == folders.widest == tmp_path
    if os.name == "nt":
        assert (
            len(SessionFolders(tmp_path, Path(str(tmp_path).upper())).attempts()) == 1
        )


def test_only_these_modules_know_the_folder_of_the_whole_server():
    """A route that finds it by itself would show one account the sessions of all."""
    package = Path(api.__file__).parent
    knowing = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if "_session_dir()" in path.read_text(encoding="utf-8")
    }
    assert knowing == {
        "account_mode.py",
        "auth/carry_over.py",
        "auth/accounts/first_admin.py",
        "auth/namespace.py",
        "restore/boot.py",
        "deps.py",
        "lifespan.py",
        "managers/keeper.py",
        "push/push.py",
        "caller/session_folders.py",
    }
