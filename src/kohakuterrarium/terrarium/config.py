"""
Terrarium configuration loading.

Loads multi-agent terrarium config from YAML, resolving creature
config paths relative to the terrarium config directory.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.core.config.attention import channel_block
from kohakuterrarium.core.config.load import expanded, parsed
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.terrarium.recipe.lineage import generations_of
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.limits import require_open
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.config_values import (
    A_MAPPING,
    A_NAME,
    is_name,
    told_with,
    wrong_kind,
    wrong_list,
)

recipe_notes = deferred("kohakuterrarium.core.config.check.recipe:recipe_notes")

logger = get_logger(__name__)

# What the recipe itself reads of a creature entry.
_MEMBER_KEYS = (
    *("name", "channels", "output_log", "output_log_size"),
    *("privileged", "parent", "generation"),
)
_MEMBER = "{name: reviewer, base_config: ./creatures/reviewer}"


@dataclass
class ChannelConfig:
    """Configuration for a single terrarium channel."""

    name: str
    channel_type: str = "queue"  # "queue" or "broadcast"
    description: str = ""
    # The creature of the recipe it belongs to; empty leaves it to privileged ones.
    creator: str = ""
    # Only the creator's line and privileged creatures add members to it.
    closed: bool = False
    # When its messages are read (core/config/attention.py); None as KT has it.
    attention: dict[str, Any] | None = None


@dataclass
class CreatureConfig:
    """Configuration for a creature in a terrarium.

    Uses the same agent config format as standalone creatures.
    The terrarium adds channel wiring as metadata on top.
    """

    name: str
    config_data: dict  # Full agent config dict (supports base_config inheritance)
    base_dir: Path  # Directory for resolving relative paths
    listen_channels: list[str] = field(default_factory=list)
    send_channels: list[str] = field(default_factory=list)
    output_log: bool = False
    output_log_size: int = 100
    is_privileged: bool = False
    # The creature of the recipe that it belongs to, as if that one had spawned it.
    parent: str = ""
    # Its place in the line of creators; None counts it from ``parent``.
    generation: int | None = None
    place: str = ""  # The file and entry it was read from, for messages


@dataclass
class RootConfig:
    """Optional root agent configuration.

    The root agent sits OUTSIDE the terrarium and manages it via
    terrarium tools. This is an inline agent config that supports
    base_config inheritance - the user can point to creatures/root
    and override I/O, model, etc.
    """

    config_data: dict  # Raw agent config dict (supports base_config inheritance)
    base_dir: Path  # Directory for resolving relative paths
    output_log: bool = False
    output_log_size: int = 100
    place: str = ""  # The file and entry it was read from, for messages


@dataclass
class TerrariumConfig:
    """Top-level terrarium configuration."""

    name: str
    creatures: list[CreatureConfig]
    channels: list[ChannelConfig]
    root: RootConfig | None = None
    # How many creatures the author plans for; more may join. 0 means none planned.
    max_creatures: int = 0
    # A sentence for each part of the recipe that has no effect.
    notes: list[str] = field(default_factory=list)
    place: str = ""  # The file it was read from, for messages


def is_recipe(path: str | Path) -> bool:
    """Whether ``path`` is the file or the folder of a terrarium recipe."""
    path = Path(path)
    names = ("terrarium.yaml", "terrarium.yml", "recipe.yaml")
    if any((path / name).exists() for name in names):
        return True
    if not path.is_file() or path.suffix.lower() not in (".yaml", ".yml"):
        return False
    try:
        text = read_all(path, encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    return "creatures:" in text and ("channels:" in text or "root:" in text)


def find_terrarium_config(path: Path) -> Path:
    """
    Resolve the terrarium config file path.

    If *path* is a file, return it directly.
    If it is a directory, look for ``terrarium.yaml`` or ``terrarium.yml``.

    Raises:
        FileNotFoundError: If no config file can be located.
    """
    if path.is_file():
        return path

    for name in ("terrarium.yaml", "terrarium.yml"):
        candidate = path / name
        if candidate.exists():
            return candidate

    raise FileNotFoundError(
        f"No terrarium config found at {path} "
        "(expected terrarium.yaml or terrarium.yml)"
    )


def _flag(value: Any) -> Any:
    """``value``, where the text of a filled in variable says true or false."""
    if isinstance(value, str):
        return {"true": True, "false": False, "": False}.get(value.lower(), value)
    return value


def _whole(key: str, value: Any, default: int) -> int:
    """The whole number under ``key``; an empty key is ``default``."""
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        wrong = wrong_kind(key, value, "a whole number", f"{key}: {default}")
        raise ConfigError(wrong) from None


def _channel_names(key: str, value: Any) -> list[str]:
    """The channels a creature listens or sends to."""
    if value is None:
        return []
    if not isinstance(value, (list, str, dict)) or not all(map(is_name, value)):
        example = f"{key}: [tasks]"
        wanted = "a list of channel names"
        raise ConfigError(wrong_list(f"channels.{key}", value, wanted, example, A_NAME))
    return list(value)


def _creature_name(key: str, value: Any) -> str:
    """The creature of the recipe that ``key`` names; empty without one."""
    if value in (None, ""):
        return ""
    if not is_name(value):
        example = f"{key.rpartition('.')[2]}: lead"
        raise ConfigError(wrong_kind(key, value, A_NAME, example))
    return value


def _generation(value: Any) -> int | None:
    """The stated place in the line of creators, 1 for the first."""
    if value is None:
        return None
    count = _whole("generation", value, 1)
    if count < 1:
        wanted = "a whole number from 1"
        raise ConfigError(wrong_kind("generation", value, wanted, "generation: 2"))
    return count


def _as_mapping(key: str, value: Any, example: str) -> dict:
    """``value`` as a mapping; ConfigError when it is something else."""
    try:
        return dict(value)
    except (TypeError, ValueError):
        raise ConfigError(wrong_kind(key, value, A_MAPPING, example)) from None


def _output_log(data: dict) -> dict[str, Any]:
    """Take what a creature entry says about its output log out of ``data``."""
    kept = data.pop("output_log", False)
    size = data.pop("output_log_size", 100)
    return {
        "output_log": bool(_flag(kept)),
        "output_log_size": _whole("output_log_size", size, 100),
    }


def _parse_creature(data: dict, base_dir: Path, place: str = "") -> CreatureConfig:
    """Parse a single creature entry from raw YAML data.

    The creature entry is a standard agent config dict with optional
    terrarium wiring fields (channels, output_log). Everything else
    is passed through as agent config for build_agent_config().
    """
    own = {key: data[key] for key in _MEMBER_KEYS if key in data}
    data = {**data, **expanded(own, base_dir)}
    name = data.get("name", "")
    if not name:
        raise ConfigError(f"Creature entry missing 'name'; write for example {_MEMBER}")
    if not is_name(name):
        raise ConfigError(wrong_kind("name", name, A_NAME, "name: reviewer"))

    # Extract terrarium-specific fields (not part of agent config)
    channels = data.pop("channels", None)
    if channels is None:
        channels = {}
    if not isinstance(channels, dict):
        example = "channels: {listen: [tasks], can_send: [results]}"
        raise ConfigError(wrong_kind("channels", channels, A_MAPPING, example))
    log = _output_log(data)
    privileged = _flag(data.pop("privileged", False))
    if not isinstance(privileged, bool):
        raise ConfigError("privileged must be true or false")
    parent = _creature_name("parent", data.pop("parent", None))
    generation = _generation(data.pop("generation", None))

    # Backward compat: if "config" key exists (old path-only format),
    # convert to base_config
    if "config" in data and "base_config" not in data:
        data["base_config"] = data.pop("config")

    return CreatureConfig(
        name=name,
        config_data=data,
        base_dir=base_dir,
        listen_channels=_channel_names("listen", channels.get("listen")),
        send_channels=_channel_names("can_send", channels.get("can_send")),
        **log,
        is_privileged=privileged,
        parent=parent,
        generation=generation,
        place=place,
    )


def _parse_channels(raw: dict) -> list[ChannelConfig]:
    """Parse the channels mapping from raw YAML data."""
    if raw is None:
        return []
    if not isinstance(raw, dict):
        example = "channels: {tasks: {description: What is to do}}"
        raise ConfigError(wrong_kind("channels", raw, A_MAPPING, example))
    result: list[ChannelConfig] = []
    for ch_name, ch_data in raw.items():
        if isinstance(ch_data, dict):
            place = f"channels.{ch_name}"
            closed = _flag(ch_data.get("closed") or False)
            if not isinstance(closed, bool):
                wanted, example = "true or false", "closed: true"
                raise ConfigError(
                    wrong_kind(f"{place}.closed", closed, wanted, example)
                )
            result.append(
                ChannelConfig(
                    name=ch_name,
                    channel_type=ch_data.get("type", "queue"),
                    description=ch_data.get("description", ""),
                    creator=_creature_name(f"{place}.creator", ch_data.get("creator")),
                    closed=closed,
                    attention=channel_block(
                        ch_data.get("attention"), f"{place}.attention"
                    ),
                )
            )
        else:
            # A text alone is the description.
            text = ch_data if isinstance(ch_data, str) else ""
            result.append(ChannelConfig(name=ch_name, description=text))
    return result


def _parse_recipe(raw: Any, base_dir: Path, place: str) -> TerrariumConfig:
    """The recipe in the parsed file ``place``; the ``terrarium:`` key is optional."""
    if not isinstance(raw, dict):
        raise ConfigError(wrong_kind("the file", raw, A_MAPPING))
    recipe = raw.get("terrarium", raw)
    if recipe is None:
        recipe = {}
    if not isinstance(recipe, dict):
        raise ConfigError(wrong_kind("terrarium", recipe, A_MAPPING))
    # The configs of the creatures are filled in when they are built.
    own = {k: v for k, v in recipe.items() if k not in ("creatures", "root")}
    recipe = {**recipe, **expanded(own, base_dir)}

    listed = recipe.get("creatures")
    if listed is not None and not isinstance(listed, list) and listed not in ("", {}):
        raise ConfigError(
            wrong_kind("creatures", listed, "a list", f"creatures: [{_MEMBER}]")
        )
    creatures = []
    for i, entry in enumerate(listed or ()):
        entry = _as_mapping(f"creatures[{i}]", entry, f"- {_MEMBER}")
        name = entry.get("name")
        shown = f"creature {name!r}" if isinstance(name, str) and name else ""
        own_place = f"{place}: {shown or f'creatures[{i}]'}"
        with told_with(own_place):
            creatures.append(_parse_creature(entry, base_dir, own_place))

    with told_with(place):
        generations_of(creatures)

    root: RootConfig | None = None
    if root_data := recipe.get("root"):
        example = "root: {base_config: ./creatures/lead}"
        data = _as_mapping("root", root_data, example)
        own = {k: data[k] for k in ("output_log", "output_log_size") if k in data}
        with told_with(f"{place}: root"):
            data |= expanded(own, base_dir)
            log = _output_log(data)
        root = RootConfig(
            config_data=data, base_dir=base_dir, place=f"{place}: root", **log
        )
    return TerrariumConfig(
        name=recipe.get("name", "terrarium"),
        creatures=creatures,
        channels=_parse_channels(recipe.get("channels")),
        root=root,
        max_creatures=_whole("max_creatures", recipe.get("max_creatures") or 0, 0),
    )


def load_terrarium_config(path: str | Path) -> TerrariumConfig:
    """
    Load terrarium configuration from a YAML file or directory.

    Supports both a direct file path and a directory containing
    ``terrarium.yaml``.  Creature ``config`` paths are resolved
    relative to the directory that holds the terrarium YAML file.

    Args:
        path: File or directory path, or a ``@pkg/...`` package
            reference.

    Returns:
        Parsed TerrariumConfig.

    Raises:
        FileNotFoundError: If config file cannot be found.
        PackageError: If a ``@pkg`` reference is malformed or names an
            uninstalled package.
        ConfigError: If the file cannot be read as a recipe; the sentence names
            the file and the entry.
    """
    path = resolve_any_path(path)
    config_file = find_terrarium_config(path)
    base_dir = config_file.parent

    logger.debug("Loading terrarium config", path=str(config_file))

    require_open(config_file)
    place = str(config_file)
    with told_with(place):
        text = parsed("YAML", lambda: read_all(config_file, encoding="utf-8"))
        raw = parsed("YAML", lambda: yaml.safe_load(text)) or {}
        config = _parse_recipe(raw, base_dir, place)
    config.place = place
    config.notes = [f"{place}: {note}" for note in recipe_notes(raw)]
    for note in config.notes:
        logger.warning(note)

    logger.info(
        "Terrarium config loaded",
        terrarium_name=config.name,
        creatures=len(config.creatures),
        channels=len(config.channels),
    )
    return config
