"""Find the address below which a model service answers, from the one that was typed."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import replace
from urllib.parse import urlsplit

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.profiles.api_keys import NO_KEY, trial_key
from kohakuterrarium.llm.profiles.resolve import model_trial
from kohakuterrarium.studio.setup.connect import check
from kohakuterrarium.studio.setup.connect.request import Target
from kohakuterrarium.studio.setup.problems import SetupProblem, problem
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

_ASK_SECONDS = 20
# Where the requests of a provider type go, below its base URL.
_PATHS = {"openai": "chat/completions", "codex": "responses"}
# What a server says to a request that came without TLS to its TLS port: nginx, and Go.
_WANTS_TLS = (
    "http request was sent to https port",
    "http request to an https server",
)


class _OnlyByHttps(Exception):
    """The service is there, and answers at ``base_url`` instead."""

    def __init__(self, base_url: str) -> None:
        super().__init__(base_url)
        self.base_url = base_url


async def locate(
    target: Target, loading: Callable[[], None] = lambda: None
) -> tuple[Target, list[DiscoveredModel] | None]:
    """The place of ``target`` that answers, and its models; None when it lists none.

    ``loading`` is called while the server still reads its model. An address with the
    wrong one of http and https is corrected; a key goes out without TLS only on this
    network.

    Raises:
        SetupProblem: Nothing answers there, it refuses the login, or it is no
            model service.
    """
    if target.backend is None:
        return target, await check.reach(target, loading)
    try:
        return await _look(target, loading)
    except _OnlyByHttps as moved:
        first, other = moved, _at(target, moved.base_url)
    except SetupProblem as failed:
        if not failed.problem.by_http or not is_near(target.base_url):
            raise
        if failed.problem.id != "no_https" and not await _speaks_http(target):
            raise
        first = failed
        other = replace(
            _at(target, _with("http", target.base_url)),
            elsewhere=tuple(
                _at(place, _with("http", place.base_url)) for place in target.elsewhere
            ),
        )
    # Behind the handlers, so that a failure here does not carry the first one along.
    try:
        return await _look(other, loading)
    except _OnlyByHttps:
        raise first from None


def _at(target: Target, base_url: str) -> Target:
    backend = replace(target.backend, base_url=base_url)
    return replace(target, base_url=base_url, backend=backend, elsewhere=())


def _with(scheme: str, base_url: str) -> str:
    return f"{scheme}://{base_url.partition('://')[2]}"


async def _look(
    target: Target, loading: Callable[[], None]
) -> tuple[Target, list[DiscoveredModel] | None]:
    silent = None
    failures = []
    places = (target, *target.elsewhere)
    for at, place in enumerate(places):
        with ExitStack() as trials:
            if place.key:
                trials.enter_context(trial_key(place.provider, place.key))
            trials.enter_context(model_trial("", place.backend))
            try:
                models = await check.reach(place, loading)
            except SetupProblem as failed:
                failures.append(failed)
                if _moves_on(places, at) or _is_apart(silent, place):
                    continue
                raise _of_all(failures) from failed
        if models is not None:
            return place, models
        if silent is None and await _takes_requests(place):
            silent = place
    if silent is None and failures:
        raise _of_all(failures)
    if silent is None:
        raise problem(
            "address_wrong", "edit_address", "other_way", address=target.base_url
        )
    return silent, None


async def _speaks_http(target: Target) -> bool:
    """Whether something answers without TLS at the address of ``target``."""
    try:
        async with async_client(timeout=_ASK_SECONDS) as client:
            response = await client.get(_with("http", target.base_url))
    except httpx.HTTPError:
        return False
    return not _wants_tls(response.text)


def _wants_tls(said: str) -> bool:
    said = said[:2000].lower()
    return any(mark in said for mark in _WANTS_TLS)


def _is_apart(place: Target | None, other: Target) -> bool:
    if place is None:
        return False
    return urlsplit(place.base_url).netloc != urlsplit(other.base_url).netloc


def _of_all(failures: list[SetupProblem]) -> SetupProblem:
    """What to tell when no site of a company takes the key: the one that did not answer
    may be the one that made it."""
    others = [one for one in failures if one.problem.id != "key_rejected"]
    if others or len(failures) == 1:
        return (others or failures)[0]
    return SetupProblem(replace(failures[0].problem, cause="cause_sites"))


def _moves_on(places: tuple[Target, ...], at: int) -> bool:
    """Whether a place after ``at`` is another site of the same company."""
    return any(_is_apart(places[at], place) for place in places[at + 1 :])


async def _takes_requests(place: Target) -> bool:
    """Whether a model service is there: it finds fault with an empty request.

    Raises:
        _OnlyByHttps: It is there by https, and the address says http.
    """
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
    if place.base_url.startswith("http:"):
        if _wants_tls(said):
            raise _OnlyByHttps(_with("https", place.base_url))
        moved = response.headers.get("location", "").removesuffix(f"/{path}")
        here = urlsplit(place.base_url).hostname
        if moved.startswith("https:") and urlsplit(moved).hostname == here:
            raise _OnlyByHttps(moved)
    if response.status_code < 400 or "<html" in said:
        return False
    return response.status_code not in (404, 405) or "model" in said


__all__ = ["locate"]
