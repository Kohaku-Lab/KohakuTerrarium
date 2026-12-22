"""Source runner prerequisites and configuration, without a desktop session."""

import importlib.util
import json
import os
import socket
import subprocess
import sys
import venv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "dev_desktop", ROOT / "scripts/dev_desktop.py"
)
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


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
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            connection, _ = owner.accept()
            connection.close()


def test_configuration_is_serializable_and_uses_separate_identity(tmp_path):
    config = dev.configuration(
        Path(sys.executable), tmp_path / "dev data", 15173, 18001
    )
    assert json.loads(json.dumps(config)) == config
    assert config["data"] == str(tmp_path / "dev data")
    override = dev.tauri_config(config)
    assert override["identifier"] == "com.kohaku.terrarium.development"
    assert override["build"]["devUrl"] == "http://127.0.0.1:15173/"
    assert override["build"]["beforeDevCommand"]["wait"] is False
    # Tauri executes hooks through cmd /S /C on Windows: a leading quoted
    # executable can be re-quoted by the CLI and become an invalid command.
    assert (
        override["build"]["beforeDevCommand"]["script"]
        == "node scripts/desktop-vite.mjs"
    )


def test_the_running_interpreter_is_the_default_backend_python():
    assert dev.interpreter() == Path(sys.executable)


def test_production_uses_the_installed_apps_data_and_identity(tmp_path, monkeypatch):
    monkeypatch.delenv("KT_CONFIG_DIR", raising=False)
    assert dev.production_data() == Path.home() / ".kohakuterrarium"
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    assert dev.production_data() == tmp_path / "config"
    config = dev.configuration(Path(sys.executable), tmp_path, 15173, 18001)
    production = dev.tauri_config(config, production=True)
    assert production["identifier"] == "com.kohaku.terrarium"
    assert production["productName"] == "KohakuTerrarium"
    assert dev.tauri_config(config)["identifier"].endswith(".development")


@pytest.mark.skipif(os.name == "nt", reason="POSIX TIME_WAIT reuse")
def test_closed_server_port_can_be_checked_immediately():
    with socket.socket() as spare, socket.socket() as server:
        spare.bind(("127.0.0.1", 0))
        spare_port = spare.getsockname()[1]
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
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
