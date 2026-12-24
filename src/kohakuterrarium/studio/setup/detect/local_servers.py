"""Model servers running on this computer."""

import asyncio
from collections import Counter
from dataclasses import replace
from typing import Any

from kohakuterrarium.llm.discovery import is_chat_model
from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.studio.setup.detect.source import Source
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

_CONNECT_SECONDS = 0.3
_ANSWER_SECONDS = 0.6
# Where servers listen by default, and whose port it is. Several share the
# others: 8000 vLLM and Rapid-MLX, 8080 MLX LM and older llama.cpp, 9931 llama.cpp.
_ADDRESSES = {
    "http://127.0.0.1:11434/v1": "ollama",
    "http://127.0.0.1:1234/v1": "lmstudio",
    "http://127.0.0.1:8000/v1": "",
    "http://127.0.0.1:8080/v1": "",
    "http://127.0.0.1:9931/v1": "",
}
# ``owned_by`` of the model lists, in lower case.
_OWNERS = (
    "rapid-mlx",
    "vllm",
    "llamacpp",
    "sglang",
    "mlx-lm",
    "omlx",
    "koboldcpp",
    "tabbyapi",
)


async def find_servers() -> list[Source]:
    """The model servers that answer at once, with the models that can chat."""
    async with httpx.AsyncClient(timeout=_CONNECT_SECONDS, trust_env=False) as client:
        found = await asyncio.gather(
            *(_ask(client, url, name) for url, name in _ADDRESSES.items())
        )
    servers = [source for source in found if source is not None]
    names = Counter(source.provider for source in servers)
    return [
        _with_port(source) if source.provider and names[source.provider] > 1 else source
        for source in servers
    ]


def _with_port(source: Source) -> Source:
    """``source`` named with its port, to tell it from another of the same program."""
    name = f"{providers.info(source.provider).name} :{source.port}"
    return replace(source, values={"name": name})


async def _ask(client: "httpx.AsyncClient", url: str, name: str) -> Source | None:
    """The server at ``url``; ``name`` is whose port it is, if it says no name itself."""
    try:
        response = await asyncio.wait_for(client.get(f"{url}/models"), _ANSWER_SECONDS)
        response.raise_for_status()
        rows = _models(response.json())
    except (httpx.HTTPError, asyncio.TimeoutError, ValueError):
        return None
    if rows is None:
        return None
    models = tuple(row["id"] for row in rows if is_chat_model(row))
    if not models and not name:
        return None
    detail = "detail" if models else "empty"
    provider = _owner(rows) or name
    return Source("server", provider, base_url=url, models=models, detail=detail)


def _models(body: Any) -> list[dict[str, Any]] | None:
    """The rows of an OpenAI-style model list; None for any other answer."""
    if not isinstance(body, dict) or body.get("object") != "list":
        return None
    rows = body.get("data") or []
    if not isinstance(rows, list) or not all(map(_is_model, rows)):
        return None
    return rows


def _is_model(row: Any) -> bool:
    if not isinstance(row, dict) or row.get("object") != "model":
        return False
    return isinstance(row.get("id"), str) and bool(row["id"].strip())


def _owner(rows: list[dict[str, Any]]) -> str:
    """The program that says it serves ``rows``; empty for one setup does not know."""
    said = (str(row.get("owned_by")).lower() for row in rows)
    return next((owner for owner in said if owner in _OWNERS), "")


__all__ = ["find_servers"]
