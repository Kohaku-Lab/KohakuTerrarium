"""Workflow: in the app on a phone two creatures run Python at the same time; one is
stopped in an endless loop, one crashes, and both go on in the KT that is still there.

Android is played by ``PhoneApp``; the processes, the tool and the creatures are real.
"""

import asyncio
import os
import sys

import pytest
import yaml

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.process.in_app import outside
from tests.helpers.system.phone_app import PhoneApp
from tests.helpers.waiting import finish_within, wait_until

pytestmark = pytest.mark.skipif(os.name == "nt", reason="hands files to a process")

LOOP = "open('looping', 'w').close()\nwhile True: pass"
CRASH = "print('before', flush=True)\nimport os; os.abort()"
HELLO = "import time; time.sleep(.3); print('from NAME')"


def _python(match: str, *codes: str, **args) -> ScriptEntry:
    calls = [("python", {"code": code, **args}) for code in codes]
    return ScriptEntry(match=match, calls=calls)


def _told(llm: ScriptedLLM) -> str:
    """What the last results say to the model."""
    return "\n".join(str(one["content"]) for one in llm.last_messages[-3:])


async def test_two_creatures_run_python_in_the_app_on_a_phone(tmp_path, monkeypatch):
    app = PhoneApp()
    monkeypatch.setenv("KT_PROFILE", "mobile")
    monkeypatch.setitem(sys.modules, "java", app)
    monkeypatch.setattr(outside, "pool", outside.Pool())
    models, creatures = {}, {}
    async with Terrarium(session_dir=str(tmp_path / "saved")) as engine:
        for name in ("anna", "bert"):
            folder = tmp_path / name
            folder.mkdir()
            config = {
                "name": name,
                "system_prompt": "You compute.",
                "controller": {"tool_format": "native"},
                "tools": [{"name": "python", "type": "builtin"}],
                "input": {"type": "none"},
                "output": {"type": "none"},
            }
            (folder / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
            hello = HELLO.replace("NAME", name)
            models[name] = ScriptedLLM(
                [
                    _python("say hello", hello, "import os; print(os.getcwd())"),
                    _python("loop", LOOP),
                    _python("crash", CRASH),
                    _python("last", "print(6 * 7)"),
                    ScriptEntry("Done."),
                ]
            )
            creatures[name] = await engine.add_creature(
                str(folder), pwd=str(folder), llm=models[name]
            )
        anna, bert = (creatures[name].agent for name in ("anna", "bert"))

        # Both at once, two calls each: every result is where it belongs.
        await asyncio.gather(anna.run("say hello"), bert.run("say hello"))
        for name, other in (("anna", "bert"), ("bert", "anna")):
            told = _told(models[name])
            assert f"from {name}" in told and str(tmp_path / name) in told
            assert other not in told.replace(str(tmp_path), "")

        # Stop ends the loop itself, not only the waiting for it.
        turn = asyncio.create_task(anna.run("loop", raise_on_error=False))
        await wait_until((tmp_path / "anna" / "looping").exists)
        anna.interrupt()
        await finish_within(turn, "the stopped turn", 20)
        await wait_until(lambda: len(app.running()) <= 1, what="the loop has ended")

        # A crash is a result like others.
        await bert.run("crash", raise_on_error=False)
        told = _told(models["bert"])
        assert "before" in told and "code -6" in told and "Aborted" in told

        for name in ("anna", "bert"):
            await creatures[name].agent.run("last")
            assert "42" in _told(models[name])
    await wait_until(
        lambda: outside.pool.cool_down() or not app.running(),
        what="no process is left",
    )
