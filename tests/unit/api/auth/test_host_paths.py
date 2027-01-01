"""An ordinary user cannot name the host's own data in any request.

``TestHostPaths`` pins what counts as the same place on disk. ``TestEveryRoute``
walks the routes ``create_app`` mounts and puts another user's folder into each
parameter, so a new route that takes a path is covered as soon as it exists.
"""

import ctypes
import importlib
import os
import pkgutil
import re
import subprocess
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import fastapi.routing
import pytest
from fastapi import FastAPI, HTTPException, Request, WebSocket, params
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium import api
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.host_paths import (
    _PATH_KEY_RE,
    PROSE_KEYS,
    HostPathMiddleware,
    HostPaths,
)
from kohakuterrarium.api.caller.conversation_media import ConversationMedia
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.attach import files as files_routes
from kohakuterrarium.api.ws.files import _AllowedChanges
from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.packages import locations
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.network.one_loop_client import one_loop_client

ROUNDS = 4
PASSED = 418
WINDOWS = os.name == "nt"
ANN, BEN = 1, 2


@pytest.fixture
def host(tmp_path, monkeypatch):
    """A config folder with two users in it, next to an ordinary project."""
    root = tmp_path / "host" / "config long name"
    for folder in (
        "users/1/sessions",
        "users/2/sessions/s.artifacts",
        "sessions",
        "packages/pack/creatures",
        "project/creatures",
        "work/thing",
    ):
        (root / folder).mkdir(parents=True)
    for file in ("config.toml", "api_keys.yaml", "users/2/sessions/s.kohakutr.v2"):
        (root / file).write_text("secret", encoding="utf-8")
    (tmp_path / "code").mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(root))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    monkeypatch.setattr(locations, "PACKAGES_DIR", root / "packages")
    monkeypatch.chdir(tmp_path)
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        create_user(conn, "ann", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "ben", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "boss", "x", role="admin", bcrypt_rounds=ROUNDS)
    yield SimpleNamespace(root=root, ben=root / "users" / "2", outside=tmp_path)
    set_service(None)
    _reset_migration_state_for_tests()


def _short(path: Path) -> str:
    buffer = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 600)
    return buffer.value


def _volume(path: Path) -> str:
    buffer = ctypes.create_unicode_buffer(100)
    ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(path.anchor, buffer, 100)
    return buffer.value + str(path)[len(path.anchor) :]


def _junction(path: Path) -> str:
    link = path.parents[3] / "junction"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(path)], check=True)
    return str(link)


def _symlink(path: Path) -> str:
    link = path.parents[3] / "symlink"
    try:
        link.symlink_to(path, target_is_directory=True)
    except OSError:
        pytest.skip("this account may not make symlinks")
    return str(link)


def _share(path: Path, host="localhost") -> str:
    share = f"\\\\{host}\\{path.drive[0]}$\\{str(path)[3:]}"
    if not os.path.exists(share):
        pytest.skip("the drive has no administrative share")
    return share


FORMS = {
    "plain": str,
    "dots": lambda p: str(p / ".." / "2"),
    "missing dots": lambda p: str(p.parent / "nobody" / ".." / "2"),
    "trailing separator": lambda p: str(p) + os.sep,
    "file url": lambda p: p.as_uri(),
    "symlink": _symlink,
}
WINDOWS_FORMS = {
    "upper case": lambda p: str(p).upper(),
    "forward slashes": lambda p: p.as_posix(),
    "short name": _short,
    "junction": _junction,
    "extended": lambda p: "\\\\?\\" + str(p),
    "device": lambda p: "\\\\.\\" + str(p),
    "volume": _volume,
    "share": _share,
    "share by address": lambda p: _share(p, "127.0.0.1"),
    "extended share": lambda p: "\\\\?\\UNC" + _share(p)[1:],
    "directory stream": lambda p: str(p) + "::$INDEX_ALLOCATION",
    "trailing dot": lambda p: str(p) + ".",
    "drive relative": lambda p: p.drive + os.path.relpath(p),
}


class TestHostPaths:
    @pytest.mark.parametrize("form", FORMS | (WINDOWS_FORMS if WINDOWS else {}))
    def test_every_spelling_of_another_users_folder_is_refused(self, host, form):
        spelled = (FORMS | WINDOWS_FORMS)[form](host.ben)
        paths = HostPaths(ANN)
        assert paths.refuses(spelled)
        # A file that does not exist yet has no identity of its own.
        assert paths.refuses(f"{spelled}/new/file.txt", "write")
        assert paths.names_refused_path({"pwd": spelled})
        assert not HostPaths(BEN).refuses(spelled)

    def test_the_rest_of_the_config_folder(self, host):
        paths = HostPaths(ANN)
        for name in (
            "",
            "config.toml",
            "auth.db",
            "api_keys.yaml",
            "sessions",
            "users",
        ):
            assert paths.refuses(host.root / name), name
        for name in ("users/1", "users/1/sessions/x", "project/creatures/a", "work/b"):
            assert not paths.refuses(host.root / name, "write"), name
        package = host.root / "packages" / "pack"
        assert not paths.refuses(package)
        assert paths.refuses(package, "write") and paths.refuses(package, "whole")
        assert HostPaths(None).refuses(host.root / "users" / "1")
        assert not HostPaths(everything=True).refuses(host.root, "whole")

    def test_moving_or_deleting_a_folder_above_is_refused(self, host):
        paths = HostPaths(ANN)
        for above in host.root.parents:
            assert paths.refuses(above, "whole"), above
            assert not paths.refuses(above, "read"), above
        assert not paths.refuses(host.outside / "code", "whole")

    def test_data_kept_outside_the_config_folder(self, host, monkeypatch):
        kept = host.outside / "kept"
        (kept / "sessions").mkdir(parents=True)
        for name in ("auth.db", "auth.db-wal", "token", "note.txt"):
            (kept / name).write_text("x", encoding="utf-8")
        monkeypatch.setenv("KT_AUTH_DB", str(kept / "auth.db"))
        monkeypatch.setenv("KT_SESSION_DIR", str(kept / "sessions"))
        monkeypatch.setenv("KT_AUTH_ADMIN_TOKEN_FILE", str(kept / "token"))
        paths = HostPaths(ANN)
        for name in ("auth.db", "auth.db-wal", "auth.db-shm", "token", "sessions/a"):
            assert paths.refuses(kept / name), name
        assert paths.refuses(kept, "whole")
        assert not paths.refuses(kept / "note.txt", "write")
        os.link(kept / "auth.db", kept / "other name")
        assert paths.refuses(kept / "other name")

    def test_paths_are_found_inside_a_request(self, host, monkeypatch):
        paths = HostPaths(ANN)
        ben = str(host.ben)
        for body in (
            {"args": f"  {ben} "},
            {"args": f'"{ben}"'},
            {"members": {"a": [{"deep": ben}]}},
            {"overrides": {ben: "x"}},
            {"content": [{"image_url": {"url": host.ben.as_uri()}}]},
            {"path": "@x/../host/config long name/users/2"},
            {"name": "x/../host/config long name/users/2/new"},
            {"path": "~nobody/../host/config long name/users/2"},
            {"path": "~/../host/config long name/users/2"},
            {"path": "file:/../host/config long name/users/2"},
            {"path": "data:/../host/config long name/users/2"},
            {"path": "x/../" * 7000 + "host/config long name/users/2"},
        ):
            assert paths.names_refused_path(body), body
        for body in (
            {"content": ben, "text": ben},
            {"url": "https://example.test/a", "image": "data:image/png;base64,AAAA"},
            {"model": "vendor/model", "path": "@pack/creatures", "n": 3, "none": None},
        ):
            assert not paths.names_refused_path(body), body
        # Names only count as paths where one of them exists.
        monkeypatch.chdir(host.root)
        assert paths.names_refused_path({"config_path": "sessions"})
        assert not paths.names_refused_path({"name": "sessions", "path": "missing"})
        assert paths.names_refused_path({"base": "../2"}, base=host.root / "users/1")

    def test_a_link_before_dots_counts_as_followed_and_as_text(self, host):
        paths = HostPaths(ANN)
        inside = Path(_symlink(host.root / "users" / "1" / "sessions"))
        followed = f"{inside}/../../2"
        as_text = f"{inside}/../config long name/users/2"
        for spelled in (as_text, as_text.removeprefix(f"{host.outside}{os.sep}")):
            assert paths.refuses(spelled), spelled
            assert paths.names_refused_path({"path": spelled}), spelled
        if not WINDOWS:
            assert paths.refuses(followed)
            assert paths.names_refused_path({"path": followed})

    @pytest.mark.skipif(WINDOWS, reason="a share or a separator on Windows")
    def test_slashes_on_posix(self, host):
        paths = HostPaths(ANN)
        for spelled in (f"/{host.ben}", str(host.ben).replace("/", "///")):
            assert paths.refuses(spelled), spelled
            assert paths.names_refused_path({"path": spelled}), spelled
        # A backslash is an ordinary character of a name.
        assert not paths.names_refused_path({"path": str(host.ben).replace("/", "\\")})

    def test_urls(self, host):
        paths = HostPaths(ANN)
        assert not paths.refuses_url("/api/sessions/s/artifacts/image..1.png")
        assert paths.refuses_url("/api/files/a/../b")
        assert paths.refuses_url("/api/sessions/..\\users\\2\\sessions\\s/history")
        if WINDOWS:
            assert paths.refuses_url(f"/api/sessions/{host.ben}\\sessions\\s/history")

    def test_listings_leave_refused_entries_out(self, host):
        def node(path, *children):
            return {"path": str(path), "children": list(children)}

        tree = node(host.root.parent, node(host.root, node(host.ben)))
        tree["children"].append(node(host.outside / "code"))
        pruned = HostPaths(ANN).prune(tree)
        assert [c["path"] for c in pruned["children"]] == [str(host.outside / "code")]

    async def test_a_watcher_leaves_refused_changes_out(self, host):
        show = _AllowedChanges(HostPaths(ANN))
        hidden = {"abs_path": str(host.ben / "a")}
        shown = {"abs_path": str(host.outside / "code" / "a")}
        assert await show({"type": "ready"}) == {"type": "ready"}
        assert await show({"type": "change", "changes": [hidden]}) is None
        seen = await show({"type": "change", "changes": [hidden, shown]})
        assert seen == {"type": "change", "changes": [shown]}


def _app(mode="required", **auth) -> FastAPI:
    app = create_app(
        lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="worker-token"
    )
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS, **auth)
    return app


def _bearer(user_id: int) -> dict[str, str]:
    with connection() as conn:
        token, _row = create_token(conn, user_id, "test")
    return {"Authorization": f"Bearer {token}"}


def _inputs(dependant) -> tuple[set[str], set[str], list[str]]:
    """Names of the query and body parameters, and of body parts that are not JSON."""
    query = {f.alias for f in dependant.query_params}
    body: set[str] = set()
    raw: list[str] = []
    for field in dependant.body_params:
        model = getattr(field.field_info, "annotation", None)
        body |= set(getattr(model, "model_fields", None) or {field.name})
        if isinstance(field.field_info, params.Form):
            raw.append(field.name)
    for inner in dependant.dependencies:
        more = _inputs(inner)
        query, body, raw = query | more[0], body | more[1], raw + more[2]
    return query, body, raw


def _routes(app) -> list[tuple[str, str, object]]:
    """``(method, path template, dependant)`` of every API route and socket."""
    found = []

    def walk(routes, prefix):
        for route in routes:
            inner = getattr(route, "original_router", None)
            if inner is not None:
                walk(inner.routes, prefix + (route.include_context.prefix or ""))
            elif hasattr(route, "dependant"):
                for method in getattr(route, "methods", None) or {"WS"}:
                    found.append((method, prefix + route.path, route.dependant))

    walk(app.routes, "")
    return [r for r in found if r[1].startswith(("/api/", "/ws/"))]


@pytest.fixture
def stop_before_handlers(monkeypatch):
    """End every request once its dependencies ran, so no handler does anything."""
    solve = fastapi.routing.solve_dependencies

    async def solve_and_stop(**kwargs):
        await solve(**kwargs)
        raise HTTPException(PASSED)

    monkeypatch.setattr(fastapi.routing, "solve_dependencies", solve_and_stop)


def _refused(client, method, path, headers, query=None, body=None) -> bool:
    """Whether the request was refused for a path it names."""
    if method == "WS":
        with pytest.raises(WebSocketDenialResponse) as denied:
            with client.websocket_connect(
                path, headers=headers, params=query or {}
            ) as _socket:
                pass
        answer = denied.value
    else:
        answer = client.request(method, path, headers=headers, params=query, json=body)
    if answer.status_code != 403:
        return False
    return answer.json()["detail"].get("error") == "host_path_refused"


def _addresses_of_gates() -> set[str]:
    """Each address, or its beginning, by which something in front of the routes decides."""
    found = set()
    for _, name, _ in pkgutil.walk_packages(api.__path__, f"{api.__name__}."):
        if ".routes" in name:
            continue
        for value in vars(importlib.import_module(name)).values():
            several = isinstance(value, tuple | list | set | frozenset | dict)
            for one in value if several else (value,):
                if isinstance(one, re.Pattern) and isinstance(one.pattern, str):
                    one = re.match(r"\^?([\w/.-]*)", one.pattern)[1]
                if isinstance(one, str) and re.match(r"/(api|ws)/[^{]+$", one):
                    found.add(one)
    return found


def _takes(template: str, address: str) -> bool:
    """Whether a route can be asked for by something that begins with ``address``."""
    *whole, last = zip(address.split("/"), template.split("/"))
    return address.count("/") <= template.count("/") and (
        all("{" in there or there == part for part, there in whole)
        and ("{" in last[1] or last[1].startswith(last[0]))
    )


def test_gates_and_routes_read_an_address_alike():
    """``%2F`` is a slash for a gate and may be a sign in a name for a route."""
    templates = {path for _, path, _ in _routes(_app())}
    addresses = _addresses_of_gates()
    assert {"/api/files/beside/", "/api/files/upload", "/api/auth/login"} <= addresses
    for address in addresses:
        _, first, *parts = address.split("/")
        for signs in product("/\ufdd0", repeat=len(parts)):
            sent = f"/{first}" + "".join(map("".join, zip(signs, parts)))
            if "\ufdd0" in signs and sent.startswith(("/api/", "/ws/")):
                assert [one for one in templates if _takes(one, sent)] == [], sent


@pytest.mark.usefixtures("stop_before_handlers")
class TestEveryRoute:
    @pytest.mark.timeout(240)  # About 850 requests, half a minute on a free machine.
    def test_no_parameter_takes_another_users_folder(self, host):
        app = _app()
        with one_loop_client(app, raise_server_exceptions=False) as client:
            ann, boss = _bearer(ANN), _bearer(3)
            ben = str(host.ben)
            open_, asked = [], set()
            for method, template, dependant in _routes(app):
                path = re.sub(r"\{[^}]+\}", "x", template)
                query, body, raw = _inputs(dependant)
                assert raw == [], f"{template} takes a form, which nothing checks"
                tries = [({name: ben}, None) for name in query]
                tries += [(None, {name: ben}) for name in body - PROSE_KEYS]
                for values, sent in tries:
                    asked.add((method, template, *(values or sent)))
                    if not _refused(client, method, path, ann, values, sent):
                        open_.append((method, template, values or sent))
                for step in (r"..%5Cusers%5C2", r"..%2Fusers%2F2"):
                    stepping = re.sub(r"\{[^}]+\}", step, template)
                    if "{" in template and not _refused(client, method, stepping, ann):
                        open_.append((method, stepping))
            assert open_ == []
            # The walk must see the routes that are known to take paths.
            assert {
                ("GET", "/api/files/read", "path"),
                ("POST", "/api/files/rename", "new_path"),
                ("POST", "/api/sessions/active/creature", "pwd"),
                ("POST", "/api/sessions/active/creature", "config_path"),
                (
                    "PUT",
                    "/api/sessions/{session_id}/creatures/{creature_id}/working-dir",
                )
                + ("path",),
                (
                    "GET",
                    "/api/sessions/{session_id}/creatures/{creature_id}/diff",
                    "root",
                ),
                ("POST", "/api/projects", "path"),
                ("POST", "/api/sessions/restore-state/retry", "path"),
            } <= asked
            for method, template, name in asked:
                if _PATH_KEY_RE.search(name) and method != "WS":
                    path = re.sub(r"\{[^}]+\}", "x", template)
                    assert not _refused(
                        client, method, path, boss, {name: ben}, {name: ben}
                    )

    def test_free_text_is_not_named_like_a_path(self):
        assert [key for key in PROSE_KEYS if _PATH_KEY_RE.search(key)] == []

    @pytest.mark.parametrize("mode", ["off", "optional", "required"])
    def test_who_is_asked(self, host, mode):
        client = TestClient(
            _app(mode, admin_token="secret"), raise_server_exceptions=False
        )
        ask = ("GET", "/api/files/read")
        query = {"path": str(host.ben)}
        on = mode != "off"
        assert _refused(client, *ask, _bearer(ANN), query) is on
        assert _refused(client, *ask, _bearer(BEN), query) is False
        assert _refused(client, *ask, {"X-Admin-Token": "secret"}, query) is False
        wrong = _bearer(ANN) | {"X-Admin-Token": "wrong"}
        assert _refused(client, *ask, wrong, query) is on
        # Without a login only the login gate of ``required`` answers first.
        assert _refused(client, *ask, {}, query) is (mode == "optional")


async def test_a_creature_working_above_the_host_data_does_not_open_it(host):
    (host.outside / "code" / "mine.txt").write_text("mine", encoding="utf-8")
    engine = await TestTerrariumBuilder().with_creature("c").build()
    creature = engine.get_creature("c")
    creature.agent.executor = SimpleNamespace(_working_dir=str(host.outside))
    scope = {
        "session": creature.graph_id,
        "creature": "c",
        "service": lambda: LocalTerrariumService(engine),
        "files": None,
    }
    secret = "host/config long name/users/2/sessions/s.kohakutr.v2"
    request = Request({"type": "http", "headers": []})
    folders = SessionFolders(host.outside / "no sessions")

    def raw(*, paths, **asked):
        media = ConversationMedia(scope["service"], folders, paths)
        return files_routes.read_file_raw(request, media=media, paths=paths, **asked)

    for read in (files_routes.read_file, raw):
        with pytest.raises(WorkspaceFileError) as refused:
            await read(path=secret, paths=HostPaths(ANN), **scope)
        assert refused.value.code == "denied"
        await read(path=secret, paths=HostPaths(everything=True), **scope)
        await read(path=secret, paths=HostPaths(BEN), **scope)
        await read(path="code/mine.txt", paths=HostPaths(ANN), **scope)


def test_a_socket_answers_a_refused_frame_and_stays_open(host):
    app = FastAPI()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=ROUNDS)
    app.add_middleware(HostPathMiddleware)

    @app.websocket("/ws/echo")
    async def echo(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json(await websocket.receive_json())

    image = {"type": "image_url", "image_url": {"url": host.ben.as_uri()}}
    typed = {"type": "input", "data": str(host.ben)}
    with TestClient(app).websocket_connect("/ws/echo", headers=_bearer(ANN)) as socket:
        socket.send_json({"type": "input", "content": [image]})
        assert socket.receive_json()["type"] == "error"
        socket.send_json(typed)
        assert socket.receive_json() == typed
