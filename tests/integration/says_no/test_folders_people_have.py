"""A project in a folder as people have them: how it is called, how deep it lies, and
what else on this computer uses its files."""

import ctypes
import json
import os
import threading
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.platform.long_path import allow_long_paths

ODD = "專案 & #2 50%PATH% 🐉 'x' test"
DEEP = "/".join(f"ein Ordner mit einem langen Namen {n}" for n in range(8))
FILE = "新 檔#1 & 100% 🐉.txt"


@pytest.mark.parametrize("name", [ODD, DEEP], ids=["odd", "deep"])
async def test_a_creature_works_in_it(tmp_path, name):
    """Faults: a name that a shell or an address takes apart; a path of more than 260
    characters that Windows does not find; a command there that fails without a word."""
    assert allow_long_paths()
    home, project = tmp_path / "creature", tmp_path / name
    home.mkdir()
    project.mkdir(parents=True)
    tools = [{"name": one} for one in ("write", "read", "edit", "grep", "bash")]
    config = {"name": "a", "system_prompt": "hello", "tools": tools}
    (home / "config.json").write_text(json.dumps(config), "utf-8")
    calls = [
        ("write", {"path": f"sub 資/{FILE}", "content": "one apple\ntwo pears\n"}),
        ("read", {"path": f"sub 資/{FILE}"}),
        ("edit", {"path": f"sub 資/{FILE}", "old": "two pears", "new": "a plum"}),
        ("grep", {"pattern": "plum"}),
        ("bash", {"command": "echo made > made.txt"}),
    ]
    llm = ScriptedLLM([*(ScriptEntry(calls=[call]) for call in calls), "Done."])
    agent = await Agent.build(home, llm=llm, pwd=str(project), io="headless")
    await agent.start()
    try:
        await agent.run("work")
    finally:
        await agent.stop()

    told = [str(m["content"]) for m in llm.call_log[-1] if m["role"] == "tool"]
    assert (project / "sub 資" / FILE).read_text("utf-8") == "one apple\na plum\n"
    assert f"{FILE}:2: a plum" in told[3]
    # Windows starts no program so deep down where the disk keeps no short names.
    nowhere = os.name == "nt" and name == DEEP and str(project) in told[4]
    assert nowhere or (project / "made.txt").read_text("utf-8").strip() == "made"


def _hold(path: Path, seconds: float) -> threading.Timer:
    """Windows: open ``path`` as a program that syncs does, others may only read it."""
    system = ctypes.WinDLL("kernel32")
    system.CreateFileW.restype = ctypes.c_void_p
    handle = system.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)
    letting_go = threading.Timer(
        seconds, lambda: system.CloseHandle(ctypes.c_void_p(handle))
    )
    letting_go.start()
    return letting_go


def test_the_page_changes_its_files(tmp_path_factory):
    """Faults: every line of a file changed by saving it; a refusal while a program
    holds the file for a moment; one that no language of the page has."""
    project = tmp_path_factory.mktemp("project")
    file, moved = project / FILE, project / "moved & #2.txt"

    def ask(what, **body):
        return client.post(f"/api/files/{what}", json=body)

    with TestClient(create_app()) as client:
        for end in (b"\n", b"\r\n"):
            file.write_bytes(end.join((b"a", b"b", b"")))
            shown = client.get("/api/files/read", params={"path": str(file)}).json()
            content = shown["content"].replace("\r\n", "\n") + "c\n"
            assert ask("write", path=str(file), content=content).status_code == 200
            assert file.read_bytes() == end.join((b"a", b"b", b"c", b""))

        for what, held, body in (
            ("write", file, {"path": str(file), "content": "new"}),
            ("rename", file, {"old_path": str(file), "new_path": str(moved)}),
            ("delete", moved, {"path": str(moved)}),
        ):
            holding = _hold(held, 0.3) if os.name == "nt" else None
            assert ask(what, **body).status_code == 200, what
            if holding:
                holding.join()
        assert list(project.iterdir()) == []

        if os.name != "nt" and os.geteuid() == 0:
            return
        file.write_text("kept", "utf-8")
        file.chmod(0o444)
        project.chmod(0o555)
        try:
            refused = ask("write", path=str(file), content="lost")
        finally:
            project.chmod(0o755)
            file.chmod(0o644)
        said = refused.json()
        assert (refused.status_code, said["code"]) == (403, "denied")
        assert FILE in said["detail"] and len({*said["said"].values()}) == 5
        assert file.read_text("utf-8") == "kept"


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a file in use")
async def test_a_session_comes_back_while_a_program_syncs_its_files(tmp_path):
    """Faults: a lock file held for a moment that keeps the session from coming back; a
    session file held while it is opened, which SQLite then only reads until the end."""
    creature, sessions = tmp_path / "creature", tmp_path / "sessions"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: a\nsystem_prompt: hello\n", "utf-8")
    async with Terrarium(session_dir=sessions) as engine:
        made = await engine.add_creature(str(creature), llm=ScriptedLLM(["one"]))
        await made.agent.run("an apple")
    [file] = sessions.glob("*.kohakutr")

    holding = _hold(Path(f"{file}.lock"), 0.3)
    store = SessionStore(file, writer_lock=True)
    holding.join()
    store.close(update_status=False)

    file.chmod(0o444)
    store = SessionStore(file)
    file.chmod(0o666)
    store.append_event("a", "text_chunk", {"content": "a pear"})
    store.flush()
    with closing(SessionStore(file)) as other:
        assert "a pear" in str(other.get_events("a"))
    store.close(update_status=False)
