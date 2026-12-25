"""The recipe of a team as a file: who is in it, and changing that (requires blocking)."""

import copy
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_config_file
from kohakuterrarium.core.output_wiring import ROOT_TARGET
from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    save_creature_file,
)
from kohakuterrarium.studio.raising.record import TEAMS

NAMES = ("terrarium.yaml", "terrarium.yml")
ROOT = "root"
# What of an entry says how a member reaches the others.
TALK = ("channels", "output_wiring")
# What of an entry says how a member belongs to its team, and not what it is.
OF_THE_TEAM = frozenset(
    "channels parent privileged generation output_log output_log_size".split()
)


@dataclass(frozen=True)
class Member:
    """One of a team: its entry in the recipe, and the folder with its own config."""

    name: str
    entry: Mapping[str, Any]
    # None for one that is written in the recipe alone.
    folder: Path | None

    @property
    def about_itself(self) -> dict[str, Any]:
        """What the recipe says of it beside its place in the team."""
        return {k: v for k, v in self.entry.items() if k not in OF_THE_TEAM}


def recipe_file(folder: Path) -> Path:
    """The recipe in ``folder``, or where it would be."""
    return next((folder / one for one in NAMES if (folder / one).is_file()), None) or (
        folder / NAMES[0]
    )


def body_of(document: Any) -> dict[str, Any]:
    """The recipe in a parsed file; the ``terrarium:`` above it is optional."""
    inner = document.get("terrarium") if isinstance(document, dict) else None
    return inner if isinstance(inner, dict) else document


def read_recipe(file: Path) -> dict[str, Any]:
    """Raises :class:`ConfigError` for a file that is no recipe."""
    body = body_of(load_config_file(file))
    listed = body.get("creatures")
    if listed is not None and not isinstance(listed, list):
        raise ConfigError(f"{file}: `creatures` is a list")
    return body


def members_in(body: Mapping[str, Any], home: Path) -> list[Member]:
    """The members of a recipe that lies in ``home``, its root last."""
    entries = [one for one in body.get("creatures") or () if isinstance(one, dict)]
    if isinstance(root := body.get(ROOT), dict):
        entries.append({**root, "name": ROOT})
    return [
        Member(str(one["name"]), one, own_folder(_ref_in(one), home))
        for one in entries
        if one.get("name")
    ]


def _ref_in(entry: Mapping[str, Any]) -> str:
    return str(entry.get("base_config") or entry.get("config") or "").strip("\"'")


def own_folder(ref: str, home: Path) -> Path | None:
    """The folder of the creature that a recipe in ``home`` calls ``ref``."""
    if not ref:
        return None
    if ref.startswith("@"):
        try:
            return resolve_package_path(ref).resolve()
        except (FileNotFoundError, ValueError):
            return None
    above = (home, *home.parents) if ref.startswith("creatures/") else (home,)
    place = next((one for one in above if (one / "creatures").is_dir()), home)
    return Path(os.path.normpath(place / ref))


# ── changing it ──────────────────────────────────────────────────


def change(folder: Path, step: Callable[[dict[str, Any]], None]) -> None:
    """Have ``step`` change the recipe in ``folder``; its comments stay."""
    file = recipe_file(folder)
    document = load_creature_file(file)
    step(body_of(document))
    save_creature_file(file, document)


def new_recipe(folder: Path, name: str, description: str, first: dict) -> None:
    """Write the recipe of a team of one."""
    recipe: dict[str, Any] = {"name": name}
    if description:
        recipe["description"] = description
    recipe["creatures"] = [first]
    folder.mkdir(parents=True, exist_ok=True)
    save_creature_file(folder / NAMES[0], {"terrarium": recipe})


def entry_in(body: Mapping[str, Any], name: str) -> dict[str, Any] | None:
    if name == ROOT and isinstance(body.get(ROOT), dict):
        return body[ROOT]
    listed = (one for one in body.get("creatures") or () if isinstance(one, dict))
    return next((one for one in listed if one.get("name") == name), None)


def add_entry(
    body: dict[str, Any], entry: dict[str, Any], channels: Iterable[str]
) -> None:
    """Add a member that listens and writes in ``channels``.

    Who is in the team already joins a channel that is not there yet.
    """
    talks = list(dict.fromkeys(channels))
    present = [one for one in body.get("creatures") or () if isinstance(one, dict)]
    declared = body.get("channels")
    if not isinstance(declared, dict):
        declared = body["channels"] = {}
    own = {one.get("name") for one in present}
    for channel in talks:
        if channel in declared or channel in own:
            continue
        declared[channel] = {}
        for one in present:
            _join(one, channel)
    if not isinstance(body.get("creatures"), list):
        body["creatures"] = []
    entry = dict(entry)
    for channel in talks:
        _join(entry, channel)
    body["creatures"].append(entry)


def _join(entry: dict[str, Any], channel: str) -> None:
    if not isinstance(entry.get("channels"), dict):
        entry["channels"] = {}
    for key in ("listen", "can_send"):
        there = entry["channels"].get(key)
        there = [there] if isinstance(there, str) else list(there or ())
        if channel not in there:
            entry["channels"][key] = [*there, channel]


def drop_entry(body: dict[str, Any], name: str) -> None:
    """Take a member out, with all that the recipe says to it or about it."""
    gone = entry_in(body, name)
    if gone is None:
        raise InvalidRequestError(f"The team has no member {name!r}")
    above = gone.get("parent")
    if name == ROOT and gone is body.get(ROOT):
        del body[ROOT]
    else:
        body["creatures"].remove(gone)
    alone = _channels_of(gone)
    for one in _others(body):
        alone -= _channels_of(one)
        _without(one.get("channels"), name)
        if one.get("parent") == name:
            if above:
                one["parent"] = above
            else:
                del one["parent"]
        if isinstance(wired := one.get("output_wiring"), list):
            one["output_wiring"] = [to for to in wired if _target(to) != name]
            if not one["output_wiring"]:
                del one["output_wiring"]
    declared = body.get("channels")
    if not isinstance(declared, dict):
        return
    for channel in alone & declared.keys():
        del declared[channel]
    for said in declared.values():
        if isinstance(said, dict) and said.get("creator") == name:
            del said["creator"]
    if not declared:
        del body["channels"]


def follow(workspace: Path, old: Path, new: Path) -> None:
    """Have every recipe of the workspace use the creature in ``new`` that was in
    ``old``."""
    for folder in (workspace / TEAMS).glob("*"):
        try:
            body = read_recipe(recipe_file(folder))
        except (ConfigError, OSError, ValueError):
            continue
        uses = [one.name for one in members_in(body, folder) if one.folder == old]
        if not uses or old == new:
            continue
        ref = Path(os.path.relpath(new, folder)).as_posix()

        def step(body: dict[str, Any], uses: list = uses, ref: str = ref) -> None:
            for entry in filter(None, (entry_in(body, one) for one in uses)):
                entry["base_config"] = ref
                entry.pop("config", None)

        change(folder, step)


def rename_entry(body: dict[str, Any], old: str, new: str) -> None:
    """Give a member another name everywhere."""
    if (own := entry_in(body, old)) is None or old == ROOT:
        raise InvalidRequestError(f"The team has no member {old!r} to give a name")
    own["name"] = new
    for one in _others(body):
        if isinstance(lists := one.get("channels"), dict):
            for key in ("listen", "can_send"):
                if isinstance(there := lists.get(key), list):
                    lists[key] = [new if name == old else name for name in there]
        if one.get("parent") == old:
            one["parent"] = new
        for at, to in enumerate(one.get("output_wiring") or ()):
            if to == old:
                one["output_wiring"][at] = new
            elif isinstance(to, dict) and to.get("to") == old:
                to["to"] = new
    for said in (body.get("channels") or {}).values():
        if isinstance(said, dict) and said.get("creator") == old:
            said["creator"] = new


def put_back_entry(body: dict[str, Any], before: Mapping[str, Any]) -> None:
    """Make a member what its entry ``before`` said; its place in the team stays.

    One that has left comes back to the place it had, as far as that is still there.
    """
    name = before.get("name", ROOT)
    now = entry_in(body, name)
    entry = copy.deepcopy(dict(before))
    if now is not None:
        for key in [one for one in now if one not in OF_THE_TEAM]:
            del now[key]
        kept = {key: now.pop(key) for key in list(now)}
        now.update({k: v for k, v in entry.items() if k not in OF_THE_TEAM} | kept)
        return
    if "name" not in before:
        body[ROOT] = entry
        return
    declared = body.get("channels")
    there = {str(one.get("name")) for one in _others(body)}
    channels = {*there, *(declared if isinstance(declared, dict) else ()), name}
    if isinstance(lists := entry.get("channels"), dict):
        entry["channels"] = {
            key: [one for one in value or () if one in channels]
            for key, value in lists.items()
        }
    if entry.get("parent") not in there:
        entry.pop("parent", None)
    if not isinstance(body.get("creatures"), list):
        body["creatures"] = []
    body["creatures"].append(entry)


def talk_of(body: Mapping[str, Any]) -> dict[str, Any]:
    """How the members reach each other: the ``channels``, and what each of the ``members``
    has of ``TALK``."""
    return {
        "channels": body.get("channels") or {},
        "members": {
            str(one.get("name", ROOT)): {key: one[key] for key in TALK if one.get(key)}
            for one in _others(body)
        },
    }


def put_back_talk(body: dict[str, Any], before: Mapping[str, Any]) -> None:
    """Have the members talk as :func:`talk_of` told ``before``, as far as they are still
    there; one that joined later keeps what it has."""
    channels = copy.deepcopy(dict(before["channels"]))
    there = {str(one.get("name", ROOT)) for one in _others(body)}
    ways = there | channels.keys()
    for said in channels.values():
        if isinstance(said, dict) and said.get("creator") not in there:
            said.pop("creator", None)
    for entry in _others(body):
        name = str(entry.get("name", ROOT))
        if name not in before["members"]:
            kept = body.get("channels")
            kept = kept if isinstance(kept, dict) else {}
            own = _channels_of(entry) & kept.keys()
            channels |= {one: kept[one] for one in own - channels.keys()}
            continue
        was = copy.deepcopy(before["members"][name])
        if isinstance(lists := was.get("channels"), dict):
            was["channels"] = {
                key: [one for one in listed_channels(was, key) if one in ways]
                for key in lists
            }
        if isinstance(wired := was.get("output_wiring"), list):
            known = there | {ROOT_TARGET}
            was["output_wiring"] = [to for to in wired if _target(to) in known]
        for key in TALK:
            if was.get(key):
                entry[key] = was[key]
            else:
                entry.pop(key, None)
    if channels:
        body["channels"] = channels
    else:
        body.pop("channels", None)


def _others(body: Mapping[str, Any]) -> list[dict[str, Any]]:
    entries = [*(body.get("creatures") or ()), body.get(ROOT)]
    return [one for one in entries if isinstance(one, dict)]


def listed_channels(entry: Mapping[str, Any], key: str) -> list[str]:
    """The channels a member has under ``listen`` or ``can_send``."""
    lists = entry.get("channels")
    there = (lists.get(key) if isinstance(lists, dict) else None) or ()
    return [str(one) for one in ([there] if isinstance(there, str) else there)]


def _channels_of(entry: Mapping[str, Any]) -> set[str]:
    return {
        name for key in ("listen", "can_send") for name in listed_channels(entry, key)
    }


def _without(lists: Any, name: str) -> None:
    if not isinstance(lists, dict):
        return
    for key in ("listen", "can_send"):
        there = lists.get(key)
        if there == name:
            del lists[key]
        elif isinstance(there, list) and name in there:
            lists[key] = [one for one in there if one != name]


def _target(wire: Any) -> Any:
    return wire.get("to") if isinstance(wire, dict) else wire


__all__ = [
    "Member",
    "NAMES",
    "TALK",
    "add_entry",
    "body_of",
    "change",
    "drop_entry",
    "entry_in",
    "follow",
    "listed_channels",
    "members_in",
    "new_recipe",
    "own_folder",
    "put_back_entry",
    "put_back_talk",
    "read_recipe",
    "recipe_file",
    "rename_entry",
    "talk_of",
]
