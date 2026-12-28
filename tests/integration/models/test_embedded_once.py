"""A service that counts each text: the searches of a session never pay for one twice."""

import asyncio
from collections import Counter
from pathlib import Path

import pytest
from fastapi import FastAPI, Request

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.tables.state import IndexState
from kohakuterrarium.studio.sessions.search.build import build_index, index_status
from kohakuterrarium.studio.sessions.search.search import (
    prepare_search,
    search_session_history,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.network.local_server import serving

QUESTION = "water"


def _service(asked: Counter) -> FastAPI:
    app = FastAPI()

    @app.post("/embeddings")
    async def embed(request: Request):
        texts = (await request.json())["input"]
        asked.update(texts)
        # Long enough for another search to begin meanwhile.
        await asyncio.sleep(0.4)
        rows = [{"index": i, "embedding": [1.0, i + 1.0]} for i in range(len(texts))]
        return {"data": rows, "usage": {"prompt_tokens": len(texts)}}

    return app


@pytest.fixture
def asked():
    return Counter()


@pytest.fixture
def config(asked, monkeypatch):
    monkeypatch.setenv("EMBED_KEY", "k")
    with serving(_service(asked)) as url:
        embedding = {
            "provider": "api",
            "api_key_env": "EMBED_KEY",
            "base_url": url,
            "dimensions": 2,
        }
        yield AgentConfig(
            name="ann", system_prompt="Answer.", history={"embedding": embedding}
        )


async def _find(path, engine=None) -> None:
    """Search by meaning; without ``engine`` as another program does."""
    found = await search_session_history(
        path, q=QUESTION, mode="semantic", engine=engine
    )
    assert found["results"] and not found.get("warning"), found


def _make_index_first(monkeypatch, path) -> None:
    """Have another one make the index of ``path`` whole, right after the next search has
    found that there is none."""
    begin, waiting = IndexState.begin, [path]

    def after_another(state) -> None:
        while waiting:
            build_index(waiting.pop(), provider="api")
        begin(state)

    monkeypatch.setattr(IndexState, "begin", after_another)


def _begin_index_first(monkeypatch, path) -> None:
    """Have the page, which has no model, begin the index of ``path`` right after the next
    search has named its own."""
    name_model, waiting = HistoryIndex.remember_model, [path]

    def before_another(history, settings) -> None:
        name_model(history, settings)
        while waiting:
            asyncio.run(prepare_search(waiting.pop(), wait=5))

    monkeypatch.setattr(HistoryIndex, "remember_model", before_another)


def _forget_index(folder: Path) -> None:
    for file in (folder / ".kt-search").iterdir():
        file.unlink()


def _paid_again(asked: Counter) -> dict[str, int]:
    return {text: n for text, n in asked.items() if n > 1 and text != QUESTION}


async def test_two_who_search_at_once_pay_once(tmp_path, asked, config, monkeypatch):
    folder = tmp_path / "sessions"
    async with Terrarium(session_dir=folder) as engine:
        llm = ScriptedLLM([f"answer {n}" for n in range(6)])
        ann = await engine.add_creature(config, llm=llm, io="headless")
        path = Path(ann.agent.session_store.path)
        for n in range(3):
            assert (await ann.run(f"question {n}")).ok
        await asyncio.gather(_find(path, engine), _find(path, engine), _find(path))
        for n in range(3, 6):
            assert (await ann.run(f"question {n}")).ok
        await asyncio.gather(_find(path), _find(path, engine))
    assert {f"question {n}" for n in range(6)} <= asked.keys()
    assert not _paid_again(asked)

    # The same for a saved session, whose index is made while somebody searches.
    _forget_index(folder)
    asked.clear()
    building = asyncio.to_thread(build_index, path, provider="api")
    await asyncio.gather(_find(path), building, _find(path))
    assert {f"question {n}" for n in range(6)} <= asked.keys()
    assert not _paid_again(asked)

    # And when the other one has made it between two steps of a search.
    _forget_index(folder)
    asked.clear()
    _make_index_first(monkeypatch, path)
    await _find(path)
    assert {f"question {n}" for n in range(6)} <= asked.keys()
    assert not _paid_again(asked)

    # And when one without a model begins the index in between.
    _forget_index(folder)
    asked.clear()
    _begin_index_first(monkeypatch, path)
    await _find(path)
    assert index_status(path)["embedder"] == "api"
    assert {f"question {n}" for n in range(6)} <= asked.keys()
    assert not _paid_again(asked)
