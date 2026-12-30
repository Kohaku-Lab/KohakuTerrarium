"""Which picture model draws, and how many of the last pictures go along.

``picture_model``, ``last_pictures`` and the models of one's own lie in
``llm_profiles.yaml`` beside the default model. A worker machine without a choice of its
own uses that of its host.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.pictures.models import (
    CODEX,
    GEMINI,
    GROK,
    IMAGES,
    Abilities,
    abilities_of,
    format_of,
    host_of,
    name_of,
    own_formats,
    shipped_models,
)
from kohakuterrarium.llm.presets.store import (
    get_picture_settings,
    load_presets,
    model_settings,
    serialize_user_data,
)
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.backends import (
    is_subscription,
    load_backends,
    profile_update,
    set_remote_backend,
    write_yaml_locked,
)
from kohakuterrarium.llm.profiles.companies import info
from kohakuterrarium.llm.profiles.resolve import provider_available
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# ``last_pictures``: the creature decides itself, call by call.
CREATURE_DECIDES = -1
MOST_LAST = 16

_ORDER = ("codex", "grok-subscription", "openai", "gemini", "openrouter")


@dataclass(frozen=True)
class PictureChoice:
    """One picture model of one provider."""

    provider: str
    model: str
    form: str
    backend: LLMBackend
    own: bool = False

    @property
    def selector(self) -> str:
        return f"{self.provider}/{self.model}"

    @property
    def name(self) -> str:
        return name_of(self.model)

    @property
    def can(self) -> Abilities:
        return abilities_of(self.model, self.form, host_of(self.backend))

    @property
    def available(self) -> bool:
        return provider_available(self.provider)

    def to_dict(self) -> dict[str, Any]:
        """The model as a page lists it."""
        return {
            "selector": self.selector,
            "provider": self.provider,
            "provider_title": info(self.provider).name,
            "model": self.model,
            "name": self.name,
            "format": self.form,
            "own": self.own,
            "available": self.available,
            "references": self.can.references,
        }


# The formats a host told for models of its own, on a worker.
_told_formats: dict[tuple[str, str], str] = {}

HostPictures = Callable[[str, str], Awaitable[Mapping[str, Any]]]
_ask_host: HostPictures | None = None
_host_last: int = CREATURE_DECIDES


def list_pictures() -> list[PictureChoice]:
    """Every picture model there is: those of the providers, then those a user added."""
    backends = load_backends()
    own = get_picture_settings()["picture_models"]
    found = []
    for provider in sorted(backends, key=_place):
        backend = backends[provider]
        form, added = format_of(backend), own.get(provider, {})
        shipped, may = shipped_models(backend), own_formats(backend)
        asked = {model: how if how in may else form for model, how in added.items()}
        found += [
            PictureChoice(provider, model, asked.get(model, form), backend)
            for model in shipped
        ]
        if may:
            found += [
                PictureChoice(provider, model, how, backend, own=True)
                for model, how in asked.items()
                if model not in shipped
            ]
    return found


def _place(provider: str) -> tuple[int, str]:
    known = provider in _ORDER
    return (_ORDER.index(provider) if known else len(_ORDER), provider)


def usual(own_provider: str = "") -> str:
    """The model that draws when nobody chose one, ``""`` when no login or key is there.

    A sign-in comes before a key, which costs money by the picture, and among equals
    the provider of the creature's own model.
    """
    models = list_pictures()
    ready = {name for name in {m.provider for m in models} if provider_available(name)}
    usable = [one for one in models if one.provider in ready]
    usable.sort(
        key=lambda one: (
            one.own,
            not is_subscription(one.provider),
            one.provider != own_provider,
        )
    )
    return usable[0].selector if usable else ""


def resolve(selector: str, own_provider: str = "") -> PictureChoice:
    """The model that ``provider/model`` names, one KT does not know as well.

    A name without a provider is one of ``image_gen`` as it was: a Grok model, or one of
    the Codex login or of the creature's own Codex endpoint.
    """
    backends = load_backends()
    provider, sep, model = selector.strip().partition("/")
    if not sep:
        provider, model = _bare(provider, own_provider, backends)
    backend = backends.get(provider)
    if backend is None:
        raise ValueError(f"No provider is called {provider!r}")
    form = format_of(backend)
    if not form or not model:
        raise ValueError(f"{selector!r} is no picture model")
    own = get_picture_settings()["picture_models"].get(provider, {})
    asked = own.get(model) or _told_formats.get((provider, model))
    if asked in own_formats(backend):
        form = asked
    known = model in shipped_models(backend)
    return PictureChoice(provider, model, form, backend, own=model in own and not known)


def _bare(
    model: str, own_provider: str, backends: Mapping[str, LLMBackend]
) -> tuple[str, str]:
    if model.startswith("grok-"):
        return "grok-subscription", model
    mine = backends.get(own_provider)
    of_mine = mine is not None and format_of(mine) == CODEX
    return (own_provider if of_mine else "codex"), model


async def choice_for(selector: str, own_provider: str = "") -> PictureChoice:
    """The model to draw with: that of :func:`selector_for`, and without any login that
    of ChatGPT, which says what is missing."""
    name = await selector_for(selector, own_provider)
    return resolve(name or f"codex/{_first_of_codex()}", own_provider)


async def selector_for(selector: str, own_provider: str = "") -> str:
    """The model that draws now: ``selector`` when one is chosen, else the default, else
    the usual one; ``""`` without any login or key. On a worker the host is asked, which
    knows the address and the format of each model.
    """
    name = selector or get_picture_model()
    if _ask_host is not None:
        name = await _from_host(name, own_provider) or name
    return name or usual(own_provider)


def _first_of_codex() -> str:
    return shipped_models(load_backends()["codex"])[0]


# -- the settings --------------------------------------------------------


def get_picture_model() -> str:
    """The saved model for pictures, ``""`` for the usual one."""
    return get_picture_settings()["picture_model"]


def get_last_pictures() -> int:
    """How many of the last pictures go along by default, :data:`CREATURE_DECIDES` when
    the creature says it."""
    saved = get_picture_settings()["last_pictures"]
    if saved is None:
        return _host_last if _ask_host is not None else CREATURE_DECIDES
    return saved


def set_picture_model(selector: str) -> str:
    """Save the model for pictures; an empty one means the usual one."""
    name = resolve(selector).selector if selector else ""
    if name:
        login_consent.choose(name.partition("/")[0])
    _save(picture_model=name)
    return name


def set_last_pictures(count: int) -> int:
    """Save how many of the last pictures go along."""
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError("the number of pictures must be a whole number")
    if not CREATURE_DECIDES <= count <= MOST_LAST:
        raise ValueError(f"the number of pictures goes from 0 to {MOST_LAST}")
    _save(last_pictures=None if count == CREATURE_DECIDES else count)
    return count


def add_picture_model(provider: str, model: str, form: str = "") -> PictureChoice:
    """Add a model of one's own to a provider; ``form`` is how it is asked, empty for
    what is usual at that provider."""
    backend = load_backends().get(provider)
    model = model.strip().strip("/")
    if backend is None:
        raise ValueError(f"No provider is called {provider!r}")
    formats, usual_form = own_formats(backend), format_of(backend)
    if not formats:
        raise ValueError(f"No picture model can be added to {provider}")
    if not model:
        raise ValueError("The model needs its id")
    if form not in ("", *formats):
        raise ValueError(f"{provider} is asked as {', '.join(formats)}, not as {form}")
    form = form or usual_form
    as_shipped = model in shipped_models(backend) and form == usual_form
    _change_own(provider, model, None if as_shipped else form)
    return resolve(f"{provider}/{model}")


def remove_picture_model(provider: str, model: str) -> bool:
    """Take a model of one's own out of the list; whether it was there."""
    there = model in get_picture_settings()["picture_models"].get(provider, {})
    if there:
        _change_own(provider, model, None)
    return there


@profile_update()
def _change_own(provider: str, model: str, form: str | None) -> None:
    models = {p: dict(m) for p, m in _settings()["picture_models"].items()}
    mine = models.setdefault(provider, {})
    if form is None:
        mine.pop(model, None)
    else:
        mine[model] = form
    _write(picture_models={p: m for p, m in models.items() if m})


@profile_update()
def _save(**changes: Any) -> None:
    _write(**changes)


def _settings() -> dict[str, Any]:
    return model_settings()["pictures"]


def _write(**changes: Any) -> None:
    settings = model_settings()
    settings["pictures"] = {**settings["pictures"], **changes}
    write_yaml_locked(
        serialize_user_data(
            load_presets(include_remote=False),
            load_backends(include_remote=False),
            **settings,
        )
    )


# -- a worker and its host -----------------------------------------------


def told_to_worker(selector: str, own_provider: str) -> dict[str, Any]:
    """What a worker needs to draw with ``selector``, or with what the host has chosen."""
    told: dict[str, Any] = {"last_pictures": get_last_pictures()}
    name = selector or get_picture_model() or usual(own_provider)
    try:
        choice = resolve(name, own_provider) if name else None
    except ValueError:
        choice = None
    if choice is None:
        return told
    backend = choice.backend
    return told | {
        "selector": choice.selector,
        "format": choice.form,
        "backend": {**backend.to_dict(), "name": backend.name},
    }


def follow_host(ask: HostPictures | None) -> None:
    """On a worker: ``ask`` gets the host's choice, with the login or key it needs."""
    global _ask_host, _host_last
    _ask_host, _host_last = ask, CREATURE_DECIDES


async def _from_host(selector: str, own_provider: str) -> str:
    """The choice of the host, which can be used here after that; ``""`` without one."""
    try:
        told = await _ask_host(selector, own_provider)
    except Exception as exc:
        logger.warning("the host's model for pictures not read", error=str(exc))
        return ""
    return take_from_host(told)


def take_from_host(told: Mapping[str, Any]) -> str:
    """Know what :func:`told_to_worker` said; answers the model it chose."""
    global _host_last
    _host_last = int(told.get("last_pictures", CREATURE_DECIDES))
    selector = str(told.get("selector") or "")
    if not selector:
        return ""
    provider, _, model = selector.partition("/")
    record = dict(told["backend"])
    set_remote_backend(LLMBackend.from_dict(str(record.pop("name")), record))
    _told_formats[(provider, model)] = str(told.get("format") or "")
    return selector


__all__ = [
    "CODEX",
    "CREATURE_DECIDES",
    "GEMINI",
    "GROK",
    "IMAGES",
    "MOST_LAST",
    "PictureChoice",
    "add_picture_model",
    "choice_for",
    "follow_host",
    "get_last_pictures",
    "get_picture_model",
    "list_pictures",
    "remove_picture_model",
    "resolve",
    "selector_for",
    "set_last_pictures",
    "set_picture_model",
    "take_from_host",
    "told_to_worker",
    "usual",
]
