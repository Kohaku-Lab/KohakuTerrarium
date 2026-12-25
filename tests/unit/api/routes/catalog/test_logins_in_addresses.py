"""A repository or library behind a login: used with it, and never told with it."""

import base64
import json
import os
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import pytest
import yaml

from kohakuterrarium.packages import git_backend
from kohakuterrarium.packages.installed import record as record_of
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.utils.logging import current_log_path, enable_file_logging
from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.waiting import wait_until

LOGIN = "somebody:hunter2-canary"
BASIC = "Basic " + base64.b64encode(LOGIN.encode()).decode()


class _Guarded(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Authorization") == BASIC:
            super().do_GET()
        else:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="test"')
            self.send_header("Content-Length", "0")
            self.end_headers()

    def log_message(self, *_):
        pass


def _git(*words):
    who = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
    subprocess.run(["git", *who, *map(str, words)], check=True, capture_output=True)


@pytest.fixture
def served(tmp_path, monkeypatch):
    """The addresses, with and without a login, of a server that wants one."""
    enable_file_logging()
    # The git of this machine must not keep the login for its user, nor ask for one.
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    work, shown = tmp_path / "walker", tmp_path / "served"
    work.mkdir()
    shown.mkdir()
    (work / "kohaku.yaml").write_text("name: walker\nversion: '1.0'\n")
    _git("init", work)
    _git("-C", work, "add", ".")
    _git("-C", work, "commit", "-m", "1.0")
    _git("clone", "--bare", work, shown / "walker.git")
    _git("-C", shown / "walker.git", "update-server-info")
    server = LocalHTTPServer(("127.0.0.1", 0), partial(_Guarded, directory=str(shown)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = f"127.0.0.1:{server.server_port}"
    try:
        yield shown, f"http://{LOGIN}@{host}", f"http://{host}"
    finally:
        server.shutdown()
        server.server_close()


def _is_gone(path: Path) -> bool:
    """Take ``path`` away; Windows keeps it while the server still reads it."""
    try:
        path.unlink()
    except PermissionError:
        return False
    return True


def _logged() -> str:
    return current_log_path().read_text(encoding="utf-8")


async def test_a_package_behind_a_login(shelf, served):
    _, address, bare = served
    shelf.packages.mkdir()
    source = f"{address}/walker.git"
    told = [await shelf.ask("POST", "/marketplace/install", spec=source)]
    record = shelf.packages / "walker" / ".kt_install_info.json"
    assert json.loads(record.read_text())["source"] == f"{bare}/walker.git"
    # The update still signs in: git keeps the address for itself.
    told.append(await shelf.ask("POST", "/packages/walker/update"))
    told.append(await shelf.ask("GET", "/packages"))
    assert record_of.installs_again("walker") == f"{bare}/walker.git"
    # A record that an older KT wrote.
    record.write_text(json.dumps({"source": source}))
    assert record_of.installs_again("walker") == f"{bare}/walker.git"
    assert "walker.git" in _logged()
    assert "canary" not in json.dumps(told) + _logged()


@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize(
    ("route", "field", "status"),
    [("/marketplace/install", "spec", 500), ("/packages/install", "url", 400)],
)
async def test_a_failed_install_does_not_tell_the_login(
    shelf, served, monkeypatch, native, route, field, status
):
    monkeypatch.setattr(git_backend, "_has_native_git", lambda: native)
    ask = {field: f"{served[1]}/gone.git"}
    answer = await shelf.ask("POST", route, status, **ask)
    assert "Git clone failed" in answer["detail"]
    assert "gone.git" in _logged()
    assert "canary" not in answer["detail"] + _logged()


async def test_a_library_behind_a_login(shelf, served, monkeypatch):
    shown, address, bare = served
    monkeypatch.setenv("KT_CONFIG_DIR", str(shelf.home / "config"))
    marketplace.invalidate_cache()
    package = {"name": "walker", "repo": f"{address}/walker.git"}
    package["versions"] = [{"tag": "v1"}]
    (shown / "registry.yaml").write_text(yaml.safe_dump({"packages": [package]}))
    library = f"{address}/registry.yaml"
    try:
        told = [await shelf.ask("POST", "/marketplace/sources", url=library)]
        told.append(await shelf.ask("POST", "/marketplace/sources", 400, url=library))
        name = told[0]["added"]["alias"]
        assert name == told[0]["added"]["url"] == f"{bare}/registry.yaml"
        default = marketplace.DEFAULT_SOURCE_ALIAS
        await shelf.ask("DELETE", f"/marketplace/sources?target={default}")
        found = await shelf.ask("GET", "/marketplace/packages")
        assert [one["name"] for one in found["packages"]] == ["walker"]
        await wait_until(
            lambda: _is_gone(shown / "registry.yaml"), what="the server to close it"
        )
        await shelf.ask("POST", "/marketplace/refresh")
        silent = await shelf.ask("GET", "/marketplace/packages")
        assert "404" in silent["unanswered"][0]["error"]
        told += [found, silent]
        await shelf.ask("DELETE", f"/marketplace/sources?target={name}")
        gone = await shelf.ask("GET", "/marketplace/sources")
        assert name not in json.dumps(gone)
        assert "registry.yaml" in _logged()
        assert "canary" not in json.dumps(told) + _logged()
    finally:
        marketplace.invalidate_cache()
