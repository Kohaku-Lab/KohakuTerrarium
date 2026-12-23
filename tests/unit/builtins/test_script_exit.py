"""A Python script that uses a creature ends when its code ends."""

import subprocess
import sys

import pytest

_SCRIPT = """\
import asyncio
import sys

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.testing.llm import ScriptedLLM

CONFIG = {
    "name": "solo",
    "system_prompt": "You answer.",
    "input": {"type": sys.argv[1]},
    "output": {"type": "stdout"},
}


async def main():
    async with Terrarium() as engine:
        solo = await engine.add_creature(
            build_agent_config(CONFIG), llm=ScriptedLLM(["The answer."])
        )
        print("RESULT", (await solo.run("hi")).text)
    print("LEFT")


asyncio.run(main())
"""


@pytest.mark.timeout(120)
@pytest.mark.parametrize("input_type", ["cli", "cli_nonblocking"])
def test_an_open_stdin_does_not_keep_the_process_alive(tmp_path, input_type):
    script = tmp_path / "script.py"
    script.write_text(_SCRIPT, encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-u", "-W", "ignore", str(script), input_type],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    seen = []
    try:
        for line in process.stdout:
            seen.append(line)
            if "LEFT" in line:
                break
        assert any("RESULT The answer." in line for line in seen), "".join(seen)
        assert process.wait(timeout=20) == 0
    finally:
        process.kill()
        process.communicate()
