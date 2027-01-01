"""A launcher of its own for each test: a config folder, releases to ship and a network."""

import io
import json
import tarfile

import pytest

from kohakuterrarium.launcher import downloader, feeds, paths


def write_archive(path, members: dict[str, str]):
    """A ``.tar.gz`` of text files; returns its path."""
    with tarfile.open(str(path), mode="w:gz") as tar:
        for name, text in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    return path


def release_members(version: str) -> dict[str, str]:
    """The smallest release tree the launcher takes."""
    return {
        "manifest.json": json.dumps({"version": version, "build_id": "tb"}),
        "site-packages/kohakuterrarium/__init__.py": f'__version__ = "{version}"\n',
    }


class _Page(io.BytesIO):
    def __init__(self, body: bytes, landed: str | None) -> None:
        super().__init__(body)
        self.landed = landed
        self.headers = {"Content-Length": str(len(body)), "ETag": '"1"'}

    def geturl(self) -> str | None:
        return self.landed

    def getcode(self) -> int:
        return 200


class Web:
    """What an address answers: a body, or an exception."""

    def __init__(self) -> None:
        self.pages: dict[str, tuple[bytes, str | None] | Exception] = {}

    def serve(self, url: str, body, *, landed: str | None = None) -> None:
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.pages[url] = (body, landed)

    def fail(self, url: str, error: Exception) -> None:
        self.pages[url] = error

    def open(self, request, *_args, **_kwargs) -> _Page:
        page = self.pages[request.full_url]
        if isinstance(page, Exception):
            raise page
        return _Page(*page)


@pytest.fixture(autouse=True)
def _launcher_variables(monkeypatch):
    """The launcher sets variables for the program it starts; no test hands them on."""
    # ``delenv`` restores only a variable that was there.
    for name in ("KT_LAUNCHER_EXEC", "KT_COMMAND_IS_OLD", "PYTHONNOUSERSITE"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


@pytest.fixture
def cfg_home(monkeypatch, tmp_path):
    """The config folder of a machine without a shipped release."""
    home = tmp_path / "cfg"
    home.mkdir()
    monkeypatch.setenv("KT_CONFIG_DIR", str(home))
    monkeypatch.setattr(paths, "_candidate_bundled_release_dirs", lambda: [])
    return home


@pytest.fixture
def ship(monkeypatch, cfg_home, tmp_path):
    """Put a release archive beside the shell, whole or ``broken``."""
    folder = tmp_path / "bundled-release"

    def _ship(version: str, *, broken: bool = False):
        folder.mkdir(exist_ok=True)
        archive = folder / f"kohakuterrarium-{version}-win-x64-py3.13.tar.gz"
        if broken:
            archive.write_bytes(b"")
        else:
            write_archive(archive, release_members(version))
        monkeypatch.setattr(paths, "_candidate_bundled_release_dirs", lambda: [folder])
        return archive

    return _ship


@pytest.fixture
def web(monkeypatch):
    web = Web()
    for module in (downloader, feeds):
        monkeypatch.setattr(module, "opened", web.open)
    return web
