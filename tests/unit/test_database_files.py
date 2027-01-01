"""Session files and KohakuVault's other files are opened in a few known places only.

A second SQLite in the same process, or a plain handle that is closed, takes the locks
of an open session away on Linux and macOS. See ``session/vault/apart/process.py`` and
``utils/file/beside.py``, which every other module goes through.
"""

import ast
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src" / "kohakuterrarium"

APART = "session/vault/apart"
# Who opens a database with Python's SQLite, and why that is in order.
SQLITE = {
    f"{APART}/program.py": "runs in a process of its own",
    f"{APART}/process.py": "files that nothing else opens",
    f"{APART}/branched.py": "in memory, in a process of its own",
    "api/auth/db.py": "only this library opens the file",
    "api/link/keys.py": "only this library opens the file",
    "laboratory/delivery/shelf.py": "only this library opens the file",
    "session/drives/rows.py": "Drives, which only this library opens",
    "terrarium/drive/snapshot/saved.py": "Drives, which only this library opens",
    "terrarium/drive/store/migration.py": "Drives, which only this library opens",
    "terrarium/drive/store/store.py": "Drives, which only this library opens",
    "utils/platform/disk_room.py": "the accounts, which only this library opens",
    "utils/file/share.py": "a file made for the question whether a share can lock",
}
# Who opens a table of KohakuVault, each counted as a user of its file.
VAULT = {
    "session/readonly/metadata.py",
    "session/repair/mend.py",
    "session/run_sync/leave_out.py",
    "session/search/index.py",
    "session/search/tables/inside.py",
    "session/search/tables/previous.py",
    "session/store/lifecycle/tables.py",
    "session/store/records/allowed.py",
    "session/store/records/private_fields.py",
    "session/vault/aside.py",
    "session/vault/library.py",
    "session/vault/read.py",
    "studio/persistence/session_index/sidecar.py",
    "studio/persistence/session_index/store.py",
    "studio/sessions/live/registry.py",
}
# Where session files are handled, and what else is opened or copied there.
FOLDERS = ("session", "studio/persistence", "studio/sessions", "terrarium/session")
FOLDERS += ("terrarium/drive", "terrarium/resume")
PLAIN = {
    f"{APART}/program.py": "runs in a process of its own",
    "session/artifact_sync/receive.py": "pictures and other artifacts",
    "session/artifact_sync/send.py": "pictures and other artifacts",
    "session/own/seals.py": "log files of KT",
    "session/pearls/read.py": "files of a pearl",
    "session/pearls/shelf.py": "files of a pearl",
    "session/pearls/words.py": "files of a pearl",
    "session/put_aside/files.py": "a copy for another disk, read by read_beside",
    "session/run_sync/marks.py": "a conversation in a JSON file",
    "session/run_sync/receive.py": "a conversation still being received",
    "session/search/index.py": "tables of KohakuVault",
    "session/search/tables/inside.py": "tables of KohakuVault",
    "session/search/tables/previous.py": "tables of KohakuVault",
    "session/store/lifecycle/resources.py": "Windows only, where closing takes no lock away",
    "session/store/lifecycle/tables.py": "tables of KohakuVault",
    "session/vault/held/writes.py": "Windows only, where closing takes no lock away",
    "studio/persistence/deleted.py": "a text file with a line for each session",
    "studio/persistence/giving/copies.py": "files that a session shows",
    "studio/persistence/files/raw.py": "writes into the archive that is sent",
    "studio/persistence/viewer/export_pictures.py": "pictures of a session",
    "studio/sessions/giving/along.py": "files that a session shows",
    "studio/sessions/parts.py": "pictures and other artifacts",
    "studio/sessions/pearls/giving.py": "files of a pearl",
    "studio/sessions/pearls/reading.py": "files of a pearl",
    "studio/sessions/questions.py": "pictures and other artifacts",
    "terrarium/drive/snapshot/saved.py": "writes a copy into a folder of its own",
    "terrarium/drive/split_intent.py": "a JSON file",
    "terrarium/session/record_copy.py": "pictures and other artifacts",
}

_VAULT_CALLS = {"KVault", "TextVault", "Vault", "VectorKVault", "open_table"}
_PLAIN = {"open", "read_bytes", "copy", "copy2", "copyfile", "copyfileobj", "move"}
_MODULES = {"os", "io", "shutil", "aiofiles", "codecs"}


def _calls(tree):
    """``(owner, name)`` of each call, and of what is given on to be called."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for called in (node.func, *node.args):
            match called:
                case ast.Name(id=name):
                    yield "", name
                case ast.Attribute(value=ast.Name(id=owner), attr=name):
                    yield owner, name
                case ast.Attribute(attr=name):
                    yield "?", name


def _opens(source, folder_of_sessions):
    """The kinds of opening that a module does: ``sqlite``, ``vault``, ``plain``."""
    tree = ast.parse(source)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "sqlite3":
            found |= {"sqlite" for name in node.names if name.name == "connect"}
    for owner, name in _calls(tree):
        if (owner, name) == ("sqlite3", "connect"):
            found.add("sqlite")
        elif name in _VAULT_CALLS:
            found.add("vault")
        elif folder_of_sessions and _is_plain(owner, name):
            found.add("plain")
    return found


def _is_plain(owner, name):
    if name == "read_bytes":
        return True
    if name in ("copy", "move"):
        return owner == "shutil"
    return name in _PLAIN and (
        owner in ("", "?") or owner in _MODULES or name == "open"
    )


def _places():
    """Who opens what, by kind."""
    found = {"sqlite": set(), "vault": set(), "plain": set()}
    for file in SOURCE.rglob("*.py"):
        name = file.relative_to(SOURCE).as_posix()
        text = file.read_text(encoding="utf-8")
        of_sessions = name.startswith(FOLDERS)
        # Outside those folders only these words can belong to an opening.
        if of_sessions or any(
            word in text for word in ("sqlite3", "Vault", "open_table")
        ):
            for kind in _opens(text, of_sessions):
                found[kind].add(name)
    return found


def test_only_known_places_open_database_files():
    known = {"sqlite": set(SQLITE), "vault": VAULT, "plain": set(PLAIN)}
    assert _places() == known, (
        "go through session/vault/apart (Python's SQLite, copies) or "
        "utils/file/beside.read_start (the first bytes); add a place here only when "
        "it cannot meet a file that KohakuVault has open"
    )


@pytest.mark.parametrize(
    ("source", "kind"),
    [
        ("import sqlite3\nsqlite3.connect(path)", "sqlite"),
        ("from sqlite3 import connect\nconnect(path)", "sqlite"),
        ("run(sqlite3.connect, path)", "sqlite"),
        ("resources.open(TextVault, path)", "vault"),
        ("Vault(path).kv('meta')", "vault"),
        ("open_table(path, 'meta')", "vault"),
        ("path.open('rb').read()", "plain"),
        ("open(path, 'rb')", "plain"),
        ("os.open(path, 0)", "plain"),
        ("Path(path).read_bytes()", "plain"),
        ("shutil.copy2(path, other)", "plain"),
        ("await to_thread(copyfile, path, other)", "plain"),
    ],
)
def test_the_check_sees_every_way_to_open_one(source, kind):
    assert kind in _opens(source, True)
