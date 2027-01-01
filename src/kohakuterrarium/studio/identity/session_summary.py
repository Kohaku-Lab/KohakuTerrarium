"""Session one-line summary settings — ``session-summary.json`` in the config dir.

``source`` picks how summaries are written (``llm`` / ``compaction`` /
``heuristic`` / ``off``), ``every_n_turns`` how often an automatic summary is
refreshed after the first turn, and ``model`` an LLM profile that replaces the
session's own model for the ``llm`` source. ``KT_SESSION_SUMMARY_SOURCE``
overrides ``source`` for the process. A worker machine without such a file uses the
settings of its host.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.file.parsed import parse_known, read_known_to_change
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import SUMMARY_SOURCE

logger = get_logger(__name__)

SOURCES = (LLM, COMPACTION, HEURISTIC, OFF) = SUMMARY_SOURCE.choices
SOURCE_ENV = SUMMARY_SOURCE.name


@dataclass(frozen=True)
class SummarySettings:
    source: str = LLM
    every_n_turns: int = 5
    model: str = ""


HostSettings = Callable[[], Awaitable[SummarySettings]]
_host_settings: HostSettings | None = None


def settings_path() -> Path:
    return config_dir() / "session-summary.json"


def parse_settings(raw: Any) -> SummarySettings:
    """Validate a mapping into settings; raises ``ValueError`` on a bad field."""
    raw = raw if isinstance(raw, dict) else {}
    source = str(raw.get("source", LLM) or LLM)
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    every = raw.get("every_n_turns", 5)
    if isinstance(every, bool) or not isinstance(every, int) or every < 1:
        raise ValueError("every_n_turns must be an integer >= 1")
    model = raw.get("model", "") or ""
    if not isinstance(model, str):
        raise ValueError("model must be a string")
    return SummarySettings(source=source, every_n_turns=every, model=model.strip())


def load_settings(*, apply_env: bool = True) -> SummarySettings:
    """Stored settings, with the env override unless ``apply_env`` is off.

    What is missing or bad has its default.
    """
    try:
        path = settings_path()
        found = json.loads(read_all(path, encoding="utf-8"))
        settings = parse_known(path, found, parse_settings)
    except (OSError, ValueError):
        settings = SummarySettings()
    return _overridden(settings) if apply_env else settings


def _overridden(settings: SummarySettings) -> SummarySettings:
    override = SUMMARY_SOURCE.read()
    return replace(settings, source=override) if override else settings


def follow_host(settings: HostSettings | None) -> None:
    """On a worker: ``settings`` asks the host and gets what its model needs."""
    global _host_settings
    _host_settings = settings


async def settings_now() -> SummarySettings:
    """The settings a summary is written with now, on a worker those of its host.

    No model is asked while the host does not say what it wants.
    """
    asked = _host_settings
    if asked is None or await asyncio.to_thread(settings_path().is_file):
        return await asyncio.to_thread(load_settings)
    try:
        return _overridden(await asked())
    except Exception as exc:  # noqa: BLE001 - a summary is written all the same
        logger.info("the host's settings for summaries not read", error=str(exc))
        return _overridden(SummarySettings(HEURISTIC))


def save_settings(values: dict[str, Any]) -> SummarySettings:
    """Merge ``values`` over the stored settings, validate and persist.

    Raises ``OSError`` when the file is there and cannot be opened.
    """
    path = settings_path()
    stored = read_known_to_change(path, parse_settings)
    settings = parse_settings({**asdict(stored), **values})
    write_json(path, asdict(settings))
    return settings
