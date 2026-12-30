"""The picture models as Settings show them, and choosing the one for every creature."""

from typing import Any

from kohakuterrarium.llm.pictures import choice
from kohakuterrarium.llm.profiles.backends import (
    check_profiles_readable,
    load_backends,
)
from kohakuterrarium.llm.profiles.companies import info
from kohakuterrarium.llm.pictures.models import format_of, own_formats
from kohakuterrarium.studio.identity.module_defaults import drop_default

_TOOL = ("tool", "image_gen")


def settings_payload() -> dict[str, Any]:
    """The default and what there is to choose. Requires blocking.

    ``usual`` draws while no model is chosen; ``last_pictures`` is -1 when each creature
    decides; ``providers`` are those a model can be added to, with the ``formats`` it can
    be asked in.
    """
    backends = load_backends()
    return {
        "model": choice.get_picture_model(),
        "usual": choice.usual(),
        "last_pictures": choice.get_last_pictures(),
        "models": [one.to_dict() for one in choice.list_pictures()],
        "providers": [
            {
                "name": name,
                "title": info(name).name,
                "format": format_of(backend),
                "formats": list(own_formats(backend)),
                "available": choice.provider_available(name),
            }
            for name, backend in sorted(backends.items())
            if own_formats(backend)
        ],
    }


def change_settings(changes: dict[str, Any]) -> dict[str, Any]:
    """Save ``model`` and ``last_pictures``, as far as they are given."""
    check_profiles_readable()
    if "model" in changes:
        choice.set_picture_model(str(changes["model"] or "").strip())
        drop_default(*_TOOL, "model")
    if "last_pictures" in changes:
        last = changes["last_pictures"]
        choice.set_last_pictures(choice.CREATURE_DECIDES if last is None else last)
    return settings_payload()


def add_model(provider: str, model: str, form: str = "") -> dict[str, Any]:
    """Add a model of one's own; answers its row in the list."""
    check_profiles_readable()
    return choice.add_picture_model(provider, model, form).to_dict()


def remove_model(provider: str, model: str) -> bool:
    """Take a model of one's own out, and out of the default as well."""
    if choice.get_picture_model() == f"{provider}/{model}":
        choice.set_picture_model("")
    return choice.remove_picture_model(provider, model)


__all__ = ["add_model", "change_settings", "remove_model", "settings_payload"]
