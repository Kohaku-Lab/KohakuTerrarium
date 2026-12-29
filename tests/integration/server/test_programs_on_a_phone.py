"""Workflow: the app on a phone installs Claude Code, also when the network goes away
meanwhile, signs it in, brings the package that uses it, updates and removes it.

The program and the loader of the app are small shell scripts, and its maker answers from
here; the links, the download, the first start and the sign-in are real.
"""

import asyncio
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import httpx
import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.hosting.on_phone import installed, told
from kohakuterrarium.hosting.on_phone.installed import start_up
from tests.helpers.packages.git_tree import Tree

pytestmark = pytest.mark.skipif(os.name == "nt", reason="needs links and a POSIX shell")

LOADER = """#!/bin/sh
exec "$(dirname "$0")/.$(basename "$0")" "$@"
"""
PROGRAM = """#!/bin/sh
case "$1 $2" in
"--version ") echo "VERSION (Claude Code)"; exit CODE ;;
"auth status") [ -f "$HOME/in" ] && echo '{"loggedIn": true}' || echo '{"loggedIn": false}' ;;
"auth login")
    echo "Visit: https://sign.in/page?state=1"
    printf 'Paste code here > '
    read -r code
    [ "$code" = right ] && touch "$HOME/in" && exit 0
    echo "That code wasn't accepted."
    exit 1 ;;
esac
"""
PROGRAMS = "/api/programs/claude-code"
MACHINE = "linux-arm64-musl"
MARKET = "http://market.test/registry.yaml"
# JSON is YAML too.
PACKAGE = {
    "name": "kt-claude-code",
    "version": "1.0.0",
    "python_dependencies": ["kt-library-of-the-app>=1,<2"],
    "llm_backends": [
        {
            "name": "claude-code",
            "module": "signed_in_program.provider",
            "class": "Provider",
            "credentials": "external",
        }
    ],
    "llm_presets": [
        {
            "name": "claude-code-sonnet",
            "provider": "claude-code",
            "model": "sonnet",
            "max_context": 200_000,
        }
    ],
}
PROVIDER = """from kohakuterrarium.testing.llm import ScriptedLLM


class Provider(ScriptedLLM):
    @classmethod
    def from_profile(cls, profile):
        return cls()
"""


class Maker:
    """The download address: ``latest``, and a program that breaks off once if told so
    or never comes to its end; and the marketplace, which cannot be reached before it has
    ``offers``. ``refuses`` is how it answers instead, 0 for not at all."""

    def __init__(self) -> None:
        self.latest, self.code, self.breaks = "2.0.1", 0, False
        self.stalls, self.refuses = False, None
        self.offers: list[dict] = []
        self.ranges: list[str] = []

    def program(self) -> bytes:
        text = PROGRAM.replace("VERSION", self.latest).replace("CODE", str(self.code))
        return text.encode() + b"#" * 50_000

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "market.test":
            if not self.offers:
                raise httpx.ConnectError("no network", request=request)
            return httpx.Response(200, text=json.dumps({"packages": self.offers}))
        assert request.url.host == "downloads.claude.ai"
        if self.refuses == 0:
            raise httpx.ConnectError("no network", request=request)
        if self.refuses:
            return httpx.Response(self.refuses, request=request)
        program = self.program()
        match request.url.path.rpartition("/")[2]:
            case "latest":
                return httpx.Response(200, text=f"{self.latest}\n")
            case "manifest.json":
                told = {
                    "checksum": hashlib.sha256(program).hexdigest(),
                    "size": len(program),
                }
                return httpx.Response(200, json={"platforms": {MACHINE: told}})
        self.ranges.append(wanted := request.headers.get("Range", ""))
        start = int(wanted[6:-1]) if wanted else 0

        async def body():
            if self.breaks:
                yield program[start : start + 20_000]
                self.breaks = False
                raise httpx.ReadError("broke off", request=request)
            if self.stalls:
                yield program[start : start + 20_000]
                await asyncio.sleep(3600)
            yield program[start:]

        return httpx.Response(206 if start else 200, content=body())


@pytest.fixture
def maker(monkeypatch):
    maker = Maker()

    class Client(httpx.AsyncClient):
        def __init__(self, **more) -> None:
            super().__init__(**more | {"transport": httpx.MockTransport(maker)})

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    # Without it the program arrives unpacked.
    monkeypatch.setitem(sys.modules, "zstandard", None)
    return maker


@pytest.fixture
def phone(monkeypatch, tmp_path, maker):
    """The app of a phone, just started, as its page sees it."""
    libraries = tmp_path / "app"
    libraries.mkdir()
    (libraries / "libktmusl.so").write_text(LOADER)
    (libraries / "libktmusl.so").chmod(0o755)
    (libraries / "libgit.so").symlink_to(shutil.which("git"))
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    known = {
        "KT_PROFILE": "mobile",
        "KT_NATIVE_LIB_DIR": str(libraries),
        "KT_MARKETPLACE_SOURCES": MARKET,
    }
    with mock.patch.dict(os.environ, known):
        start_up()
        deps.set_service(None)
        with TestClient(create_app()) as client:
            yield client
        deps.set_service(None)


def _row(phone) -> dict:
    rows = phone.get("/api/programs").json()
    return next(row for row in rows if row["id"] == "claude-code")


def _until(phone, done) -> dict:
    for _ in range(1500):
        told = phone.get(f"{PROGRAMS}/kept").json()
        if done(told):
            return told
        time.sleep(0.02)
    raise AssertionError(told)


def _installed(phone) -> dict:
    begun = phone.post(f"{PROGRAMS}/kept").json()["kept"]
    # Else the page thinks that nothing goes on and does not ask again.
    assert begun["stage"]
    return _until(phone, lambda told: not told["kept"]["stage"])["kept"]


def _read_until(terminal, done) -> str:
    text = ""
    while not done(text):
        text += terminal.receive_json().get("data", "")
    return text


def _signed_in(phone, code: str) -> tuple[int, str]:
    """Sign in as a page does that loses its line once: the exit code, and the words."""
    address = "https://sign.in/page?state=1"
    path = "/ws/programs/claude-code/sign-in"
    for _ in range(2):
        with phone.websocket_connect(path) as terminal:
            _read_until(terminal, lambda text: "Paste code here >" in text)
        assert phone.get(f"{PROGRAMS}/kept").json()["signing_in"]
    with phone.websocket_connect(path) as terminal:
        shown = _read_until(terminal, lambda text: "Paste code here >" in text)
        assert shown.count(address) == 1
        terminal.send_json({"type": "input", "data": f"{code}\r"})
        text = ""
        while (frame := terminal.receive_json())["type"] != "ended":
            text += frame["data"]
    assert not phone.get(f"{PROGRAMS}/kept").json()["signing_in"]
    return frame["code"], text


def _left(phone) -> list[tuple[str, str]]:
    """What the start page still says of programs, each in one place only."""
    offers = phone.get("/api/setup/offers").json()["offers"]
    assert not [one for one in offers if one["program"]]
    rows = phone.get("/api/setup/installs").json()["installs"]
    return [(one["package"], one["state"]) for one in rows]


def _finish(phone) -> dict:
    """What the page does by itself after the sign-in; the last word of KT."""
    wanted = {"kind": "program", "provider": "claude-code"}
    answer = phone.post("/api/setup/connect", json=wanted)
    return json.loads(answer.text.splitlines()[-1])


def _publish(maker, folder: Path) -> None:
    package = Tree(folder / "kt-claude-code.git")
    package.write("kohaku.yaml", json.dumps(PACKAGE))
    package.write("signed_in_program/__init__.py", "")
    package.write("signed_in_program/provider.py", PROVIDER)
    package.commit()
    package.git("tag", "v1.0.0")
    versions = [{"tag": "v1.0.0"}]
    entry = {"repo": package.root.as_uri(), "versions": versions}
    maker.offers = [{"name": "kt-claude-code", **entry}]


def test_a_program_from_its_download_to_its_removal(
    phone, maker, tmp_path, monkeypatch
):
    row = _row(phone)
    assert row["kept"]["version"] == "" and not row["elsewhere"] and not row["usable"]

    maker.breaks = True
    assert _installed(phone)["version"] == "2.0.1"
    assert maker.ranges == ["", "bytes=20000-"]
    assert not _row(phone)["usable"]

    code, text = _signed_in(phone, "wrong")
    assert code == 1 and "That code wasn't accepted." in text
    assert not _row(phone)["usable"]
    assert _signed_in(phone, "right")[0] == 0

    # Without its package it is offered to be finished, also when that did not come.
    failed = _finish(phone)["problem"]
    assert failed["id"] == "package_install" and failed["actions"][0]["id"] == "retry"
    row = _row(phone)
    assert row["usable"] and row["installs"] and "kt-claude-code" in row["detail"]
    assert _left(phone) == [("kt-claude-code", "failed")]

    # Nor is it whole without a library, which only the app itself can bring.
    _publish(maker, tmp_path)
    failed = _finish(phone)["problem"]
    assert failed["id"] == "package_version"
    assert "kt-library-of-the-app" in failed["detail"]
    assert _row(phone)["installs"] and _left(phone) == [("kt-claude-code", "failed")]
    brought = tmp_path / "newer app" / "kt_library_of_the_app-1.0.dist-info"
    brought.mkdir(parents=True)
    library = "Metadata-Version: 2.1\nName: kt-library-of-the-app\nVersion: "
    (brought / "METADATA").write_text(f"{library}2.0\n")
    monkeypatch.syspath_prepend(str(brought.parent))
    assert "has 2.0" in _finish(phone)["problem"]["detail"]
    (brought / "METADATA").write_text(f"{library}1.0\n")
    done = _finish(phone)
    assert (done["type"], done.get("model")) == (
        "done",
        "claude-code/claude-code-sonnet",
    ), done
    row = _row(phone)
    assert row["usable"] and not row["installs"] and _left(phone) == []
    assert phone.get("/api/setup").json()["connected"]

    # A version that does not start here leaves the one that does.
    maker.latest, maker.code = "2.0.2", 1
    kept = _installed(phone)
    assert kept["version"] == "2.0.1" and "2.0.2" in kept["fault"]
    assert _row(phone)["usable"]
    maker.code = 0
    kept = _installed(phone)
    assert (kept["version"], kept["fault"]) == ("2.0.2", "")

    # An update of the app brings its libraries to another folder.
    (tmp_path / "app").rename(tmp_path / "newer")
    os.environ["KT_NATIVE_LIB_DIR"] = str(tmp_path / "newer")
    start_up()
    assert _row(phone)["usable"]
    # The first folder of PATH is the one with the links.
    folder = Path(os.environ["PATH"].split(os.pathsep)[0]).parent / "claude"
    assert [one.name for one in folder.iterdir() if one.is_dir()] == ["2.0.2"]

    phone.delete(f"{PROGRAMS}/kept")
    assert _row(phone)["kept"]["version"] == "" and not folder.exists()


class _App:
    """The part of the app that hears of installations, as Python calls it."""

    def __init__(self) -> None:
        self.shown: dict[str, int] = {}

    def now(self, name: str, percent: int) -> None:
        self.shown[name] = percent
        if percent < 0:
            del self.shown[name]


def test_an_installation_waits_for_the_network(phone, maker, monkeypatch):
    app = _App()
    monkeypatch.setattr(told, "app_class", lambda name: app)
    monkeypatch.setattr(installed, "AGAIN_SECONDS", (0.05,))
    maker.refuses, maker.stalls = 0, True
    phone.post(f"{PROGRAMS}/kept")
    waits = _until(phone, lambda told: told["kept"]["stage"] == "waiting")["kept"]
    assert "cannot be reached" in waits["fault"] and app.shown == {"Claude Code": 0}
    maker.refuses = None
    _until(phone, lambda told: told["kept"]["done"] == 20_000)
    assert 0 < app.shown["Claude Code"] < 100
    phone.post(f"{PROGRAMS}/kept/stop")

    # A refusal is no reason to wait.
    maker.refuses, maker.stalls = 403, False
    assert "403" in _installed(phone)["fault"] and app.shown == {}
    maker.refuses = None
    assert _installed(phone)["version"] == "2.0.1"
    assert maker.ranges[-1] == "bytes=20000-" and app.shown == {}


def test_git_of_the_app_clones_what_lies_on_the_phone(phone, tmp_path):
    """Git starts a second program for it, which is on no phone but by a link of ours."""
    there = Tree(tmp_path / "shop")
    there.write("menu.md", "tea")
    there.commit()
    links = os.environ["PATH"].split(os.pathsep)[0]
    done = subprocess.run(
        [f"{links}/git", "clone", str(there.root), "copy"],
        cwd=tmp_path,
        env=os.environ | {"PATH": links},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "copy/menu.md").read_text() == "tea"


def test_a_program_this_phone_cannot_have_is_on_a_computer(phone, monkeypatch):
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    rows = {row["id"]: row for row in phone.get("/api/programs").json()}
    assert rows["agy"]["elsewhere"] and rows["agy"]["kept"] is None
    assert phone.get("/api/programs/agy/kept").status_code == 404
