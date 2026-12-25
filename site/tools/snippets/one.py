"""Runs `ask.py` with a scripted model and prints what it printed.

python one.py <snippet> <file for the result>, started by run.py in a folder and a home of its own.
"""

import ast
import asyncio
import contextlib
import io
import sys
from pathlib import Path

from kohakuterrarium.testing import subprocess_seam
from kohakuterrarium.testing.llm import ScriptedLLM

ANSWER = "Ferns and moss. Both burn in direct sun."


async def run(text: str) -> str:
    asked: list[ScriptedLLM] = []

    class Model(ScriptedLLM):
        """Gives the answer: a creature may build its model more than once."""

        async def chat(self, *args, **kwargs):
            if self not in asked:
                asked.append(self)
                self.__init__([ANSWER])
            async for chunk in super().chat(*args, **kwargs):
                yield chunk

    subprocess_seam.ScriptedLLM = Model
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = compile(text, "ask", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        await eval(code, {"__name__": "ask"})
    assert len(asked) == 1, f"{len(asked)} models were asked"
    return printed.getvalue()


if __name__ == "__main__":
    snippet = Path(sys.argv[1]).read_text(encoding="utf-8")
    Path(sys.argv[2]).write_text(asyncio.run(run(snippet)), encoding="utf-8")
