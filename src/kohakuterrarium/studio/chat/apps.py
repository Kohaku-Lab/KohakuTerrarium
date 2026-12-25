"""The chat apps that installed packages bring along."""

import importlib
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.chat_app.base import ChatApp, ChatRefused
from kohakuterrarium.packages.resolve import ensure_package_importable
from kohakuterrarium.packages.slots.slots import iter_package_chat_app_entries
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def chat_apps() -> list[dict[str, Any]]:
    """Every app that can be chosen: ``name``, ``title``, ``package``, ``steps``,
    ``steps_i18n``, ``errors_i18n``, ``token_parts``, and ``catches_up``: whether what
    is written while KT is off still arrives."""
    rows = []
    for name, (package, entry) in sorted(_entries().items()):
        try:
            app = _load(package, entry)
        except ConfigError as exc:
            logger.warning("A chat app cannot be used", error=str(exc))
            continue
        rows.append(
            {
                "name": name,
                "title": app_title(entry),
                "package": package,
                "steps": list(app.steps),
                "token_parts": list(app.token_parts),
                "catches_up": app.confirms or app.history is not ChatApp.history,
                "steps_i18n": {
                    lang: list(said) for lang, said in app.steps_i18n.items()
                },
                "errors_i18n": {
                    lang: dict(said) for lang, said in app.errors_i18n.items()
                },
            }
        )
    return rows


def app_title(entry: dict[str, Any]) -> str:
    return str(entry.get("title") or str(entry["name"]).title())


def title_of(name: str) -> str:
    """How people call the app ``name`` (requires blocking)."""
    _package, entry = _entries().get(name) or ("", {"name": name})
    return app_title(entry)


def chat_app_class(name: str) -> type[ChatApp]:
    """The class of the app ``name`` (requires blocking)."""
    found = _entries().get(name)
    if found is None:
        raise ChatRefused(
            f"No installed package brings the chat app {name!r}.",
            "Install one that does, for Discord: kt install @kt-biome",
            key="app_missing",
            values={"app": name},
        )
    return _load(*found)


def _entries() -> dict[str, tuple[str, dict[str, Any]]]:
    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for package, entry in iter_package_chat_app_entries():
        name = entry["name"]
        if name in found:
            raise ConfigError(
                f"The chat app {name!r} is declared by the packages "
                f"{found[name][0]} and {package}. Uninstall one of them"
            )
        found[name] = (package, entry)
    return found


def _load(package: str, entry: dict[str, Any]) -> type[ChatApp]:
    where = f"chat_apps entry {entry['name']!r} in package {package!r}"
    module, class_name = entry.get("module"), entry.get("class")
    if not module or not class_name:
        raise ConfigError(f"{where} needs a 'module' and a 'class'")
    ensure_package_importable(package)
    try:
        found = getattr(importlib.import_module(module), class_name)
    except (ImportError, AttributeError) as exc:
        raise ConfigError(f"{where} cannot be loaded: {exc}") from exc
    if not (isinstance(found, type) and issubclass(found, ChatApp)):
        raise ConfigError(f"{where} is not a ChatApp")
    return found


__all__ = ["app_title", "chat_app_class", "chat_apps", "title_of"]
