"""Source runner prerequisites and configuration, without a desktop session."""

import json
import os
import socket
import subprocess
import sys
import venv
from pathlib import Path

import pytest

from tests.helpers.scripts import load_script

dev = load_script("scripts/dev_desktop.py")


def _checkout(folder: Path) -> Path:
    """A source tree holding an empty ``kohakuterrarium`` package."""
    package = folder / "src" / "kohakuterrarium"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    return folder


def test_editable_checkout_is_required(tmp_path):
    installed, other = _checkout(tmp_path / "installed"), _checkout(tmp_path / "other")
    builder = venv.EnvBuilder(symlinks=os.name != "nt")
    builder.create(tmp_path / "env")
    python = Path(builder.ensure_directories(tmp_path / "env").env_exe)
    with pytest.raises(ValueError, match="Cannot import kohakuterrarium"):
        dev.check_source(python, installed)

    where = "import sysconfig; print(sysconfig.get_path('purelib'))"
    packages = Path(subprocess.check_output([python, "-c", where], text=True).strip())
    (packages / "editable.pth").write_text(f"{installed / 'src'}\n", encoding="utf-8")
    dev.check_source(python, installed)
    with pytest.raises(ValueError, match="expected editable source"):
        dev.check_source(python, other)
    with pytest.raises(ValueError, match="Python not found"):
        dev.check_source(tmp_path / "missing", installed)


@pytest.mark.parametrize("ports", [(15173, 15173), (0, 18001), (15173, 65536)])
def test_invalid_ports_are_rejected(ports):
    with pytest.raises(ValueError, match="distinct"):
        dev.check_ports(*ports)


def test_busy_port_does_not_attach_or_kill_owner():
    with socket.socket() as owner:
        if os.name != "nt":
            owner.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        owner.bind(("127.0.0.1", 0))
        owner.listen()
        port = owner.getsockname()[1]
        with pytest.raises(ValueError, match="in use"):
            dev.check_ports(port, 18001 if port != 18001 else 18002)
        with socket.create_connection(("127.0.0.1", port), timeout=30):
            connection, _ = owner.accept()
            connection.close()


def test_only_a_production_run_shares_the_data_and_identity_of_the_installed_app(
    tmp_path, monkeypatch
):
    installed = json.loads((dev.TAURI / "tauri.conf.json").read_text(encoding="utf-8"))
    config = dev.configuration(Path(sys.executable), tmp_path / "data", 15173, 18001)
    assert json.loads(json.dumps(config)) == config
    assert config["data"] == str(tmp_path / "data")

    production = dev.tauri_config(config, production=True)
    for name in ("identifier", "productName"):
        assert production[name] == installed[name] != dev.tauri_config(config)[name]
    build = dev.tauri_config(config)["build"]
    assert build["devUrl"] == "http://127.0.0.1:15173/"
    # Tauri runs the command through cmd /S /C, which breaks a quoted program.
    assert '"' not in build["beforeDevCommand"]["script"]

    monkeypatch.delenv("KT_CONFIG_DIR", raising=False)
    assert dev.production_data() == Path.home() / ".kohakuterrarium"
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    assert dev.production_data() == tmp_path / "config"


@pytest.mark.skipif(os.name == "nt", reason="POSIX TIME_WAIT reuse")
def test_closed_server_port_can_be_checked_immediately():
    with socket.socket() as spare, socket.socket() as server:
        spare.bind(("127.0.0.1", 0))
        spare_port = spare.getsockname()[1]
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=30) as client:
            connection, _ = server.accept()
            connection.close()
            assert client.recv(1) == b""
    dev.check_ports(port, spare_port)


def test_configuration_preserves_symlink_interpreter(tmp_path):
    link = tmp_path / "python"
    try:
        link.symlink_to(sys.executable)
    except OSError as exc:
        if os.name == "nt":
            pytest.skip(f"symlink creation unavailable: {exc}")
        raise
    config = dev.configuration(link, tmp_path / "data", 15173, 18001)
    assert config["python"] == str(link.absolute())
    assert config["python"] != str(link.resolve())
