"""Settings outside the model file that name a model, and how to tell of them."""

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.profiles.removal import (
    CHILD,
    COMPACT,
    DEFAULT,
    SUBAGENT,
    DeletedProvider,
    ModelUse,
)
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.identity.module_defaults import load_defaults
from kohakuterrarium.studio.identity.session_summary import load_settings
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

GemFolder = deferred("kohakuterrarium.studio.gems.record.folder:GemFolder")

logger = get_logger(__name__)

SUMMARY = "summary"
GEM = "gem"
PLUGIN = "plugin"
TOOL = "tool"


def uses_elsewhere(session_dirs: Iterable[Path]) -> list[ModelUse]:
    """Every model named by the session summaries, the module defaults and the Gems.

    The Gems are those of the accounts whose sessions are in ``session_dirs``.
    A file that cannot be read is passed over. Requires blocking.
    """
    found = []
    if model := load_settings(apply_env=False).model:
        found.append(ModelUse(SUMMARY, "", model))
    try:
        defaults = load_defaults(watched=True)
        for kind, modules in defaults.items():
            what = PLUGIN if kind == "plugin" else TOOL
            for name, entry in modules.items():
                named = dict.fromkeys(_selectors(entry.get("options")))
                found += [ModelUse(what, name, model) for model in named]
    except (AttributeError, OSError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("module defaults not read", error=str(exc))
    for folder in dict.fromkeys(gems_folder(Path(path)) for path in session_dirs):
        for path in saved_gems(folder):
            gem = GemFolder(path).load()
            if gem is not None and gem.model:
                found.append(ModelUse(GEM, gem.name, gem.model))
    return found


def _selectors(value: Any) -> Iterator[str]:
    """The texts in ``value`` that may be a ``provider/name`` selector."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for one in value:
            yield from _selectors(one)
    elif isinstance(value, str) and "/" in value:
        yield value


def told(deleted: DeletedProvider) -> list[str]:
    """What the deletion changed besides the provider, one line each."""
    lines = []
    if deleted.presets:
        lines.append(f"Deleted presets: {', '.join(deleted.presets)}")
    if deleted.kept_presets:
        lines.append(
            f"Presets without a provider now: {', '.join(deleted.kept_presets)}. "
            f"They work again when a provider named {deleted.name} is added."
        )
    return lines + [_told_use(use, deleted) for use in deleted.without_model]


def _told_use(use: ModelUse, deleted: DeletedProvider) -> str:
    cleared = bool(deleted.presets) and use.kind in (DEFAULT, SUBAGENT, CHILD, COMPACT)
    what = {
        DEFAULT: "The default model",
        SUBAGENT: f"The model of the sub-agent {use.name}",
        CHILD: f"The model of child creatures ({use.name})",
        COMPACT: "The model for compactions",
        SUMMARY: "The model of the session summaries",
        GEM: f"The model of the Gem {use.name}",
        PLUGIN: f"A model of the plugin {use.name}",
        TOOL: f"A model of the tool {use.name}",
    }[use.kind]
    if not cleared:
        return f"{what} is {use.model}, which does not work now: choose another one."
    if use.kind == DEFAULT:
        return f"{what} was {use.model}: choose another one."
    return f"{what} was {use.model}: it follows the creature's again."


__all__ = ["GEM", "PLUGIN", "SUMMARY", "TOOL", "told", "uses_elsewhere"]
