"""The models a saved session or a creature config names."""

import json
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.settings import (
    MODEL_SELECTION_STATE_KEY,
    STARTED_WITH_STATE_KEY,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# What a sub-agent says to use the model of its creature.
_THE_CREATURES = {"default", "inherit", "parent", "subagent-default"}


def config_models(config: Mapping[str, Any]) -> list[str]:
    """The model selectors in a packed creature config, a provider alone as ``name/``.

    The creature's own come first, then those of its sub-agents and of compaction.
    """
    provider = config.get("provider") or ""
    named = (
        config.get("llm_profile") or "",
        f"{provider}/" if provider else config.get("model") or "",
    )
    return list(dict.fromkeys(one for one in (*named, *_beside(config)) if one))


def _beside(config: Mapping[str, Any]) -> Iterator[str]:
    """The models a creature uses besides its own."""
    subagents = config.get("subagents") or ()
    for tool in config.get("tools") or ():
        if model := _picture_model(tool.get("name"), tool.get("options")):
            yield model
    for named in (
        *(config.get("subagent_models") or {}).values(),
        *((one.get("options") or {}).get("model") for one in subagents),
        (config.get("compact") or {}).get("compact_model"),
    ):
        name = str(named or "").strip()
        same = name.lower().replace("_", "-") in _THE_CREATURES
        if not same and not name.startswith("@"):
            yield name


def _picture_model(tool: Any, options: Any) -> str:
    """The model the picture tool was given by name, with its provider."""
    if tool != "image_gen" or not isinstance(options, Mapping):
        return ""
    model = str(options.get("model") or "")
    return model if "/" in model or not model else f"codex/{model}"


def saved_models(path: str | Path) -> list[str]:
    """The model selectors of the creatures in a session file. Reads the file.

    Empty when it cannot be read.
    """
    try:
        meta = read_session_meta(path, keys=(MANIFEST_KEY, "config_snapshot", "agents"))
    except Exception as exc:
        logger.warning("session models not read", path=str(path), error=str(exc))
        return []
    members = (meta.get(MANIFEST_KEY) or {}).get("creatures") or ()
    configs = [item.get("config_snapshot") for item in members]
    configs = configs or [meta.get("config_snapshot")]
    found = [one for config in configs if config for one in config_models(config)]
    return list(dict.fromkeys([*_chosen(path, meta.get("agents") or ()), *found]))


def _chosen(path: str | Path, agents: Iterable[str]) -> list[str]:
    """The models that were chosen for the creatures while the session ran."""
    try:
        state = open_read_table_or_absent(Path(path), "state", snapshot=True)
        try:
            agents = list(agents)
            rows = (MODEL_SELECTION_STATE_KEY, STARTED_WITH_STATE_KEY)
            found = [state.get(f"{name}:{row}") for name in agents for row in rows]
            for name in agents:
                options = state.get(f"{name}:tool_options")
                options = json.loads(options) if isinstance(options, str) else options
                options = options if isinstance(options, Mapping) else {}
                found.append(_picture_model("image_gen", options.get("image_gen")))
        finally:
            state.close()
    except Exception as exc:
        logger.warning("chosen models not read", path=str(path), error=str(exc))
        return []
    return [str(one) for one in found if one]


__all__ = ["config_models", "saved_models"]
