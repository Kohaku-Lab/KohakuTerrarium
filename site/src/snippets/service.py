from contextlib import asynccontextmanager

from fastapi import FastAPI
from kohakuterrarium import Terrarium

@asynccontextmanager
async def life(app):
    async with Terrarium(session_dir="sessions") as engine:
        app.state.clerk = await engine.add_creature("creatures/clerk")
        yield

app = FastAPI(lifespan=life)

@app.post("/ask")
async def ask(text: str):
    result = await app.state.clerk.run(text)
    return {"answer": result.text}
