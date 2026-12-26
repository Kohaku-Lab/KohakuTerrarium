"""Settings outside the model file that name a model, and how to tell of them."""

import json
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.profiles.removal import (
    CHILD,
    COMPACT,
    DEFAULT,
    PICTURES,
    SUBAGENT,
    DeletedProvider,
    ModelUse,
)
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.identity.module_defaults import load_defaults
from kohakuterrarium.studio.identity.session_summary import load_settings
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import english

GemFolder = deferred("kohakuterrarium.studio.gems.record.folder:GemFolder")

logger = get_logger(__name__)

SUMMARY = "summary"
GEM = "gem"
PLUGIN = "plugin"
TOOL = "tool"
_WHAT = {
    DEFAULT: "The default model",
    SUBAGENT: "The model of the sub-agent {name}",
    CHILD: "The model of child creatures ({name})",
    COMPACT: "The model for compactions",
    PICTURES: "The model for pictures",
    SUMMARY: "The model of the session summaries",
    GEM: "The model of {name} (Gems)",
    PLUGIN: "A model of the plugin {name}",
    TOOL: "A model of the tool {name}",
}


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


def told(deleted: DeletedProvider, say: Callable[..., str] = english) -> list[str]:
    """What the deletion changed besides the provider, one line each, as ``say`` says it."""
    lines = []
    if deleted.presets:
        names = ", ".join(deleted.presets)
        lines.append(say("Deleted models: {names}", names=names))
    if deleted.kept_presets:
        lines.append(
            say(
                "Models without a provider now: {names}. "
                "They work again when a provider named {provider} is added.",
                names=", ".join(deleted.kept_presets),
                provider=deleted.name,
            )
        )
    return lines + [_told_use(use, deleted, say) for use in deleted.without_model]


def _told_use(use: ModelUse, deleted: DeletedProvider, say: Callable[..., str]) -> str:
    cleared = bool(deleted.presets) and use.kind in (DEFAULT, SUBAGENT, CHILD, COMPACT)
    cleared = cleared or use.kind == PICTURES
    what = say(_WHAT[use.kind], name=use.name)
    if not cleared:
        said = "{what} is {model}, which does not work now: choose another one."
    elif use.kind in (DEFAULT, PICTURES):
        said = "{what} was {model}: choose another one."
    else:
        said = "{what} was {model}: it follows the creature's again."
    return say(said, what=what, model=use.model)


__all__ = ["GEM", "PLUGIN", "SUMMARY", "TOOL", "told", "uses_elsewhere"]
