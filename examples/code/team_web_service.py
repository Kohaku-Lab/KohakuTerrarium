"""
Team web service — a team of creatures behind a web page of your own.

Demonstrates:
  - one ``Terrarium`` for the whole service, a team of its own for each open page
  - ``creature.attach()``: hear every member, also one that another member woke
  - ``wire_output``: the checker reads what the clerk answered
  - ``remove_creature``: the team goes when its page is closed

FastAPI and uvicorn come with KohakuTerrarium. Nobody is asked who they are here:
put the login of your own service in front before others can reach it.

Usage:
    python team_web_service.py        # then open http://127.0.0.1:8010
"""

import asyncio
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse

from kohakuterrarium import Activity, Terrarium, TextChunk
from kohakuterrarium.core.config.types import AgentConfig

PAGE = """<!doctype html><meta charset="utf-8"><title>Plant shop</title>
<form id="form"><input id="text" autofocus><button>Send</button></form>
<pre id="said" style="white-space: pre-wrap"></pre>
<script>
const socket = new WebSocket(location.href.replace("http", "ws") + "team")
const said = document.getElementById("said")
socket.onmessage = (message) => {
  const part = JSON.parse(message.data)
  if (part.kind === "starts") said.textContent += `\\n\\n${part.who}: `
  if (part.kind === "failed") said.textContent += `[${part.text}]`
  if (part.kind === "text") said.textContent += part.text
}
document.getElementById("form").onsubmit = (event) => {
  event.preventDefault()
  const field = document.getElementById("text")
  said.textContent += `\\n\\nyou: ${field.value}`
  socket.send(field.value)
  field.value = ""
}
</script>"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    """The engine starts and stops with the service, in its event loop."""
    async with Terrarium() as engine:
        app.state.engine = engine
        yield


app = FastAPI(lifespan=lifespan)


async def open_team(engine: Terrarium) -> list:
    """A clerk, and a checker that reads every answer of the clerk."""
    clerk = await engine.add_creature(
        AgentConfig(name="clerk", system_prompt="You are the clerk of a plant shop."),
        io="headless",
    )
    checker = await engine.add_creature(
        AgentConfig(
            name="checker",
            system_prompt="You read what the clerk of a plant shop told a customer. "
            "Say in one sentence whether it is good for the plant.",
        ),
        graph=clerk.graph_id,
        io="headless",
    )
    await engine.wire_output(clerk, checker.creature_id)
    return [clerk, checker]


async def show(member, socket: WebSocket) -> None:
    """Send what ``member`` says to the page, whatever made it speak."""
    async with member.attach() as events:
        async for event in events:
            part = None
            match event:
                case TextChunk(text):
                    part = {"kind": "text", "text": text}
                case Activity("processing_start"):
                    part = {"kind": "starts"}
                case Activity("processing_error", detail):
                    part = {"kind": "failed", "text": detail}
            if part:
                await socket.send_json({"who": member.name, **part})


@app.get("/", response_class=HTMLResponse)
async def page() -> str:
    """The page that talks to the team."""
    return PAGE


@app.websocket("/team")
async def talk(socket: WebSocket) -> None:
    """One team for as long as the page is open."""
    await socket.accept()
    engine: Terrarium = socket.app.state.engine
    team = await open_team(engine)
    tasks = {asyncio.create_task(show(member, socket)) for member in team}
    try:
        async for text in socket.iter_text():
            turn = asyncio.create_task(team[0].run(text, raise_on_error=False))
            tasks.add(turn)
            turn.add_done_callback(tasks.discard)
    finally:
        for task in list(tasks):
            task.cancel()
        for member in team:
            await engine.remove_creature(member)


if __name__ == "__main__":
    uvicorn.run(app, port=8010, timeout_graceful_shutdown=5)
