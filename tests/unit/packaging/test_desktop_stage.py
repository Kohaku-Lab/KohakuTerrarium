"""``stage_runtime.py``: the interpreter, launcher and release the desktop app ships."""

import ast
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from kohakuterrarium.serving.at_login.server import ServerStart
from kohakuterrarium.serving.at_login.worker import LoginStart
from tests.helpers.scripts import load_script

stage = load_script("packaging/desktop/stage_runtime.py")

PIN = {
    "source": "https://example.test/releases/download",
    "tag": "20260101",
    "python": "3.13.9",
    "variant": "install_only_stripped",
    "triples": {"win-x64": "x86_64-pc-windows-msvc"},
}
NAME = "cpython-3.13.9+20260101-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
FOLDER = "https://example.test/releases/download/20260101"


def _python_archive() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in {
            "python/python.exe": b"MZ",
            "python/pythonw.exe": b"MZ without a window",
            "python/Lib/os.py": b"# os",
        }.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_an_installer_gets_the_numbers_of_the_version_and_nothing_else(tmp_path):
    conf = tmp_path / "tauri.conf.json"
    conf.write_text('{"productName": "KT", "version": "0.0.0"}', encoding="utf-8")
    for version in ("2.3.0", "2.3.0.dev20261101", "2.3.0rc1"):
        assert stage.stamp_version(conf, version) == "2.3.0"
        written = json.loads(conf.read_text(encoding="utf-8"))
        assert written == {"productName": "KT", "version": "2.3.0"}
    with pytest.raises(ValueError):
        stage.stamp_version(conf, "latest")


def test_the_repository_can_be_staged_for_every_pinned_platform():
    pin = json.loads(stage.RUNTIME_PIN.read_text(encoding="utf-8"))
    for platform in pin["triples"]:
        name, url = stage.python_asset(pin, platform)
        assert name in url.replace("%2B", "+")
    with pytest.raises(ValueError):
        stage.python_asset(pin, "plan9")
    assert stage.core_version(stage.project_version())


@pytest.mark.parametrize("marker", [" ", "*"], ids=["text", "binary"])
def test_an_interpreter_is_kept_only_with_its_checksum(tmp_path, marker):
    archive = _python_archive()
    digest = hashlib.sha256(archive).hexdigest()
    served = {
        f"{FOLDER}/SHA256SUMS": f"aaa  other\n{digest} {marker}{NAME}\n".encode(),
        f"{FOLDER}/{NAME.replace('+', '%2B')}": archive,
    }
    saved = stage.download_python(PIN, "win-x64", tmp_path, fetch=served.__getitem__)
    assert saved.read_bytes() == archive
    saved.unlink()

    served[f"{FOLDER}/{NAME.replace('+', '%2B')}"] = archive + b"x"
    with pytest.raises(ValueError, match="checksum"):
        stage.download_python(PIN, "win-x64", tmp_path, fetch=served.__getitem__)
    served[f"{FOLDER}/SHA256SUMS"] = b"aaa  other\n"
    with pytest.raises(ValueError, match="not listed"):
        stage.download_python(PIN, "win-x64", tmp_path, fetch=served.__getitem__)
    assert not list(tmp_path.glob("*.tar.gz"))


def test_the_interpreter_replaces_the_one_before_and_has_the_names_windows_lists(
    tmp_path,
):
    archive = tmp_path / "py.tar.gz"
    archive.write_bytes(_python_archive())
    target = tmp_path / "stage" / "python"
    target.mkdir(parents=True)
    (target / "stale.txt").touch()

    stage.extract_python(archive, target)

    assert (target / "python.exe").read_bytes() == b"MZ"
    for start in (LoginStart, ServerStart):
        assert (target / start.PROGRAM).read_bytes() == b"MZ without a window"
    assert (target / "Lib" / "os.py").is_file()
    assert not (target / "stale.txt").exists()


@pytest.mark.parametrize("lib", ["Lib", "lib/python3.13"])
def test_what_an_app_never_runs_is_not_shipped(tmp_path, lib):
    for name in ("test", "idlelib", "asyncio", "asyncio/__pycache__"):
        (tmp_path / lib / name).mkdir(parents=True)
        (tmp_path / lib / name / "module.py").touch()
    (tmp_path / lib / "libpython3.13.a").touch()
    stage.prune_python(tmp_path)
    kept = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert kept == [tmp_path / lib / "asyncio" / "module.py"]


def test_python_writes_nothing_into_a_tree_with_its_bytecode(tmp_path):
    """A file written into the signed macOS app would break its signature."""
    module = tmp_path / "package" / "module.py"
    module.parent.mkdir()
    module.write_text("VALUE = 42\n", encoding="utf-8")
    stage.compile_bytecode(Path(sys.executable), tmp_path)
    os.utime(module, (1, 1))
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.*")}

    done = subprocess.run(
        [sys.executable, "-c", "import package.module as m; print(m.VALUE)"],
        cwd=tmp_path,
        env={k: v for k, v in os.environ.items() if not k.startswith("PYTHON")},
        capture_output=True,
        text=True,
        check=True,
    )

    assert done.stdout.strip() == "42"
    assert {path: path.read_bytes() for path in tmp_path.rglob("*.*")} == before


def test_the_bootstrap_is_the_launcher_and_imports_nothing_else_of_kt(tmp_path):
    staged = stage.stage_bootstrap(stage.PACKAGE, tmp_path / "bootstrap", install=False)

    package = staged / "kohakuterrarium"
    assert {path.name for path in package.iterdir()} == {"launcher", "__init__.py"}
    names = {path.name for path in (package / "launcher").iterdir()}
    assert "sidecar.py" in names
    assert not names & {"android.py", "__pycache__"}

    imported = set()
    for path in (package / "launcher").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
            elif isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
    own = {name for name in imported if name.startswith("kohakuterrarium")}
    assert own and all(name.startswith("kohakuterrarium.launcher") for name in own)


def test_only_release_archives_are_shipped_and_at_least_one(tmp_path):
    source = tmp_path / "release"
    source.mkdir()
    archive = "kohakuterrarium-2.3.0-win-x64-py3.13.tar.zst"
    (source / archive).write_bytes(b"tree")
    (source / "notes.txt").touch()
    target = tmp_path / "stage" / "bundled-release"

    assert [path.name for path in stage.stage_release(source, target)] == [archive]
    assert [path.name for path in target.iterdir()] == [archive]
    with pytest.raises(FileNotFoundError):
        stage.stage_release(tmp_path / "nothing", target)
