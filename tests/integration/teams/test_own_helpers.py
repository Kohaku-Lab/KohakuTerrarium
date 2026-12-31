"""Creatures that share a process, each with files of its own that import each other."""

import os
import pickle
import sys

import yaml

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

_TOOL = """
import importlib
import kohakuterrarium as kt
import helper
from helper import WHO, Note
from .helper import WHO as BESIDE
from shared.words import GREETING
import shared.words
by_text = importlib.import_module("helper").WHO


@kt.tool
def who() -> str:
    "Say whose helpers these are."
    import late
    helper.calls.append(WHO)
    said = [WHO, BESIDE, by_text, helper.WHO, late.WHO, GREETING, shared.words.GREETING]
    return " ".join([*said, str(len(helper.calls))])
"""
_SECOND = """
import kohakuterrarium as kt
import helper


@kt.tool
def count() -> str:
    "Say how often the other tool was called."
    return f"called {len(helper.calls)}"
"""
_HELPER = """
from dataclasses import dataclass
import json  # beside it lies a json.py that nobody means
from late import WHO as LATE

WHO = "{who}"
calls = []


@dataclass
class Note:
    text: str = json.dumps(LATE)
"""


def _write(root, who):
    files = {
        "tools/say.py": _TOOL,
        "tools/count.py": _SECOND,
        "tools/helper.py": _HELPER.format(who=who),
        "tools/late.py": f"WHO = '{who}'\n",
        "tools/json.py": "raise RuntimeError('this is not the library')\n",
        "custom/shared/__init__.py": "",
        "custom/shared/words.py": "from shared.more import MORE as GREETING\n",
        "custom/shared/more.py": f"MORE = 'hello-{who}'\n",
        "config.yaml": yaml.safe_dump(
            {
                "name": who,
                "system_prompt": "You say who you are.",
                "controller": {"tool_format": "native"},
                "tools": [
                    {
                        "name": name,
                        "type": "custom",
                        "module": f"./tools/{file}.py",
                        "class": name,
                    }
                    for name, file in (("who", "say"), ("count", "count"))
                ],
                "input": {"type": "none"},
                "output": {"type": "none"},
            }
        ),
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return str(root)


async def test_each_creature_has_the_helpers_of_its_own_folder(tmp_path):
    before = list(sys.path)

    async def said(engine, folder, tool="who"):
        """What a tool of a new creature from ``folder`` answers."""
        llm = ScriptedLLM([ScriptEntry(calls=[(tool, {})]), "Done."])
        creature = await engine.add_creature(folder, pwd=str(tmp_path), llm=llm)
        assert (await creature.agent.run("Who are you?", timeout=60)).status == "ok"
        answer = next(m for m in llm.call_log[-1] if m["role"] == "tool")
        return creature, str(answer["content"])

    async with Terrarium() as engine:
        ann, bob = _write(tmp_path / "a", "ann"), _write(tmp_path / "b", "bob")
        first, answer = await said(engine, ann)
        assert answer == "ann ann ann ann ann hello-ann hello-ann 1"
        _, answer = await said(engine, bob)
        assert answer == "bob bob bob bob bob hello-bob hello-bob 1"
        # Tools and creatures of one folder have its helpers together.
        assert (await said(engine, ann, "count"))[1] == "called 1"

        # What a helper made can be packed and comes back as the same class.
        tool = first.agent.registry.get_tool("who")
        note = vars(sys.modules[tool.function.__module__])["Note"]("hi")
        assert pickle.loads(pickle.dumps(note)) == note

        # A creature that comes after a change has the new helper; the former keeps its own.
        helper = tmp_path / "a/tools/helper.py"
        helper.write_text(_HELPER.format(who="anna"), encoding="utf-8")
        os.utime(helper, (1, 1))
        _, answer = await said(engine, ann)
        assert answer == "anna anna anna anna ann hello-ann hello-ann 1"
        assert tool.function().startswith("ann ann ann ann ann")
    assert sys.path == before and "helper" not in sys.modules
