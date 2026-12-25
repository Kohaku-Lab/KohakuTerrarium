"""What a model server on this network gives its model: the context it runs with.

Ollama, LM Studio, llama.cpp and vLLM decide themselves how much context a model has,
often much less than it can take. :func:`ask_server` asks their own API.
"""

import time
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.llm.profiles.types import TAKES
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

logger = get_logger(__name__)

OLLAMA, LLAMACPP, LMSTUDIO, VLLM = "ollama", "llamacpp", "lmstudio", "vllm"
# The names the programs give themselves.
NAMES = {
    OLLAMA: "Ollama",
    LLAMACPP: "llama.cpp",
    LMSTUDIO: "LM Studio",
    VLLM: "vLLM",
}
_ANSWER_S = 2.0
# A large model may take minutes to come from a slow disk.
_LOAD_S = 900.0
# Several creatures begin at the same time with one model.
_FRESH_S = 5.0


@dataclass(frozen=True)
class Served:
    """One model as its server runs it; 0 for what the server does not tell."""

    program: str
    # Tokens of context that it has, and that it could have.
    room: int = 0
    most: int = 0
    calls_tools: bool = True
    # What the model takes beside text, as names in ``types.TAKES``.
    takes: tuple[str, ...] | None = None


# One that tells nothing is another program; it is not asked before every turn.
_SILENT_S = 300.0

_known: dict[tuple[str, str], tuple[float, Served | None]] = {}


async def ask_server(
    base_url: str, model: str, key: str = "", *, load: bool = False
) -> Served | None:
    """How the server at ``base_url`` runs ``model``; None when it does not say.

    Ollama and LM Studio know the context only of a model in memory. ``load`` has them
    load it, as the first request would.
    """
    place = (base_url.rstrip("/"), model)
    asked_at, before = _known.get(place, (0.0, None))
    fresh = _FRESH_S if before is not None else _SILENT_S
    if place in _known and time.monotonic() - asked_at < fresh:
        return before
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with async_client(timeout=_ANSWER_S, headers=headers) as client:
            found = await _Asking(client, *place, load).answer(before)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        logger.debug("Model server tells nothing", url=base_url, error=str(error))
        return None
    if found is not None and not found.room:
        return None
    _known[place] = (time.monotonic(), found)
    return found


class _Asking:
    """The questions to one server about one model."""

    def __init__(self, client: Any, base_url: str, model: str, load: bool) -> None:
        self._client = client
        self._base = base_url
        self._root = base_url.removesuffix("/v1")
        self._model = model
        self._load = load

    async def answer(self, before: Served | None) -> Served | None:
        """What the server tells now; ``before`` is what it told the last time."""
        ways = {
            VLLM: self._openai,
            LLAMACPP: self._llamacpp,
            OLLAMA: self._ollama,
            LMSTUDIO: self._lmstudio,
        }
        if before is not None:
            if found := await ways[before.program](before):
                return found
        for way in ways.values():
            if found := await way(None):
                return found
        return None

    async def _openai(self, before: Served | None) -> Served | None:
        rows = await self._get(f"{self._base}/models", "data")
        row = self._row(rows, "id") or {}
        room = _count(row.get("max_model_len"))
        return Served(VLLM, room) if room else None

    async def _llamacpp(self, before: Served | None) -> Served | None:
        query = {"model": self._model, "autoload": "false"}
        settings = await self._get(
            f"{self._root}/props", "default_generation_settings", query
        )
        room = _count(settings.get("n_ctx")) if isinstance(settings, dict) else 0
        if not room:
            return None
        if before is not None:
            return replace(before, room=room)
        rows = await self._get(f"{self._base}/models", "data")
        row = self._row(rows, "id") or (rows[0] if _only(rows) else {})
        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
        most = _count(meta.get("n_ctx_train"))
        return Served(LLAMACPP, room, most, takes=_taken(row))

    async def _ollama(self, before: Served | None) -> Served | None:
        running = await self._get(f"{self._root}/api/ps", "models")
        if not isinstance(running, list):
            return None
        row = self._row(running, "name")
        if row is None and self._load:
            await self._post("/api/generate", {"model": self._model}, _LOAD_S)
            running = await self._get(f"{self._root}/api/ps", "models")
            row = self._row(running, "name")
        room = _count((row or {}).get("context_length"))
        if before is not None:
            return replace(before, room=room or before.room)
        told = await self._post("/api/show", {"model": self._model}, _ANSWER_S)
        info, can = told.get("model_info"), told.get("capabilities")
        most = [
            _count(value)
            for name, value in (info if isinstance(info, dict) else {}).items()
            if name.endswith(".context_length")
        ]
        calls = "tools" in can if isinstance(can, list) else True
        return Served(OLLAMA, room, max(most, default=0), calls)

    async def _lmstudio(self, before: Served | None) -> Served | None:
        url = f"{self._root}/api/v0/models"
        row = self._row(await self._get(url, "data"), "id")
        if row is None:
            return None
        if row.get("state") != "loaded" and self._load:
            asked = {
                "model": self._model,
                "messages": [{"role": "user", "content": "."}],
                "max_tokens": 1,
            }
            await self._post("/v1/chat/completions", asked, _LOAD_S)
            row = self._row(await self._get(url, "data"), "id") or row
        room = _count(row.get("loaded_context_length"))
        return Served(LMSTUDIO, room, _count(row.get("max_context_length")))

    def _row(self, rows: Any, name: str) -> dict[str, Any] | None:
        names = (self._model, f"{self._model}:latest")
        found = (r for r in rows or () if isinstance(r, dict) and r.get(name) in names)
        return next(found, None) if isinstance(rows, list) else None

    async def _get(self, url: str, field: str, query: dict | None = None) -> Any:
        """The value of ``field`` in the answer; None from a server without it."""
        response = await self._client.get(url, params=query)
        return _body(response).get(field)

    async def _post(self, path: str, body: dict, seconds: float) -> dict[str, Any]:
        """The answer; an empty one when it takes longer than ``seconds`` to come."""
        patience = httpx.Timeout(seconds, connect=_ANSWER_S)
        try:
            response = await self._client.post(
                f"{self._root}{path}", json=body, timeout=patience
            )
        except httpx.TimeoutException:
            return {}
        return _body(response)


def _body(response: Any) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if response.is_success and isinstance(body, dict) else {}


def _taken(row: dict[str, Any]) -> tuple[str, ...] | None:
    """What a server lists as input of a model; None when it lists nothing."""
    about = row.get("architecture")
    told = about.get("input_modalities") if isinstance(about, dict) else None
    return tuple(k for k in TAKES if k in told) if isinstance(told, list) else None


def _only(rows: Any) -> bool:
    return isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict)


def _count(value: Any) -> int:
    return value if type(value) is int and value > 0 else 0


__all__ = [
    "LLAMACPP",
    "LMSTUDIO",
    "NAMES",
    "OLLAMA",
    "Served",
    "VLLM",
    "ask_server",
]
