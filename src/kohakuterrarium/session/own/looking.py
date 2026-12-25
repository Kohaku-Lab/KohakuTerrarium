"""What a session would go without, before it is resumed (blocking)."""

from collections.abc import Iterator, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

from kohakuterrarium.core.agent.history.settings import OPTION_ROWS
from kohakuterrarium.core.config.foreign.parts import (
    Part,
    folder_part,
    option_parts,
    search_part,
    trigger_parts,
)
from kohakuterrarium.core.config.foreign.sifting import sift
from kohakuterrarium.session.own.parts import Known
from kohakuterrarium.session.own.resuming import known_of
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import follow

logger = get_logger(__name__)


def would_go_without(path: Path) -> list[Part]:
    """The parts that a resume of the session at ``path`` leaves out, each one once."""
    try:
        with closing(SessionStore.open_readonly(path)) as store:
            meta = store.load_meta()
            known = known_of(path, meta)
            if known.whole:
                return []
            found = [*_of_configs(follow(meta), known), *_of_rows(store, known)]
    except Exception as exc:
        # The resume itself says what is wrong with the file, and looks again.
        logger.warning("Session not looked at", path=str(path), error=str(exc))
        return []
    return list({(part.kind, part.name, part.runs): part for part in found}.values())


def _of_configs(meta: Mapping[str, Any], known: Known) -> Iterator[Part]:
    manifest = meta.get(MANIFEST_KEY)
    creatures = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    for one in creatures or [meta]:
        config, folder = one.get("config_snapshot"), str(one.get("pwd") or "")
        if isinstance(config, Mapping):
            yield from (left.part for left in sift(config, known)[1])
        if folder and not known.has(folder_part(folder)):
            yield folder_part(folder)


def _of_rows(store: Any, known: Known) -> Iterator[Part]:
    saved = store.state.get(EMBEDDING_KEY)
    if isinstance(saved, Mapping):
        yield from (one for one in search_part(saved) if not known(one, saved, ""))
    for name in store.meta.get("agents") or ():
        for row in OPTION_ROWS:
            saved = store.state.get(f"{name}:{row}") or {}
            for part in option_parts(row, saved):
                if not known(part, saved[part.name], ""):
                    yield part
        for part in trigger_parts(store.load_triggers(name)):
            if not known(part, None, ""):
                yield part


__all__ = ["would_go_without"]
