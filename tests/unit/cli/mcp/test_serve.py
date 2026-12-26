"""MCP CLI reports machine-readable failures without credential output."""

import io
import json
import os
import subprocess
import sys

import pytest

from kohakuterrarium.cli.mcp import serve
from kohakuterrarium.hosting.records import workspace_identity, write_json
from kohakuterrarium.mcp_server.endpoint import EndpointStore
from kohakuterrarium.utils.file.lock import FileLock

from tests.unit.cli.mcp.conftest import mcp_serve


def test_home_override_precedes_framework_logging(tmp_path):
    old, target = tmp_path / "inherited", tmp_path / "target"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "kohakuterrarium",
            "mcp-serve",
            "workspace",
            "list",
            "--home-dir",
            str(target),
            "--json",
        ],
        env={**os.environ, "KT_CONFIG_DIR": str(old)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["workspaces"] == []
    assert not list(old.rglob("*.log")), "bootstrap logged into another environment"
    assert list(target.rglob("*.log"))


def test_status_prints_management_failure_separately_from_ingress(tmp_path, capsys):
    store = EndpointStore(tmp_path / "home")
    record = store.configure(public_origin="https://example.com", tunnel="external")
    store.save_active("run", record)
    write_json(
        store.runtime_path,
        {
            "run_id": "run",
            "state": "degraded",
            "local_ready": True,
            "public_ready": True,
            "management": {
                "protocol_version": 1,
                "state": "failed",
                "error": "Management consumer exited; restart",
            },
        },
    )
    with store.instance_lock:
        assert mcp_serve(store.home_dir, "status") == 0
    output = capsys.readouterr().out
    assert "degraded" in output and "Management consumer exited" in output
    assert output.count(" yes") == 2
    assert record.secret not in output


def test_setup_script_contract(tmp_path, capsys):
    setup = ("setup", "--non-interactive", "--json", "--mode", "external")
    address = ("--origin", "https://example.com")
    assert mcp_serve(tmp_path / "state", *setup, *address) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "configured" and not result["running"]
    assert "secret" not in json.dumps(result)


def test_setup_non_tty_missing_input_never_prompts(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert mcp_serve(tmp_path / "state", "setup", "--json") == 1
    assert "origin" in json.loads(capsys.readouterr().out)["error"]


@pytest.mark.parametrize("json_output", [False, True])
def test_rotate_is_explicit_noninteractive_and_never_prints_credentials(
    tmp_path, monkeypatch, capsys, json_output
):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    store = EndpointStore(tmp_path / "state")
    original = store.configure(public_origin="https://example.com", tunnel="external")
    rotate = ("rotate", *(["--json"] if json_output else []))
    with FileLock(store.instance_lock.path):
        assert mcp_serve(store.home_dir, *rotate) == 1
    failure = capsys.readouterr().out
    assert original.secret not in failure
    assert store.load() == original
    if json_output:
        assert "error" in json.loads(failure)
    assert mcp_serve(store.home_dir, *rotate) == 0
    output = capsys.readouterr().out
    rotated = store.load()
    assert rotated.secret != original.secret
    assert original.secret not in output and rotated.secret not in output
    assert "/mcp/" not in output
    if json_output:
        result = json.loads(output)
        assert result["rotated"] is True
        assert result["state"] == "stopped" and result["running"] is False
    else:
        assert "start" in output and "url" in output


def test_start_makes_the_current_folder_a_workspace(tmp_path, monkeypatch, capsys):
    store = EndpointStore(tmp_path / "home")
    monkeypatch.setattr(
        serve,
        "start",
        lambda store, *, temporary, wait: {
            "state": "offline",
            "home_dir": str(store.home_dir),
        },
    )
    project, user = tmp_path / "my project", tmp_path / "user"
    twin, inner = tmp_path / "b" / "my project", project / "src"
    for folder in (inner, twin, user):
        folder.mkdir(parents=True)
    monkeypatch.setattr(serve.Path, "home", lambda: user)

    def run_in(folder):
        monkeypatch.chdir(folder)
        mcp_serve(store.home_dir, "start")
        out = capsys.readouterr().out
        return out, {name: e.path for name, e in store.registry.read().items()}

    store.configure(public_origin="https://example.com", tunnel="external")
    out, entries = run_in(user)
    assert "no workspace yet" in out and entries == {}
    out, entries = run_in(project)
    assert "now the workspace my-project." in out
    assert entries == {"my-project": workspace_identity(project)}
    for known in (project, inner, user, tmp_path.anchor):
        out, after = run_in(known)
        assert after == entries and "workspace" not in out
    out, entries = run_in(twin)
    assert "now the workspace my-project-2." in out
    assert entries["my-project-2"] == workspace_identity(twin)
