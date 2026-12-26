"""The start at login of the KT server of one config folder."""

import json
import os

import pytest

from kohakuterrarium.hosting.at_login.server import RUN_COMMAND, ServerStart
from kohakuterrarium.hosting.at_login.worker import (
    LoginStart,
    installed,
    installed_from,
)
from tests.helpers.system.login_starts import SYSTEMS, use_system

WORKER = {"host_url": "ws://h", "host_token": "t", "client_name": "gpu"}


@pytest.fixture(params=sorted(SYSTEMS))
def system(request, monkeypatch):
    return use_system(monkeypatch, request.param)


def test_a_server_and_a_worker_of_one_folder_do_not_touch_each_other(system, tmp_path):
    server, worker = ServerStart(tmp_path), LoginStart(tmp_path)
    worker.on(WORKER, {})
    server.on(["--port", "9000"], {})
    assert [start.name for start in installed()] == [worker.name]
    assert [start.home for start in installed(ServerStart)] == [server.home]
    assert "lab-client" in worker.order_file.read_text(encoding="utf-8")
    server.off()
    assert worker.is_on() and not worker.missing() and not server.is_on()


def test_only_the_server_of_a_removed_install_is_found(system, tmp_path):
    runtime, server = tmp_path / "runtime", ServerStart(tmp_path / "home")
    server.on([], {})
    keeper = system.read(server.name)[1]
    for folder, found in ((tmp_path / "runtime2", []), (runtime, [server.name])):
        system.write(server.name, [str(folder / "python"), keeper])
        starts = installed_from([runtime], ServerStart)
        assert [start.name for start in starts] == found
    assert installed_from([runtime]) == []


def test_a_login_starts_it_as_it_is_set_up_here(system, tmp_path, monkeypatch):
    """Without its protection it would be open to whoever reaches the port."""
    monkeypatch.chdir(tmp_path)
    server = ServerStart(tmp_path / "home")
    here = {
        "KT_HOST_TOKEN": "s3cret",
        "KT_AUTH_MULTI_USER": "1",
        "KT_SESSION_DIR": "sessions",
        "KT_CONFIG_DIR": "home",
        "KT_HTTP_PORT": "",
        "OPENAI_API_KEY": "sk-not-kept",
    }
    server.on(["--host", "0.0.0.0"], here)
    order = json.loads(server.order_file.read_text(encoding="utf-8"))
    assert order["command"][-3:] == [RUN_COMMAND, "--host", "0.0.0.0"]
    assert server.options() == ["--host", "0.0.0.0"]
    kept = {name: value for name, value in order["env"].items() if name[:3] == "KT_"}
    assert kept == {
        "KT_HOST_TOKEN": "s3cret",
        "KT_AUTH_MULTI_USER": "1",
        "KT_SESSION_DIR": str(tmp_path / "sessions"),
        "KT_CONFIG_DIR": str(tmp_path / "home"),
    }
    assert "sk-not-kept" not in server.order_file.read_text(encoding="utf-8")
    assert not any("s3cret" in part for part in system.read(server.name))
    if os.name == "posix":
        assert server.order_file.stat().st_mode & 0o077 == 0
