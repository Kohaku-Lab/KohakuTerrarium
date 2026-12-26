"""The voice services that installed packages bring along."""

import importlib
from functools import lru_cache
from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.voice.service import VoiceService
from kohakuterrarium.packages.resolve import ensure_package_importable
from kohakuterrarium.packages.slots.slots import iter_package_voice_service_entries
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def package_services() -> dict[str, tuple[str, VoiceService]]:
    """The title and the service of each, by its name; one that cannot be used is left
    out. Requires blocking."""
    found: dict[str, tuple[str, VoiceService]] = {}
    for package, entry in iter_package_voice_service_entries():
        name = str(entry["name"])
        if name in found:
            logger.warning("Two packages bring the same voice service", name=name)
            continue
        try:
            service = load_service(package, entry)
        except ConfigError as exc:
            logger.warning("A voice service cannot be used", error=str(exc))
            continue
        found[name] = (str(entry.get("title") or name), service)
    return found


def load_service(package: str, entry: dict[str, Any]) -> VoiceService:
    """The service that ``entry`` names, one object for each class."""
    where = f"voice_services entry {entry['name']!r} in package {package!r}"
    module, class_name = entry.get("module"), entry.get("class")
    if not module or not class_name:
        raise ConfigError(f"{where} needs a 'module' and a 'class'")
    ensure_package_importable(package)
    try:
        kind = getattr(importlib.import_module(module), class_name)
    except (ImportError, AttributeError) as exc:
        raise ConfigError(f"{where} cannot be loaded: {exc}") from exc
    if not (isinstance(kind, type) and issubclass(kind, VoiceService)):
        raise ConfigError(f"{where} is not a VoiceService")
    try:
        return _made(kind)
    except Exception as exc:
        raise ConfigError(f"{where} cannot be made: {exc}") from exc


@lru_cache(maxsize=32)
def _made(kind: type[VoiceService]) -> VoiceService:
    # A package that was updated has another class.
    return kind()


__all__ = ["load_service", "package_services"]
