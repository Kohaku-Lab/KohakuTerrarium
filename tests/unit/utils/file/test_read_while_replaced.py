"""Windows refuses whoever opens a file just while it is replaced. What KT keeps there is
neither taken for missing then, nor written over."""

import ast
import errno
import json
import os
import re
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.api.auth import config_write
from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.hosting import records
from kohakuterrarium.hosting.at_login.parted import Parted
from kohakuterrarium.laboratory import host_token
from kohakuterrarium.laboratory.pairing.joined import Joined, JoinedFile
from kohakuterrarium.laboratory.pairing.keys import kept_key
from kohakuterrarium.machines.by_ssh.record import Server, ServerFile
from kohakuterrarium.packages.installed.record import read_record, write_record
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.network import remote_control_key
from kohakuterrarium.utils.process.claim import Claim, read_claim

SOURCE = Path(kohakuterrarium.__file__).parent
WRITERS = {
    "replace_file",
    "write_atomic",
    "write_json",
    "write_private_text",
    "write_user_file",
    "write_user_text",
}
# What these read plainly is not what KT replaces.
OTHERS_FILES = {
    "cli/serve/serve.py": "the log, which grows",
    "hypha/there/files.py": "files of the user, read piece by piece",
    "machines/by_ssh/there/worker.py": "notes of a server, which is no Windows",
    "mcp_server/endpoint.py": "settings of tunnel programs",
    "serving/mcp.py": "the log of a server",
    "session/own/seals.py": "the log of SQLite",
    "utils/fetching/files.py": "what was fetched just now",
}
WRITING = (atomic.__name__, write_private_text.__module__, records.__name__)
A, B = (Joined(id=i, address="x", host="h", host_key="k", key=f"s{i}") for i in "ab")


def _reads_plainly(call: ast.Call) -> bool:
    name = getattr(call.func, "attr", None) or getattr(call.func, "id", "")
    if name in ("read_text", "read_bytes"):
        return True
    if name != "open":
        return False
    modes = call.args[isinstance(call.func, ast.Name) :][:1]
    modes += [word.value for word in call.keywords if word.arg == "mode"]
    if not modes:
        return isinstance(call.func, ast.Name) or "encoding" in {
            word.arg for word in call.keywords
        }
    mode = getattr(modes[0], "value", None)
    return isinstance(mode, str) and re.fullmatch("r[bt]?", mode) is not None


def test_who_replaces_a_file_reads_as_one_that_may_be_replaced():
    """Fault: a plain read beside ``write_atomic`` that takes an error for no file."""
    found = {}
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        name = path.relative_to(SOURCE).as_posix()
        if not any(one in text for one in WRITING) or name.startswith("utils/file/"):
            continue
        tree = ast.parse(text)
        taken = {
            one.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module in WRITING
            for one in node.names
        }
        calls = (node for node in ast.walk(tree) if isinstance(node, ast.Call))
        lines = [call.lineno for call in calls if _reads_plainly(call)]
        if taken & WRITERS and lines:
            found[name] = lines
    told = {name: at for name, at in found.items() if name not in OTHERS_FILES}
    assert (
        not told
    ), "read with read_all, read_json or open_to_read of utils/file/atomic"
    assert set(OTHERS_FILES) <= set(found), "take out what reads plainly no more"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def refused(monkeypatch):
    """Say how often, from now on, opening a file to read it is refused."""
    real, left = Path.open, [0]

    def opened(self, mode="r", *args, **kwargs):
        if left[0] and "r" in mode:
            left[0] -= 1
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return real(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opened)

    def so_often(times):
        left[0] = times
        if times > 2:
            monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)

    return so_often


def _joined(home):
    JoinedFile(home).write(A)
    JoinedFile(home).write(B)


def _state(home):
    JoinedFile(home).tell("joined")


KEPT = {
    "login": (
        lambda _: config_write.write_auth_section({"host_token": "secret"}),
        lambda _: load_auth_config().host_token,
    ),
    "login, to change": (
        lambda _: config_write.write_auth_section({"host_token": "secret"}),
        lambda _: config_write.read_config_toml(),
    ),
    "pairing": (_joined, lambda home: JoinedFile(home).read()),
    "former pairings": (_joined, lambda home: JoinedFile(home).left()),
    "state of a worker": (_state, lambda home: JoinedFile(home).state()["runs"]),
    "disconnected": (
        lambda home: Parted(home).note("w", "h"),
        lambda home: Parted(home).read(),
    ),
    "servers": (
        lambda home: ServerFile().write([Server("1", "me@x", "x")], []),
        lambda home: ServerFile().read()[0],
    ),
    "package": (
        lambda home: write_record(home, source="here"),
        lambda home: read_record(home),
    ),
    "sessions": (
        lambda home: PathList(home / "list").add("s", home),
        lambda home: PathList(home / "list").items(),
    ),
    "summaries": (
        lambda _: session_summary.save_settings({"every_n_turns": 9}),
        lambda _: session_summary.load_settings().every_n_turns == 9,
    ),
    "spawned": (
        lambda _: spawn.save_settings({"first": 3}),
        lambda _: spawn.load_settings().first == 3,
    ),
    "logs": (
        lambda _: log_files.save_settings({"keep_days": 3}),
        lambda _: log_files.load_settings().keep_days == 3,
    ),
    "claim": (
        lambda home: Claim(home / "claim").take(),
        lambda home: read_claim(home / "claim"),
    ),
}


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a reader")
@pytest.mark.parametrize("what", KEPT)
def test_what_is_kept_is_not_missing_while_it_is_replaced(home, refused, what):
    write, read = KEPT[what]
    write(home)
    refused(2)
    assert read(home)


SECRETS = {
    "host": lambda home: host_token.load_or_make_host_token(),
    "pairing": lambda home: kept_key(home / "key"),
    "control": lambda home: remote_control_key.make_key(home),
}


@pytest.mark.parametrize("what", SECRETS)
def test_a_secret_that_cannot_be_read_gets_no_other_in_its_place(home, refused, what):
    """Fault: everybody who has the old one would stand before a closed door."""
    made = SECRETS[what](home)
    refused(1000)
    with pytest.raises(OSError):
        SECRETS[what](home)
    refused(0)
    assert SECRETS[what](home) == made


def test_lists_that_cannot_be_read_are_not_written_over(home, refused):
    _joined(home)
    PathList(home / "list").add("one", home)
    refused(1000)
    with pytest.raises(OSError):
        JoinedFile(home).write(A)
    listed = PathList(home / "list")
    listed.add("two", home)
    refused(0)
    listed.add("three", home)
    assert JoinedFile(home).read() == B and JoinedFile(home).left() == [A]
    assert set(json.loads((home / "list").read_text())) == {"one", "two", "three"}


def test_two_may_write_a_secret_at_the_same_moment(tmp_path, monkeypatch):
    """Windows says of a file that somebody else replaces that it lies among the
    deleted ones, where nobody can write."""
    path = tmp_path / "key"
    write_private_text(path, "old")
    real, asked = Path.resolve, []

    def resolve(self, *args, **kwargs):
        asked.append(self)
        if self == path and len(asked) < 3:
            return Path("\\\\?\\C:\\$Extend\\$Deleted\\000100000000F2B7")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve)
    write_private_text(path, "new")
    assert path.read_text() == "new"
