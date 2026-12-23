"""The three visible checks: login read, service reached, model answered."""

import asyncio
from dataclasses import dataclass, replace


from kohakuterrarium.llm.discovery import (
    DiscoveredModel,
    ModelDiscoveryError,
    discover_models,
)
from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles.resolve import (
    find_preset,
    preset_for_model,
    provider_default,
)
from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.studio.setup import providers
from kohakuterrarium.studio.setup.connect.request import Target
from kohakuterrarium.studio.setup.memory import suggested_model
from kohakuterrarium.studio.setup.problems import SetupProblem, action, explain, problem
from kohakuterrarium.utils.deferred import deferred, deferred_module

httpx = deferred_module("httpx")

answers = deferred("kohakuterrarium.validate:answers")

SERVICE_SECONDS = 20
ANSWER_SECONDS = 20
PROGRAM_SECONDS = 60
LOADING_SECONDS = 180
SMALL_CONTEXT = 32_000

# Failures of the model list that say nothing about whether a model answers.
_LIST_ONLY = ("unknown", "service_down", "model_unavailable", "rate_limited")


@dataclass(frozen=True)
class Choice:
    """The model to try and the preset that runs it."""

    preset: LLMPreset
    new: bool = False

    @property
    def identifier(self) -> str:
        """The default model this choice becomes."""
        return f"{self.preset.provider}/{self.preset.name}"


async def reach(target: Target) -> list[DiscoveredModel]:
    """Read the model list of ``target``; empty when it offers none.

    Raises:
        SetupProblem: The service was not reached or refuses the login.
    """
    try:
        return await asyncio.wait_for(discover_models(target.provider), SERVICE_SECONDS)
    except (ModelDiscoveryError, asyncio.TimeoutError) as error:
        found = explain(
            error,
            provider=target.provider,
            base_url=target.base_url,
            secrets=(target.key,),
            signed_in=target.signed_in,
        )
        if found.id in _LIST_ONLY:
            return []
        raise SetupProblem(found) from error


def choose(
    target: Target, wanted: str, models: list[DiscoveredModel]
) -> Choice | list[str]:
    """The model to try, or the models the user has to choose from.

    Raises:
        SetupProblem: The server is there but has no model.
    """
    provider = target.provider
    listed = {model.id: model for model in models}
    if wanted:
        if wanted in listed:
            return Choice(*preset_for_model(provider, listed[wanted]))
        preset = find_preset(wanted, provider)
        if preset is not None:
            return Choice(preset)
        return Choice(*preset_for_model(provider, DiscoveredModel(wanted)))
    preset = find_preset(provider_default(provider), provider)
    if preset is not None:
        return Choice(preset)
    if len(models) == 1:
        return Choice(*preset_for_model(provider, models[0]))
    if models:
        return list(listed)
    raise _no_models(target)


async def answer(target: Target, choice: Choice) -> None:
    """Send one short request and return once the model says something.

    Raises:
        SetupProblem: No text came back.
    """
    seconds = wait_seconds(target)
    try:
        await answers(choice.identifier, timeout=seconds)
    except asyncio.CancelledError:
        raise
    except Exception as error:
        found = explain(
            error,
            provider=target.provider,
            base_url=target.base_url,
            model=choice.preset.model,
            secrets=(target.key,),
            seconds=seconds,
            signed_in=target.signed_in,
        )
        raise SetupProblem(found) from error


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
    """The context a loaded model has, from Ollama's or LM Studio's own API."""
    root = base_url.removesuffix("/v1")
    asked = (
        (f"{root}/api/ps", "models", "name", "context_length"),
        (f"{root}/api/v0/models", "data", "id", "loaded_context_length"),
    )
    async with httpx.AsyncClient(timeout=2) as client:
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
    return 0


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
    name = providers.info(target.provider).name
    return problem("no_models", *actions, provider=name)


__all__ = [
    "Choice",
    "SMALL_CONTEXT",
    "answer",
    "choose",
    "fitted",
    "reach",
    "wait_seconds",
]
