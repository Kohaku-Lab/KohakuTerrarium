"""Starting and ending a program that outlives its starter."""

import os
import sys

from kohakuterrarium.computer.android.phone.programs import Program, kept_environment


async def test_a_program_writes_to_its_log_and_ends(tmp_path):
    log = tmp_path / "log"
    program = await Program.start(
        [sys.executable, "-c", "print('hello')"], dict(os.environ), log
    )
    assert await program.ended(20) and not program.alive
    assert log.read_text().strip() == "hello"
    await program.kill()


async def test_killing_ends_one_that_waits():
    code = "import time; time.sleep(60)"
    program = await Program.start([sys.executable, "-c", code], dict(os.environ))
    assert program.alive and not await program.ended(0.1)
    await program.kill()
    assert not program.alive


def test_no_key_is_passed_on(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    kept = kept_environment()
    assert "PATH" in kept and "SOME_API_KEY" not in kept
