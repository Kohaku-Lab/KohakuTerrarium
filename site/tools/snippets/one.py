"""Runs one snippet of the build page with a scripted model and prints what it printed.

python one.py <snippet> <file for the result>, started by run.py in a folder and a home of its own.
"""

import ast
import asyncio
import contextlib
import io
import json
import sys
from pathlib import Path

import httpx

from kohakuterrarium import Agent
from kohakuterrarium.testing import subprocess_seam
from kohakuterrarium.testing.llm import ScriptedLLM

SNIPPETS = Path(__file__).parents[2] / "src" / "snippets"


def call(name: str, **args: str) -> str:
    """A tool call as the model writes it."""
    lines = "\n".join(f"@@{key}={value}" for key, value in args.items())
    return f"[/{name}]\n{lines}\n[{name}/]"


# One list for each model a snippet uses, in the order they are first asked.
SAID = {
    "ask": [["Ferns and moss. Both burn in direct sun."]],
    "watch": [
        [
            call("read", path="notes.md"),
            "Keep the soil damp, and never put one in a south window.",
        ]
    ],
    "tool": [
        [
            call("check_stock", item="fern"),
            "Not yet: we have three. I can reserve those and order two more.",
        ]
    ],
    "plugin": [
        [
            call("write", path="orders.md", content="none"),
            "I may not touch the orders. Shall I ask Mei?",
        ]
    ],
    "two": [
        [
            call(
                "send_channel",
                channel="drafts",
                message="Fern. Likes shade. Water weekly.",
            ),
            "Sent.",
        ],
        ["Good. Add 'no direct sun' and print it."],
    ],
    "chain": [
        ["This elegant fern would love a shady corner of your home."],
        ["Fern: shade, weekly water"],
    ],
    "later": [["Noted."], ["For Mei."]],
    "service": [["Ferns and moss."]],
    "mcp": [
        [
            call("mcp_call", server="stock", tool="count", args='{"item": "fern"}'),
            "Three ferns, on the shelf by the door.",
        ]
    ],
}
# What the last model must have been shown: the work itself, not only an answer.
SHOWN = {
    "watch": "damp soil",
    "tool": "fern: 3",
    "plugin": "Orders are for people only.",
    "two": "Likes shade",
    "later": "reserved for Mei",
    "mcp": "3",
}


async def ask_service(app) -> str:
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://shop"
        ) as web:
            answer = await web.post("/ask", params={"text": "Which plants like shade?"})
    assert list(Path("sessions").glob("*.kohakutr")), "the service saved no session"
    return answer.text


async def run(name: str) -> str:
    asked: list[ScriptedLLM] = []
    said = iter(SAID[name])

    class Model(ScriptedLLM):
        """Takes its lines when it is first asked: a creature may build its model more than once."""

        async def chat(self, *args, **kwargs):
            if self not in asked:
                asked.append(self)
                self.__init__(next(said))
            async for chunk in super().chat(*args, **kwargs):
                yield chunk

    subprocess_seam.ScriptedLLM = Model
    # The page shows the settings of `creatures/stocked`; it is asked like the clerk in "ask".
    file, creature = ("ask", "stocked") if name == "mcp" else (name, "clerk")
    text = (SNIPPETS / f"{file}.py").read_text(encoding="utf-8")
    text = text.replace("creatures/clerk", f"creatures/{creature}")
    scope: dict = {"__name__": name}
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = compile(text, name, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        waiting = eval(code, scope)
        if waiting is not None:
            await waiting
        if name == "service":
            print(await ask_service(scope["app"]))
    left = len(list(said))
    assert not left, f"{left} models were never asked"
    if name in SHOWN:
        seen = json.dumps(asked[-1].call_log[-1], default=str)
        assert SHOWN[name] in seen, f"the model was not shown {SHOWN[name]!r}"
    return printed.getvalue()


async def anatomy() -> str:
    """Every part that the page names is in the creature built from `creatures/whole`."""
    clerk = await Agent.build("creatures/whole", llm=ScriptedLLM(["Hello."]))
    await clerk.start()
    try:
        plugins = [p["name"] for p in clerk.plugins.list_plugins() if p["enabled"]]
        triggers = [entry.trigger_type for entry in clerk.trigger_manager.list()]
        parts = {
            "prompt": "small plant shop" in clerk.get_system_prompt(),
            "controller": clerk.config.reasoning_effort == "high",
            "tools": "check_stock" in clerk.registry.list_tools(),
            "triggers": triggers == ["TimerTrigger"],
            "subagents": "pricer" in clerk.registry.list_subagents(),
            "input": type(clerk.input).__name__ == "ShopChat",
            "output": type(clerk.output_router.default_output).__name__ == "ShopReply",
            "plugins": "permgate" in plugins,
            "memory": clerk.config.compact
            == {"threshold": 0.8, "keep_recent_turns": 5},
        }
    finally:
        await clerk.stop()
    missing = [name for name, there in parts.items() if not there]
    assert not missing, f"missing in the creature: {missing}"
    return ""


if __name__ == "__main__":
    wanted = sys.argv[1]
    result = asyncio.run(anatomy() if wanted == "anatomy" else run(wanted))
    Path(sys.argv[2]).write_text(result, encoding="utf-8")
