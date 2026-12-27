"""What a connection of the former kind has to be before it is taken over."""

import hashlib
import json
import os

import pytest

from kohakuterrarium.mcp_server.migration import migrate
from kohakuterrarium.utils.file.lock import FileLock


@pytest.fixture
def workspace(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    return folder


@pytest.fixture
def legacy(tmp_path, workspace):
    """A saved version-one record of ``workspace``; yields its path and content."""
    identity = os.path.normcase(str(workspace.resolve()))
    key = hashlib.sha256(identity.encode()).hexdigest()[:32]
    path = tmp_path / "legacy" / key / "connection.json"
    path.parent.mkdir(parents=True)
    data = {
        "workspace": identity,
        "public_origin": "https://example.com",
        "secret": "a" * 43,
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, data


def test_only_a_stopped_source_is_taken_over_and_only_once(
    tmp_path, store, workspace, legacy
):
    path, data = legacy
    path.write_text(json.dumps({**data, "tunnel": "external"}), encoding="utf-8")
    with FileLock(path.with_name("instance.lock")):
        with pytest.raises(RuntimeError, match="Stop"):
            migrate(store, workspace, "project", tmp_path / "legacy")
    assert not store.record_path.exists()
    told = str(migrate(store, workspace, "project", tmp_path / "legacy"))
    assert data["secret"] not in told and store.load().secret not in told
    with pytest.raises(ValueError, match="empty"):
        migrate(store, workspace, "other", tmp_path / "legacy")


@pytest.mark.parametrize(
    "change",
    [None, "{broken", {"workspace": "elsewhere"}, {"version": 7}],
    ids=["missing", "corrupt", "of another folder", "unknown version"],
)
def test_invalid_legacy_source_never_creates_endpoint(
    tmp_path, store, workspace, legacy, change
):
    path, data = legacy
    if change is None:
        path.unlink()
    else:
        text = change if isinstance(change, str) else json.dumps({**data, **change})
        path.write_text(text, encoding="utf-8")
    before = path.read_bytes() if path.exists() else None
    with pytest.raises(ValueError):
        migrate(store, workspace, "project", tmp_path / "legacy")
    assert not store.record_path.exists() and not store.registry.read()
    assert (path.read_bytes() if path.exists() else None) == before
