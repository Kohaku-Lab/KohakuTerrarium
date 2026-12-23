"""Model servers running on this computer."""

import asyncio


from kohakuterrarium.studio.setup.detect.source import Source
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

_TIMEOUT = 0.3
_SERVERS = {
    "ollama": "http://127.0.0.1:11434/v1",
    "lmstudio": "http://127.0.0.1:1234/v1",
}
_NOT_CHAT = ("embed", "rerank", "whisper")


async def find_servers() -> list[Source]:
    """Ollama and LM Studio with their models, when they answer at once."""
    async with httpx.AsyncClient(timeout=_TIMEOUT, trust_env=False) as client:
        found = await asyncio.gather(
            *(_ask(client, name, url) for name, url in _SERVERS.items())
        )
    return [source for source in found if source is not None]


async def _ask(client: "httpx.AsyncClient", name: str, url: str) -> Source | None:
    try:
        response = await client.get(f"{url}/models")
        response.raise_for_status()
        rows = response.json().get("data") or []
        ids = [str(row["id"]) for row in rows]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return None
    models = tuple(m for m in ids if not any(word in m.lower() for word in _NOT_CHAT))
    detail = "detail" if models else "empty"
    return Source("server", name, base_url=url, models=models, detail=detail)


__all__ = ["find_servers"]
