"""Migration is explicit, preserves the source and never broadens its credential."""

import hashlib
import json
import os

import pytest

from kohakuterrarium.mcp_server.legacy import LegacyConnectionSource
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


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_a_legacy_record_is_read_in_any_encoding(tmp_path, workspace, legacy, encoding):
    path, data = legacy
    path.write_text(json.dumps(data), encoding=encoding)
    record = LegacyConnectionSource(workspace, tmp_path / "legacy").load()
    assert record.model_dump(include=set(data)) == data
    assert (record.port, record.tunnel) == (8765, "ngrok")


def test_stopped_legacy_migration_preserves_source_and_rekeys(
    tmp_path, store, workspace, legacy
):
    path, data = legacy
    config = tmp_path / "tools.json"
    config.write_text(
        json.dumps({"workspace": str(workspace), "tools": [{"name": "read"}]})
    )
    old = {**data, "port": 9123, "tunnel": "external", "tools_config": str(config)}
    path.write_text(json.dumps(old), encoding="utf-8")
    before = path.read_bytes()
    with FileLock(path.with_name("instance.lock")):
        with pytest.raises(RuntimeError, match="Stop"):
            migrate(store, workspace, "project", tmp_path / "legacy")
    assert not store.record_path.exists()
    result = migrate(store, workspace, "project", tmp_path / "legacy")
    assert result["migrated"] and not result["running"]
    new = store.load()
    for field in ("public_origin", "port", "tunnel"):
        assert getattr(new, field) == old[field]
    assert new.secret != old["secret"]
    assert old["secret"] not in str(result) and new.secret not in str(result)
    assert [t.name for t in store.tools(new).tools] == ["read"]
    assert store.registry.read()["project"].path == data["workspace"]
    assert path.read_bytes() == before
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
