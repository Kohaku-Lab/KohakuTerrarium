"""Speech in Settings: the models that hear, the one that is chosen, fetching one for this
computer, and the words of a user."""

import asyncio
from typing import Any

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import check_profiles_readable, load_backends
from kohakuterrarium.llm.profiles.companies import info
from kohakuterrarium.llm.profiles.resolve import provider_available, save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.voice import choice
from kohakuterrarium.llm.voice.local.catalog import MODELS
from kohakuterrarium.llm.voice.local.place import FETCHING, PLACE
from kohakuterrarium.llm.voice.local.process import EARS
from kohakuterrarium.llm.voice.models import OFFERED, takes_sound
from kohakuterrarium.llm.voice.service import Caller
from kohakuterrarium.llm.voice.words import MOST, tidy
from kohakuterrarium.studio.identity.ui_prefs import load_prefs, save_prefs
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

WORDS = "kt.voice.words"
_fetches: set[asyncio.Task] = set()


def settings_payload(user_id: int | None = None) -> dict[str, Any]:
    """The default and what there is to choose. Requires blocking.

    ``usual`` hears while no model is chosen. ``local`` are the models for this
    computer, empty where none runs; ``offered`` are services that need only a key.
    """
    models = choice.list_models(Caller(user_id))
    backends = load_backends()
    return {
        "model": choice.get_voice_model(),
        "usual": choice.usual(models),
        "words": words_of(user_id),
        "models": [one.to_dict() for one in models],
        "local": local_models(),
        "offered": [
            {"name": one.name, "title": one.title, "key_page": one.key_page}
            for one in OFFERED.values()
            if not provider_available(one.name)
        ],
        "providers": [
            {
                "name": name,
                "title": info(name).name,
                "available": provider_available(name),
            }
            for name, backend in sorted(backends.items())
            if takes_sound(backend)
        ],
    }


def local_models() -> list[dict[str, Any]]:
    """The models for this computer with what there is of each. Requires blocking."""
    if not PLACE.runs_here:
        return []
    states = [PLACE.state(model) for model in MODELS]
    return [
        {
            "id": one.model.id,
            "selector": f"{choice.HERE}/{one.model.id}",
            "name": one.model.name,
            "maker": one.model.maker,
            "page": one.model.page,
            "licence": one.model.licence,
            "size": one.model.size,
            "memory": one.model.memory,
            "languages": list(one.model.languages),
            "status": one.status,
            "done": one.done,
            "fault": one.fault,
        }
        for one in states
    ]


def change_model(selector: str) -> None:
    """Choose the model for speech; an empty one means the usual one."""
    check_profiles_readable()
    choice.set_voice_model(selector.strip())


def add_model(provider: str, model: str) -> dict[str, Any]:
    """Add a model of one's own; answers its row in the list."""
    check_profiles_readable()
    return choice.add_model(provider, model).to_dict()


def remove_model(provider: str, model: str) -> bool:
    """Take a model of one's own out, and out of the choice as well."""
    if choice.get_voice_model() == f"{provider}/{model}":
        choice.set_voice_model("")
    return choice.remove_model(provider, model)


def add_service(name: str, key: str) -> None:
    """Keep the key of an offered service, which becomes a provider like any other."""
    offered = OFFERED.get(name)
    if offered is None:
        raise ValueError(f"No service is called {name!r}")
    if not key.strip():
        raise ValueError("The key is empty")
    check_profiles_readable()
    if name not in load_backends():
        save_backend(
            LLMBackend(
                name=offered.name,
                backend_type="openai",
                base_url=offered.base_url,
                api_key_env=offered.key_env,
            )
        )
    save_api_key(name, key.strip())


# -- models for this computer ----------------------------------------------


async def fetch(name: str) -> None:
    """Begin to fetch a model for this computer; :func:`local_models` tells how far it is."""
    model = next((one for one in MODELS if one.id == name), None)
    if model is None:
        raise ValueError(f"There is no model {name!r} for this computer")
    if PLACE.state(model).status == FETCHING:
        return
    task = asyncio.create_task(PLACE.fetch(name))
    _fetches.add(task)
    task.add_done_callback(_fetched)
    # Its first look at the disk comes before the answer.
    await asyncio.sleep(0)


def _fetched(task: asyncio.Task) -> None:
    _fetches.discard(task)
    if not task.cancelled() and (fault := task.exception()) is not None:
        logger.warning("a model for speech was not fetched", error=str(fault))


def stop_fetching(name: str) -> None:
    """Break the download off; the next one goes on where it ended."""
    PLACE.stop(name)


def delete(name: str) -> None:
    """Delete a model from this computer. Requires blocking."""
    EARS.end()
    PLACE.remove(name)
    if choice.get_voice_model() == f"{choice.HERE}/{name}":
        choice.set_voice_model("")


# -- the words of a user ---------------------------------------------------


def words_of(user_id: int | None = None) -> list[str]:
    """The names a user wrote down for what they say."""
    kept = load_prefs(user_id).get(WORDS)
    return list(tidy(kept)) if isinstance(kept, list) else []


def change_words(words: list[str], user_id: int | None = None) -> list[str]:
    """Keep the user's own words; answers them as they are kept."""
    kept = list(tidy(words, MOST))
    save_prefs({WORDS: kept or None}, user_id=user_id)
    return kept


__all__ = [
    "WORDS",
    "add_model",
    "add_service",
    "change_model",
    "change_words",
    "delete",
    "fetch",
    "local_models",
    "remove_model",
    "settings_payload",
    "stop_fetching",
    "words_of",
]
