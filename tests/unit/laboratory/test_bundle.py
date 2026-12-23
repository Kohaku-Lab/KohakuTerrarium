"""Unit tests for :mod:`kohakuterrarium.laboratory.bundle`."""

import base64
import hashlib

import pytest

import kohakuterrarium.laboratory.bundle as bundle_mod
from kohakuterrarium.laboratory.bundle import (
    DeployError,
    push_bundle,
    read_folder,
    wire_files,
)


class TestReadFolder:
    def test_missing_path(self, tmp_path):
        with pytest.raises(DeployError, match="does not exist"):
            read_folder(tmp_path / "ghost")

    def test_not_a_directory(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_text("x")
        with pytest.raises(DeployError, match="not a directory"):
            read_folder(f)

    def test_empty_directory(self, tmp_path):
        with pytest.raises(DeployError, match="no files found"):
            read_folder(tmp_path)

    def test_files_by_portable_path_without_repository_data(self, tmp_path):
        for rel, text in (
            ("config.yaml", "name: alice"),
            ("prompts/system.md", "prompt"),
            (".git/HEAD", "ref"),
            ("__pycache__/x.pyc", "x"),
        ):
            path = tmp_path / rel
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        assert read_folder(tmp_path) == {
            "config.yaml": b"name: alice",
            "prompts/system.md": b"prompt",
        }

    def test_a_file_that_is_too_large(self, tmp_path, monkeypatch):
        (tmp_path / "a.txt").write_text("a" * 60)
        monkeypatch.setattr(bundle_mod, "MAX_BUNDLE_FILE_BYTES", 50)
        with pytest.raises(DeployError, match=r"file a\.txt exceeds 50 bytes"):
            read_folder(tmp_path)


async def test_a_large_folder_takes_several_requests(monkeypatch):
    monkeypatch.setattr(bundle_mod, "REQUEST_CHARS", 10)
    sent = []

    class Sender:
        async def request(self, *, body, **_rest):
            sent.append(body)
            return {"target_path": "/there"}

    files = {"a": ["1", "x" * 6], "b": ["2", "x" * 4], "c": ["3", "x" * 30]}
    assert await push_bundle(Sender(), "w1", "scout", files) == "/there"
    assert [list(body["files"]) for body in sent] == [["a", "b"], ["c"]]
    assert {body["name"] for body in sent} == {"scout"}


def test_files_travel_with_their_hash():
    assert wire_files({"a": b"data"}) == {
        "a": [
            hashlib.sha256(b"data").hexdigest(),
            base64.b64encode(b"data").decode("ascii"),
        ]
    }
