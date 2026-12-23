"""The models a saved session or a creature config names."""

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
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
    for named in (
        *(config.get("subagent_models") or {}).values(),
        *((one.get("options") or {}).get("model") for one in subagents),
        (config.get("compact") or {}).get("compact_model"),
    ):
        name = str(named or "").strip()
        same = name.lower().replace("_", "-") in _THE_CREATURES
        if not same and not name.startswith("@"):
            yield name


def saved_models(path: str | Path) -> list[str]:
    """The model selectors of the creatures in a session file. Reads the file.

    Empty when it cannot be read.
    """
    try:
        meta = read_session_meta(path, keys=(MANIFEST_KEY, "config_snapshot"))
    except Exception as exc:
        logger.warning("session models not read", path=str(path), error=str(exc))
        return []
    members = (meta.get(MANIFEST_KEY) or {}).get("creatures") or ()
    configs = [item.get("config_snapshot") for item in members]
    configs = configs or [meta.get("config_snapshot")]
    found = [one for config in configs if config for one in config_models(config)]
    return list(dict.fromkeys(found))


__all__ = ["config_models", "saved_models"]
