"""``/api/app/open-session``: open a session file the desktop shell was given."""

import asyncio
import sqlite3

import httpx
from fastapi import FastAPI

from kohakuterrarium.api.routes.app import open as app_open
from tests.helpers.loop_witness import LoopWitness


async def test_a_session_file_is_copied_beside_the_loop_and_another_file_refused(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    source, notes = tmp_path / "shared.kohakutr", tmp_path / "notes.txt"
    connection = sqlite3.connect(source)
    connection.execute("CREATE TABLE events (body TEXT)")
    connection.commit()
    connection.close()
    notes.write_text("x")
    witness = LoopWitness(asyncio.get_running_loop())
    import_file = app_open.import_session_file

    def observed_import(path, session_dir):
        witness.observe()
        return import_file(path, session_dir)

    monkeypatch.setattr(app_open, "import_session_file", observed_import)
    app = FastAPI()
    app.include_router(app_open.router, prefix="/api/app")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as client:

        async def opens(path):
            return await client.post("/api/app/open-session", json={"path": str(path)})

        assert (await opens(source)).json() == {"session_name": "shared"}
        assert (tmp_path / "sessions" / "shared.kohakutr").is_file()
        assert (await opens(notes)).status_code == 400
    assert witness.never_blocked
