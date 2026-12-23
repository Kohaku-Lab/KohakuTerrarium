"""Unit tests for ``studio/node/sessions/here.py`` in a process that loaded nothing else."""

import subprocess
import sys

import pytest

_ASK = """
import asyncio
from kohakuterrarium.studio.node.sessions.here import ask_here, job_here, stream_here
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

async def main():
    async with Terrarium() as engine:
        ask = {{"ask": ask_here, "job": job_here, "stream": stream_here}}[{how!r}]
        try:
            await ask(LocalTerrariumService(engine), {name!r}, **{args!r})
        except NodeOperationError as error:
            print("missing", error)
        except Exception as error:
            print("known", type(error).__name__)
        else:
            print("known")

asyncio.run(main())
"""


@pytest.mark.parametrize(
    ("how", "name", "args"),
    [
        ("ask", "sessions.add_creature", {"session_id": "none", "config": None}),
        ("job", "sessions.add_creature", {"session_id": "none", "config": None}),
        ("stream", "attach.chat", {}),
    ],
)
def test_the_first_question_in_a_process_finds_its_operation(how, name, args):
    code = _ASK.format(how=how, name=name, args=args)
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines()[-1].startswith("known"), done.stdout
