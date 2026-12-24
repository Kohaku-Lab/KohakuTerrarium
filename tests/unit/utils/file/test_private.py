"""Unit tests for :mod:`kohakuterrarium.utils.file.private` and its users.

Permission bits are read back from the file system; on Windows, where they
carry no access rule, only the content is checked.
"""

import logging
import os
import stat
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth import config_write
from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.api.routes.identity import config_files
from kohakuterrarium.core.mcp_registry import load_global_mcp_servers
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles import api_keys
from kohakuterrarium.studio.identity.mcp.servers import save_servers
from kohakuterrarium.utils.file.private import (
    ensure_private_file,
    restrict_to_owner,
    write_private_text,
)

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows files have no POSIX permission bits"
)


@pytest.fixture(autouse=True)
def common_umask():
    previous = os.umask(0o022)
    yield
    os.umask(previous)


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    return tmp_path


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_write_creates_folders_and_replaces_text(tmp_path):
    path = tmp_path / "a" / "keys.yaml"
    write_private_text(path, "first, longer text")
    write_private_text(path, "鍵")
    assert path.read_text(encoding="utf-8") == "鍵"


def test_a_write_that_fails_leaves_the_old_secret(tmp_path):
    path = tmp_path / "keys.yaml"
    write_private_text(path, "old")
    with pytest.raises(UnicodeEncodeError):
        write_private_text(path, "\ud800")
    assert path.read_text(encoding="utf-8") == "old"


def test_ensure_keeps_existing_content(tmp_path):
    path = tmp_path / "auth.db"
    path.write_bytes(b"data")
    ensure_private_file(path)
    assert path.read_bytes() == b"data"


def test_restrict_ignores_a_missing_file(tmp_path):
    restrict_to_owner(tmp_path / "missing")
    assert not (tmp_path / "missing").exists()


@posix_only
def test_restrict_removes_only_shared_access(tmp_path):
    path = tmp_path / "keys"
    path.write_text("x")
    path.chmod(0o444)
    restrict_to_owner(path)
    assert _mode(path) == 0o400


@posix_only
def test_existing_open_file_is_closed_before_the_secret_is_written(tmp_path):
    path = tmp_path / "keys"
    path.write_text("old")
    path.chmod(0o644)
    write_private_text(path, "new")
    assert _mode(path) == 0o600


@posix_only
def test_symlinked_file_stays_a_symlink(tmp_path):
    target = tmp_path / "dotfiles"
    target.write_text("old")
    link = tmp_path / "keys"
    link.symlink_to(target)
    write_private_text(link, "new")
    assert link.is_symlink()
    assert target.read_text() == "new"
    assert _mode(target) == 0o600


@posix_only
def test_a_file_that_cannot_be_restricted_is_reported_once(
    tmp_path, monkeypatch, caplog
):
    path = tmp_path / "keys"
    path.write_text("x")
    path.chmod(0o644)

    def refuse(self, mode):
        raise PermissionError("not the owner")

    monkeypatch.setattr(type(path), "chmod", refuse)
    logger = logging.getLogger("kohakuterrarium.utils.file.private")
    logger.addHandler(caplog.handler)
    try:
        restrict_to_owner(path)
        restrict_to_owner(path)
    finally:
        logger.removeHandler(caplog.handler)
    reports = [r for r in caplog.records if "stays readable" in r.getMessage()]
    assert len({id(r) for r in reports}) == 1
    assert path.read_text() == "x"


def _write_keys():
    api_keys.save_api_key("openai", "sk-test-value")


def _write_tokens():
    CodexTokens(access_token="a", refresh_token="r").save()


def _write_servers():
    save_servers([{"name": "s", "env": {"TOKEN": "t"}}])


def _write_auth_config():
    config_write.write_auth_section({"host_token": "t"})


def _open_auth_db():
    ensure_migrated()


WRITERS = {
    "api_keys.yaml": _write_keys,
    "codex-auth.json": _write_tokens,
    "mcp_servers.yaml": _write_servers,
    "config.toml": _write_auth_config,
    "auth.db": _open_auth_db,
}
READERS = {
    "api_keys.yaml": lambda: api_keys.get_api_key("openai"),
    "codex-auth.json": CodexTokens.load,
    "mcp_servers.yaml": load_global_mcp_servers,
    "config.toml": config_write.read_config_toml,
}


@posix_only
@pytest.mark.parametrize("name", WRITERS)
def test_new_secret_files_are_private(config, name):
    WRITERS[name]()
    assert _mode(config / name) == 0o600


@posix_only
@pytest.mark.parametrize("name", READERS)
def test_reading_an_older_secret_file_makes_it_private(config, name):
    WRITERS[name]()
    (config / name).chmod(0o644)
    assert READERS[name]()
    assert _mode(config / name) == 0o600


@posix_only
def test_older_auth_db_and_its_journals_become_private(config):
    ensure_migrated()
    with connection() as holder:
        holder.execute("CREATE TABLE probe (x)")
        files = [config / f"auth.db{suffix}" for suffix in ("", "-wal", "-shm")]
        for path in files:
            path.chmod(0o644)
        with connection() as conn:
            assert conn.execute("SELECT count(*) FROM probe").fetchone()[0] == 0
            assert [_mode(path) for path in files] == [0o600] * 3


@posix_only
def test_another_programs_codex_file_is_left_alone(config, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    login_consent.allow(login_consent.CODEX_CLI)
    other = tmp_path / "codex" / "auth.json"
    other.parent.mkdir()
    other.write_text('{"access_token": "a", "refresh_token": "r"}')
    other.chmod(0o644)
    assert CodexTokens.load().access_token == "a"
    assert _mode(other) == 0o644


@posix_only
def test_the_auth_config_is_restricted_when_the_server_reads_it(config):
    path = config / "config.toml"
    path.write_text('[auth]\nhost_token = "t"\n', encoding="utf-8")
    path.chmod(0o644)
    assert load_auth_config().host_token == "t"
    assert _mode(path) == 0o600


@posix_only
@pytest.mark.parametrize("existing", [False, True])
def test_the_config_editor_writes_private_files(config, monkeypatch, existing):
    path = config / "api_keys.yaml"
    if existing:
        path.write_text("openai: old\n", encoding="utf-8")
        path.chmod(0o644)
    modes = []
    replace = os.replace

    def observed(source, target):
        modes.append(_mode(Path(source)))
        return replace(source, target)

    monkeypatch.setattr(os, "replace", observed)
    app = FastAPI()
    app.include_router(config_files.router)
    response = TestClient(app).put(
        "/config-files/api_keys/content", json={"content": "openai: sk-鍵\n"}
    )
    assert response.status_code == 200, response.text
    assert modes == [0o600]
    assert _mode(path) == 0o600
    assert path.read_text(encoding="utf-8") == "openai: sk-鍵\n"
