"""Find the address below which a model service answers, from the one that was typed."""

from collections.abc import Callable
from contextlib import ExitStack

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.profiles.api_keys import NO_KEY, trial_key
from kohakuterrarium.llm.profiles.resolve import model_trial
from kohakuterrarium.studio.setup.connect import check
from kohakuterrarium.studio.setup.connect.request import Target
from kohakuterrarium.studio.setup.problems import problem
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

_ASK_SECONDS = 20
# Where the requests of a provider type go, below its base URL.
_PATHS = {"openai": "chat/completions", "codex": "responses"}


async def locate(
    target: Target, loading: Callable[[], None] = lambda: None
) -> tuple[Target, list[DiscoveredModel] | None]:
    """The place of ``target`` that answers, and its models; None when it lists none.

    ``loading`` is called while the server still reads its model.

    Raises:
        SetupProblem: Nothing answers there, it refuses the login, or it is no
            model service.
    """
    if target.backend is None:
        return target, await check.reach(target, loading)
    silent = None
    for place in (target, *target.elsewhere):
        with ExitStack() as trials:
            if place.key:
                trials.enter_context(trial_key(place.provider, place.key))
            trials.enter_context(model_trial("", place.backend))
            models = await check.reach(place, loading)
        if models is not None:
            return place, models
        if silent is None and await _takes_requests(place):
            silent = place
    if silent is None:
        raise problem(
            "address_wrong", "edit_address", "other_way", address=target.base_url
        )
    return silent, None


async def _takes_requests(place: Target) -> bool:
    """Whether a model service is there: it finds fault with an empty request."""
    path = _PATHS.get(place.backend.backend_type)
    if path is None:
        return True
    key = place.key or NO_KEY
    headers = {"Authorization": f"Bearer {key}"}
    try:
        async with async_client(timeout=_ASK_SECONDS, headers=headers) as client:
            response = await client.post(f"{place.base_url}/{path}", json={})
    except httpx.HTTPError:
        # The list was asked a moment before: the address itself is not at fault.
        return True
    said = response.text[:2000].lower()
    if response.status_code < 400 or "<html" in said:
        return False
    return response.status_code not in (404, 405) or "model" in said


__all__ = ["locate"]
