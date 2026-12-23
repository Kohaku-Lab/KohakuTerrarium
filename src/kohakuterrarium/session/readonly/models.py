"""The models a saved session or a creature config names."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def config_models(config: Mapping[str, Any]) -> list[str]:
    """The model selectors in a packed creature config, a provider alone as ``name/``."""
    provider = config.get("provider") or ""
    named = (
        config.get("llm_profile") or "",
        f"{provider}/" if provider else config.get("model") or "",
    )
    return [one for one in named if one]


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
