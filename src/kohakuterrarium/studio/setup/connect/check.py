"""The three visible checks: login read, service reached, model answered."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from kohakuterrarium.llm.discovery.discovery import (
    DiscoveredModel,
    ModelDiscoveryError,
    discover_models,
)
from kohakuterrarium.llm.endpoint import is_local_endpoint, is_near
from kohakuterrarium.llm.openai.manners import CALLS_IN_TEXT, manners_of
from kohakuterrarium.llm.profiles.backends import is_builtin_backend
from kohakuterrarium.llm.profiles.resolve import (
    find_preset,
    first_model,
    known_models,
    preset_for_model,
)
from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.llm.recovery.errors import is_loading
from kohakuterrarium.llm.recovery.loading import Loading
from kohakuterrarium.llm.served import ask_server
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
    "refused",
    "no_access",
    "key_limited",
    "kept_out",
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
        cause = "cause_company" if is_company(target) else "cause"
        raise problem("no_list", *ways, cause=cause, provider=named(target))
    if len(models) == 1:
        return Choice(*preset_for_model(provider, models[0]))
    if models:
        return list(listed)
    raise _no_models(target)


async def answer(target: Target, choice: Choice) -> bool:
    """Send one short request and return once the model says something.

    At an address of the user's own the request brings a tool; the answer is
    whether the model takes tools there; else it writes its calls as text.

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
        traits = manners_of(target.base_url, choice.preset.model).traits
        return (tool and CALLS_IN_TEXT not in traits) or target.backend is None


def others(
    target: Target, choice: Choice, models: list[DiscoveredModel] | None
) -> list[str]:
    """What to choose from after ``choice`` failed: the models of the account, or those
    KT knows at the provider when the account does not list them."""
    tried = choice.preset
    if models is not None:
        return [model.id for model in models if model.id != tried.model]
    if target.backend is not None and not is_builtin_backend(target.backend):
        return []
    return [name for name in known_models(target.provider) if name != tried.name]


def without_any(
    target: Target, failed: SetupProblem, models: list[DiscoveredModel] | None
) -> SetupProblem:
    """``failed``, told as what it is for an account that has no model at all."""
    found = failed.problem
    if models != [] or found.id != "model_unavailable" or not target.fresh:
        return failed
    ways = (action("new_code", says="other_account"), "other_way")
    empty = problem("no_access", *ways, cause="cause_empty", provider=named(target))
    return SetupProblem(replace(empty.problem, said=found.said))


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
        signed_in=target.signed_in or target.fresh,
        fresh=target.fresh,
    )
    if not target.base_url:
        return found
    if "provider" in found.values:
        found = replace(found, values=found.values | {"provider": named(target)})
    if found.id in ("key_rejected", "key_limited") and target.key == NO_KEY:
        rest = (entry for entry in found.actions if entry["id"] != "edit_key")
        enter = action("edit_key", says="add_key")
        found = replace(found, id="key_needed", actions=(enter, *rest))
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
    known = providers.title_at(target.provider, target.base_url)
    known = known or providers.info(target.provider).name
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
    if not is_near(target.base_url):
        return choice, 0
    model = choice.preset.model
    served = await ask_server(target.base_url, model, target.key, load=True)
    if served is None or not choice.new:
        return choice, served.room if served else 0
    # What it has now is asked again with each turn, so the preset keeps what it can have.
    most = served.most or served.room
    preset = replace(
        choice.preset,
        max_context=most,
        context_window=most,
        max_output=min(choice.preset.max_output, max(1024, most // 4)),
    )
    return replace(choice, preset=preset), served.room


def is_company(target: Target) -> bool:
    """Whether KT knows whose service this is: its address needs no change."""
    return bool(
        providers.info(target.provider).key_page
        or providers.title_at(target.provider, target.base_url)
    )


def _no_models(target: Target) -> SetupProblem:
    actions: list = ["retry", "other_way"]
    if is_company(target):
        page = providers.info(target.provider).key_page
        if page:
            actions.insert(0, action("key_page", url=page))
        return problem(
            "no_models", *actions, cause="cause_account", provider=named(target)
        )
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
    "others",
    "reach",
    "wait_seconds",
    "without_any",
]
