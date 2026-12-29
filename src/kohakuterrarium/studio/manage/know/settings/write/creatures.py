"""The creatures of the user: what is in their folders, and the Gems."""

from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.packages.installed.record import note_on_change
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.catalog.packages.scan import invalidate_scan_caches
from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    save_creature_file,
)
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.catalog import find_startable
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Changed,
    Writer,
    names_secret,
    only,
    said,
)

CONFIGS = ("config.yaml", "config.yml")
# Their values may hold a key without saying so.
_CLOSED = frozenset({"env", "headers"})

_CREATURE_TAKES = {
    "creature": "its name in kt_look at='catalog', or its folder",
    "model": "the model it starts with, as provider/name; null: the default model",
    "description": "one sentence for the lists",
    "config": "an object to change in its config.yaml; null takes a key out. "
    "settings/creatures/NAME of kt_look shows what is there",
}
_GEM_TAKES = {
    "gem": "its name",
    "name": "a new name",
    "purpose": "what the user wants it for, in their words",
    "model": "the model it uses, as provider/name; empty: the default model",
    "looks_after": "the full paths of the folders the user cares most about, all of them",
    "creature": "the creature it is made of",
    "look": "the id of its picture, one of KT or one the user made; asking for one that "
    "does not exist lists them all",
    "settings": "an object of its settings: rhythm (day, patrol, steady), slots (times "
    "such as 09:00), wakes_on (what wakes it on the phone of the user, such as {what: "
    "charging, between: ['18:00', '06:00']} or {what: tag, which: desk}), quiet_from, quiet_to, own_ideas (branch, in_place), browser (true, "
    "false), computer (a place of kt_look at='settings/computer-places') and more; "
    "settings/gems/NAME of kt_look shows all",
}


def _config_of(name: str, reach: Any) -> Path:
    """The config file of a creature the user may see."""
    found = find_startable(name, reach)
    if found.is_team:
        raise InvalidRequestError(f"{name!r} is a team; its file is in {found.ref}")
    folder = Path(resolve_any_path(found.ref)).expanduser().resolve()
    for file in CONFIGS:
        if (folder / file).is_file() and not reach.refuses(str(folder / file)):
            return folder / file
    raise NotFoundError(f"{folder} has no config.yaml")


def _is_closed(path: str) -> bool:
    steps = path.split(".")
    return bool(_CLOSED & set(steps)) or any(map(names_secret, steps))


def _flat(value: Any, path: str = "") -> dict[str, Any]:
    """Every value under ``path`` by its path; a list is one value."""
    if not isinstance(value, dict) or not value:
        return {path: value}
    flat: dict[str, Any] = {}
    for name, inner in value.items():
        flat |= _flat(inner, f"{path}.{name}" if path else str(name))
    return flat


def _holds_closed(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_is_closed(str(k)) or _holds_closed(v) for k, v in value.items())
    return isinstance(value, list) and any(map(_holds_closed, value))


def _told(path: str, value: Any) -> str:
    if value is None:
        return "not there"
    if _is_closed(path) or _holds_closed(value):
        return "set"
    return said(value)


def creature_lines(here: Any, name: str) -> list[str]:
    """What is in the config of one creature, a value a line; blocks."""
    config = _config_of(name, here.reach)
    values = _flat(load_creature_file(config))
    return [
        f"{name}: {config}. Its prompt is a file beside it, changed as a file.",
        *(f"- {path}: {_told(path, value)}" for path, value in values.items() if path),
    ]


def _at(config: Any, path: list[str]) -> Any:
    for step in path:
        config = config.get(step) if isinstance(config, dict) else None
    return config


def _put(config: Any, path: list[str], value: Any) -> None:
    """Put ``value`` at ``path``; None takes the key out, and what is empty then."""
    *above, last = path
    top = config
    for step in above:
        if not isinstance(config.get(step), dict):
            if value is None:
                return
            config[step] = {}
        config = config[step]
    if value is None:
        config.pop(last, None)
        if above and not config:
            _put(top, above, None)
    else:
        config[last] = value


def _patch(given: dict[str, Any]) -> dict[tuple[str, ...], Any]:
    """The values to change by their path; an object is changed inside."""

    def walk(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict) and value:
            for name, inner in value.items():
                walk(inner, (*path, str(name)))
        else:
            patch[path] = value

    patch: dict[tuple[str, ...], Any] = {}
    config = given.get("config") or {}
    if not isinstance(config, dict):
        raise InvalidRequestError("'config' is an object")
    if config:
        walk(config, ())
    if "model" in given:
        patch["controller", "llm"] = given["model"] or None
    if "description" in given:
        patch[("description",)] = given["description"]
    return patch


def _write_creature(here: Any, given: dict[str, Any]) -> list[Changed]:
    only(given, _CREATURE_TAKES)
    name = str(given.get("creature") or "").strip()
    if not name:
        raise InvalidRequestError("'creature' says which one")
    patch = _patch(given)
    if secret := [".".join(path) for path in patch if _is_closed(".".join(path))]:
        raise InvalidRequestError(
            f"{', '.join(secret)} may hold a key; the user writes it into the file"
        )
    file = _config_of(name, here.reach)
    if here.reach.protects(str(file)):
        raise InvalidRequestError(
            f"{name!r} is for everybody here: only the administrator changes it. A copy "
            "in a folder of the user is theirs to change."
        )
    config, changes = load_creature_file(file), []
    packaged = note_on_change(file)
    for path, value in patch.items():
        was = _at(config, list(path))
        if was == value:
            continue
        told, shown = ".".join(path), _holds_closed(was)
        inside: Any = _plain(was)
        for step in reversed(path):
            inside = {step: inside}
        back = None if shown else {"creature": name, "config": inside}
        notes = ["What was there held a key and is not told here."] if shown else []
        notes += [packaged] if packaged else []
        note = " ".join(notes)
        changes.append(
            Changed(f"{name} {told}", _told(told, was), _told(told, value), back, note)
        )
        _put(config, list(path), value)
    if changes:
        save_creature_file(file, config)
        invalidate_scan_caches()
    return changes


def _plain(value: Any) -> Any:
    """A value of a YAML file without the types that keep its comments."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    for kind in (bool, int, float, str):
        if isinstance(value, kind):
            return kind(value)
    return value


CREATURES = Writer(
    lambda here: _CREATURE_TAKES,
    _write_creature,
    "New sessions start it so; one that runs keeps what it started with.",
)


def _gem(here: Any, name: str) -> tuple[Any, Gem]:
    host = letters.house(here.service.engine, "gems")
    if host is None:
        raise NotFoundError("No Gems is set up")
    living = host.get(name)
    living.session.model.note()
    return host, living.gem


def gem_lines(here: Any, name: str) -> list[str]:
    """What the user has set for one Gem."""
    _, gem = _gem(here, name)
    about = [key for key in _GEM_TAKES if key not in ("gem", "settings")]
    return [
        f"{gem.name} (Gems)",
        *(f"- {key}: {said(getattr(gem, key))}" for key in about),
        *(f"- settings.{key}: {said(v)}" for key, v in gem.settings.to_dict().items()),
    ]


async def _write_gem(here: Any, given: dict[str, Any]) -> list[Changed]:
    only(given, _GEM_TAKES)
    which = str(given.get("gem") or "").strip()
    if not which:
        raise InvalidRequestError("'gem' says which one")
    values = {key: value for key, value in given.items() if key != "gem"}
    settings = values.get("settings") or {}
    if not isinstance(settings, dict):
        raise InvalidRequestError("'settings' is an object")
    default = GemSettings().to_dict()
    unset = {
        key: default[key]
        for key in settings
        if settings[key] is None and key in default
    }
    if settings:
        values["settings"] = {**settings, **unset}
    host, gem = _gem(here, which)
    before = _of_gem(gem)
    given = {key: "" if v is None else v for key, v in values.items()}
    await host.change(gem.id, given)
    after = _of_gem(gem)
    changes = []
    # A new name comes last: the ways back before it use it.
    for key in sorted(before, key=lambda key: key == "name"):
        if before[key] == after[key]:
            continue
        is_setting = key in default
        back = {"settings": {key: before[key]}} if is_setting else {key: before[key]}
        back["gem"] = gem.name
        changes.append(
            Changed(f"{gem.name} {key}", said(before[key]), said(after[key]), back)
        )
    return changes


def _of_gem(gem: Gem) -> dict[str, Any]:
    about = {
        key: getattr(gem, key) for key in _GEM_TAKES if key not in ("gem", "settings")
    }
    return {**about, **gem.settings.to_dict()}


GEMS = Writer(
    lambda here: _GEM_TAKES,
    _write_gem,
    "New times and quiet hours hold at once, the rest from the next time it wakes.",
)

__all__ = ["CREATURES", "GEMS", "creature_lines", "gem_lines"]
