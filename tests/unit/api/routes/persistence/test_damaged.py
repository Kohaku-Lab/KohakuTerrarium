"""What the server answers about a session file that is damaged."""

import os
from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.session.store import SessionStore

VIEWS = (
    "summary",
    "tree",
    "exchanges",
    "turns",
    "timeline",
    "events",
    "export",
    "history",
    "history/alice",
    "subagents",
)


def _session(path):
    store = SessionStore(path)
    store.init_meta(
        "s", config_type="agent", config_path="", pwd=str(path.parent), agents=["alice"]
    )
    for number in range(200):
        store.append_event("alice", "user_input", {"content": f"{number} " * 100})
    store.close(update_status=False)
    return path.read_bytes()


@pytest.mark.parametrize(
    ("damage", "break_it"),
    [
        ("unreadable", lambda data: b""),
        ("unreadable", lambda data: b"only some words " * 300),
        ("unreadable", lambda data: b"\0" * len(data)),
        ("unreadable", lambda data: data[:4096] + b"\0" * (len(data) - 4096)),
        ("repairable", lambda data: data[: len(data) // 2]),
    ],
    ids=["empty", "words", "zeros", "no rows", "cut off"],
)
def test_every_view_of_a_damaged_session_says_so_and_it_can_be_saved_and_deleted(
    tmp_path, monkeypatch, damage, break_it
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    path = tmp_path / "broken.kohakutr"
    data = _session(tmp_path / "good.kohakutr")
    broken = break_it(data)
    path.write_bytes(broken)
    os.utime(path, (1_700_000_000, 1_700_000_000))
    with TestClient(create_app(), raise_server_exceptions=False) as client:

        def listed():
            rows = client.get("/api/sessions?refresh=true").json()["sessions"]
            return {row["name"]: row["damage"] for row in rows}

        assert listed() == {"good": "", "broken": damage}
        answers = [client.get(f"/api/sessions/broken/{view}") for view in VIEWS]
        if damage == "unreadable":
            for asked in ("resume/preflight", "resume"):
                url = f"/api/sessions/broken/{asked}"
                answers.append(client.post(url, json={}))
        assert {answer.status_code for answer in answers} == {409}
        [reason] = {answer.json()["detail"] for answer in answers}
        assert path.name in reason
        assert {answer.json()["damage"] for answer in answers} == {damage}

        raw = client.get("/api/sessions/broken/file")
        assert raw.content == broken == path.read_bytes()
        # What a program that died has said last lies beside the file.
        log = path.with_name(f"{path.name}-wal")
        log.write_bytes(b"the newest rows")
        both = client.get("/api/sessions/broken/file")
        assert "broken%20%28damaged" in both.headers["content-disposition"]
        with ZipFile(BytesIO(both.content)) as archive:
            found = {name: archive.read(name) for name in archive.namelist()}
        assert found == {path.name: broken, log.name: b"the newest rows"}
        assert client.delete("/api/sessions/broken").status_code == 200
        assert not path.exists() and listed() == {"good": ""}
