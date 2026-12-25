"""The three visible checks: login read, service reached, model answered."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from kohakuterrarium.llm.discovery import (
    DiscoveredModel,
    ModelDiscoveryError,
    discover_models,
)
from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles.resolve import (
    find_preset,
    first_model,
    preset_for_model,
)
from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.llm.recovery.errors import is_loading
from kohakuterrarium.llm.recovery.loading import Loading
from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.studio.setup.connect.address import NO_KEY
from kohakuterrarium.studio.setup.connect.request import Target
from kohakuterrarium.studio.setup.memory import suggested_model
from kohakuterrarium.studio.setup.problems import (
    Problem,
    SetupProblem,
    action,
    cannot_call_tools,
    causes,
    explain,
    problem,
)
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

answers = deferred("kohakuterrarium.validate:answers")

SERVICE_SECONDS = 20
ANSWER_SECONDS = 20
PROGRAM_SECONDS = 60
LOADING_SECONDS = 180
SMALL_CONTEXT = 32_000

# Failures of the model list that say nothing about whether a model answers.
_TYPE_MODEL = action("choose_model", says="type_model")
_LIST_ONLY = (
    "unknown",
    "service_down",
    "model_unavailable",
    "rate_limited",
    "limit_used",
)


@dataclass(frozen=True)
class Choice:
    """The model to try and the preset that runs it."""

    preset: LLMPreset
    new: bool = False

    @property
    def identifier(self) -> str:
        """The default model this choice becomes."""
        return f"{self.preset.provider}/{self.preset.name}"


async def reach(
    target: Target, loading: Callable[[], None] = lambda: None
) -> list[DiscoveredModel] | None:
    """Read the model list of ``target``; None when it has no such list.

    ``loading`` is called while the server still reads its model.

    Raises:
        SetupProblem: The service was not reached or refuses the login.
    """
    waits = Loading()
    while True:
        try:
            return await asyncio.wait_for(
                discover_models(target.provider), SERVICE_SECONDS
            )
        except (ModelDiscoveryError, asyncio.TimeoutError) as error:
            if late := next(filter(is_loading, causes(error)), None):
                loading()
                if await waits.wait(late):
                    continue
            found = _explained(target, error)
            if found.id in _LIST_ONLY:
                return None
            raise SetupProblem(found) from error


def choose(
    target: Target, wanted: str, models: list[DiscoveredModel] | None
) -> Choice | list[str]:
    """The model to try, or the models the user has to choose from.

    Raises:
        SetupProblem: The server is there but has no model, or does not list them.
    """
    provider = target.provider
    listed = {model.id: model for model in models or ()}
    if wanted:
        if wanted in listed:
            return Choice(*preset_for_model(provider, listed[wanted]))
        preset = find_preset(wanted, provider)
        if preset is not None:
            return Choice(preset)
        return Choice(*preset_for_model(provider, DiscoveredModel(wanted)))
    preset = find_preset(first_model(provider, listed), provider)
    if preset is not None:
        return Choice(preset)
    if models is None:
        ways = (_TYPE_MODEL, *_own_address(target), "other_way")
        raise problem("no_list", *ways, provider=named(target))
    if len(models) == 1:
        return Choice(*preset_for_model(provider, models[0]))
    if models:
        return list(listed)
    raise _no_models(target)


async def answer(target: Target, choice: Choice) -> bool:
    """Send one short request and return once the model says something.

    At an address of the user's own the request brings a tool; the answer is
    whether the model may have tools there.

    Raises:
        SetupProblem: No text came back.
    """
    seconds = wait_seconds(target)
    tool = target.backend is not None
    while True:
        try:
            await answers(choice.identifier, timeout=seconds, tool=tool)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            if tool and cannot_call_tools(error):
                tool = False
                continue
            model = choice.preset.model
            raise SetupProblem(_explained(target, error, model, seconds)) from error
        return tool or target.backend is None


def _explained(
    target: Target, error: BaseException, model: str = "", seconds: int = 20
) -> Problem:
    """The problem behind ``error``; one with an own address can be changed."""
    found = explain(
        error,
        provider=target.provider,
        base_url=target.base_url,
        model=model,
        secrets=(target.key,),
        seconds=seconds,
        signed_in=target.signed_in,
    )
    if not target.base_url:
        return found
    if "provider" in found.values:
        found = replace(found, values=found.values | {"provider": named(target)})
    if found.id == "key_rejected" and target.key == NO_KEY:
        enter = action("edit_key", says="add_key")
        found = replace(found, id="key_needed", actions=(enter, *found.actions[1:]))
    known = [entry["id"] for entry in found.actions]
    if "edit_address" in known:
        return found
    before = known.index("other_way") if "other_way" in known else len(known)
    change = action("edit_address")
    actions = (*found.actions[:before], change, *found.actions[before:])
    return replace(found, actions=actions)


def _own_address(target: Target) -> tuple[str, ...]:
    return ("edit_address",) if target.base_url else ()


def named(target: Target) -> str:
    """The name of a known provider, else the host of its address."""
    known = providers.info(target.provider).name
    if known != target.provider or not target.base_url:
        return known
    return urlsplit(target.base_url).netloc


def wait_seconds(target: Target) -> int:
    """How long a model may take to answer.

    One on this network may have to load first; a program has to start.
    """
    if is_local_endpoint(target.base_url):
        return LOADING_SECONDS
    return PROGRAM_SECONDS if target.starts_program else ANSWER_SECONDS


async def fitted(target: Target, choice: Choice) -> tuple[Choice, int]:
    """``choice`` with the room its local server really gives it, and that room."""
    if not is_local_endpoint(target.base_url):
        return choice, 0
    room = await _loaded_context(target.base_url, choice.preset.model)
    if not room or not choice.new:
        return choice, room
    preset = replace(
        choice.preset,
        max_context=room,
        context_window=room,
        max_output=min(choice.preset.max_output, max(1024, room // 4)),
    )
    return replace(choice, preset=preset), room


async def _loaded_context(base_url: str, model: str) -> int:
    """The context a loaded model has, from the own API of its local server."""
    root = base_url.removesuffix("/v1")
    asked = (
        (f"{root}/api/ps", "models", "name", "context_length"),
        (f"{root}/api/v0/models", "data", "id", "loaded_context_length"),
    )
    async with async_client(timeout=2) as client:
        for url, rows, name, size in asked:
            try:
                response = await client.get(url)
                found = [
                    row.get(size)
                    for row in response.json()[rows]
                    if row.get(name) in (model, f"{model}:latest")
                ]
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                continue
            if found and isinstance(found[0], int):
                return found[0]
        # llama.cpp runs one model and tells its room among the settings.
        try:
            props = (await client.get(f"{root}/props")).json()
            room = props["default_generation_settings"]["n_ctx"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return 0
    return room if isinstance(room, int) else 0


def _no_models(target: Target) -> SetupProblem:
    actions: list = ["retry", "other_way"]
    if target.provider == "ollama":
        model, memory = suggested_model()
        pull = action(
            "pull_model",
            command=f"ollama pull {model}",
            values={"memory": memory},
        )
        actions.insert(0, pull)
    return problem("no_models", *actions, provider=named(target))


__all__ = [
    "Choice",
    "SMALL_CONTEXT",
    "answer",
    "choose",
    "fitted",
    "named",
    "reach",
    "wait_seconds",
]
