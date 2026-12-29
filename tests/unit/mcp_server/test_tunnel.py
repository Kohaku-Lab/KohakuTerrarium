"""The tunnel program: neither its words nor its errors tell a secret, and it ends with KT."""

import os
import sys
import threading

import pytest

from kohakuterrarium.mcp_server import tunnel
from kohakuterrarium.mcp_server.endpoint import Endpoint
from kohakuterrarium.mcp_server.tunnel import (
    cloudflare_command,
    ngrok_command,
    run_owned,
)
from tests.helpers.waiting import wait_until_sync


def _record(**settings):
    return Endpoint(
        home_dir="home",
        public_origin="https://mcp.example.com",
        secret="s" * 43,
        port=9123,
        **settings,
    )


def test_no_tunnel_program_is_told_the_secret(tmp_path):
    ngrok = _record(ngrok_config="private.yml")
    command = ngrok_command(ngrok)
    assert "http://127.0.0.1:9123" in command
    assert command[-2:] == ["--config", "private.yml"]
    assert ngrok.secret not in " ".join(command)
    cloudflare = _record(
        tunnel="cloudflare",
        cloudflare_tunnel_id="f28d5968-1e07-4a79-8055-0c7e58f38341",
        cloudflare_credentials="/private/credentials.json",
    )
    path = tmp_path / "generated.json"
    command = cloudflare_command(cloudflare, path)
    assert cloudflare.secret not in path.read_text() + " ".join(command)


@pytest.fixture
def guardian(store, monkeypatch):
    """The command line of a guardian whose active endpoint uses Cloudflare."""
    record = store.configure(public_origin="https://example.com", tunnel="cloudflare")
    store.save_active("test", record)
    monkeypatch.setattr(
        sys, "argv", ["tunnel", "--home-dir", str(store.home_dir), "--run-id", "test"]
    )
    return record


@pytest.mark.parametrize(
    "stage, step", [("configuration", "write_json"), ("process", "run_owned")]
)
def test_guardian_reports_os_errors_without_sensitive_details(
    guardian, monkeypatch, capsys, stage, step
):
    def fail(*args, **kwargs):
        raise PermissionError("sensitive-path-or-token")

    monkeypatch.setattr(tunnel, step, fail)
    assert tunnel.main() == 1
    error = capsys.readouterr().err
    assert stage in error and "PermissionError" in error
    assert "sensitive-path-or-token" not in error and guardian.secret not in error


def test_parent_pipe_eof_reaps_owned_child(tmp_path):
    marker = tmp_path / "started"
    code = (
        "from pathlib import Path; import time; "
        f"Path({str(marker)!r}).touch(); time.sleep(60)"
    )
    reader, writer = os.pipe()
    completed = []
    with os.fdopen(reader, "rb") as parent_input:
        worker = threading.Thread(
            target=lambda: completed.append(
                run_owned([sys.executable, "-c", code], parent_input, alone=True)
            )
        )
        worker.start()
        try:
            wait_until_sync(marker.exists, what="tunnel program")
        finally:
            os.close(writer)
            worker.join(timeout=30)
    assert not worker.is_alive() and completed == [0]
