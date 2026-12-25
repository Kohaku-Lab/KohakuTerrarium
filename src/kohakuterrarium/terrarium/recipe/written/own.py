"""The configs that the creatures of a graph build on, as a recipe reads them."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.core.config.files import CONFIG_NAMES
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.packages.resolve import package_ref, resolve_package_path
from kohakuterrarium.terrarium.graph.manifest import GraphManifest, ManifestCreature
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_ANY_PROMPT = "What the member says itself."


@dataclass(frozen=True)
class OwnConfig:
    """What a recipe member gets from its ``base_config`` alone.

    An empty ``ref`` is a member without one, ``config`` then holds the defaults.
    """

    ref: str
    config: AgentConfig
    # The part of its prompt that stands before a ``system_prompt`` of the member.
    kept_prompt: str = ""


def own_configs(
    manifest: GraphManifest, folder: Path, within: Path | None = None
) -> dict[str, OwnConfig]:
    """The own config of each creature, by id, for a recipe that lies in ``folder``.

    What lies in ``within``, a workspace that is moved as a whole, is named from
    ``folder``. Reads the files of the configs (requires blocking).
    """
    folder = folder.resolve()
    around = within.resolve() if within is not None else folder
    return {
        item.creature_id: _own_config(item, folder, around)
        for item in manifest.creatures
    }


def _own_config(item: ManifestCreature, folder: Path, around: Path) -> OwnConfig:
    for place in _places(item):
        ref = _ref(place, folder, around)
        entry = {"name": item.name, "base_config": ref}
        try:
            config = build_agent_config(entry, folder)
            more = build_agent_config({**entry, "system_prompt": _ANY_PROMPT}, folder)
        except Exception as exc:
            logger.warning(
                "config of a creature not read", creature=item.name, error=str(exc)
            )
            continue
        kept = more.system_prompt.removesuffix(_ANY_PROMPT).removesuffix("\n\n")
        return OwnConfig(ref, config, kept)
    return OwnConfig("", build_agent_config({"name": item.name}, folder))


def _places(item: ManifestCreature) -> Iterator[Path]:
    """The folders that may hold the config ``item`` was built from, the best first."""
    ref, read_from = item.config_ref, item.config_snapshot.get("agent_path")
    named = []
    if ref and ref.startswith("@"):
        try:
            named.append(resolve_package_path(ref))
        except (FileNotFoundError, ValueError):
            pass
    elif ref:
        path = Path(ref).expanduser()
        above = Path(read_from or ".")
        # A recipe may name ``creatures/x`` of the project it lies in.
        up = above.parents if ref.startswith("creatures/") else ()
        named += [folder / path for folder in (above, *up)]
    if read_from:
        named.append(Path(read_from))
    for path in named:
        folder = path.parent if path.name in CONFIG_NAMES else path
        if any((folder / name).is_file() for name in CONFIG_NAMES):
            yield folder.resolve()


def _ref(place: Path, folder: Path, around: Path) -> str:
    """How a recipe in ``folder`` names the config in ``place``."""
    if place != folder and place.is_relative_to(folder):
        return f"./{place.relative_to(folder).as_posix()}"
    if place != folder and place.is_relative_to(around):
        return Path(os.path.relpath(place, folder)).as_posix()
    ref = package_ref(place)
    # ``@/`` is the project KT runs in, which another place does not know.
    return place.as_posix() if ref is None or ref.startswith("@/") else ref


__all__ = ["OwnConfig", "own_configs"]
