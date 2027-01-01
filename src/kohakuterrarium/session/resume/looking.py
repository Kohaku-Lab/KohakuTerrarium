"""What a session would go without, before it is resumed (blocking)."""

from collections.abc import Iterator, Mapping
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from kohakuterrarium.core.agent.history.selection import restore_plugin_selection
from kohakuterrarium.core.config.foreign.held_guards import ROW
from kohakuterrarium.core.config.foreign.left_out import LeftOut
from kohakuterrarium.core.config.foreign.parts import (
    Part,
    allowed_part,
    folder_part,
    option_parts,
    recipe_part,
    search_part,
    trigger_parts,
)
from kohakuterrarium.core.config.foreign.sifting import sift
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.core.config.settings import OPTION_ROWS
from kohakuterrarium.session.own.allowed import allowed_elsewhere, word_elsewhere
from kohakuterrarium.session.own.parts import Known
from kohakuterrarium.session.own.resuming import Asked, known_of, unread_sources
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import follow

logger = get_logger(__name__)

init_plugins = deferred("kohakuterrarium.bootstrap.plugins:init_plugins")
ModuleLoader = deferred("kohakuterrarium.core.loader:ModuleLoader")


def would_go_without(
    path: Path, guard_defaults: Mapping[str, Any] | None = None
) -> list[Part]:
    """The parts that a resume of the session at ``path`` leaves out, each one once.

    ``guard_defaults`` are what the user has new creatures start with, by plugin.
    """
    try:
        with closing(SessionStore.open_readonly(path)) as store:
            meta = store.load_meta()
            known = known_of(path, meta, Asked(guard_defaults=guard_defaults))
            if known.whole:
                return []
            found = [
                *_of_configs(follow(meta), known),
                *_of_rows(store, known),
                *_of_guards(store, follow(meta), known),
            ]
    except Exception as exc:
        # The resume itself says what is wrong with the file, and looks again.
        logger.warning("Session not looked at", path=str(path), error=str(exc))
        return []
    return list({(part.kind, part.name, part.runs): part for part in found}.values())


def _of_configs(meta: Mapping[str, Any], known: Known) -> Iterator[Part]:
    manifest = meta.get(MANIFEST_KEY)
    creatures = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    for source in unread_sources(meta):
        if not known.has(recipe_part(source)):
            yield recipe_part(source)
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


def _of_guards(store: Any, meta: Mapping[str, Any], known: Known) -> Iterator[Part]:
    """What the session says against its plugins that check calls."""
    _, held = allowed_elsewhere(store, lambda part, entry: known(part, entry, ""))
    yield from map(allowed_part, held)
    manifest = meta.get(MANIFEST_KEY)
    creatures = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    names = meta.get("agents") or [""]
    for one in creatures or [{**meta, "name": names[0]}]:
        if isinstance(saved := one.get("config_snapshot"), Mapping) and saved:
            yield from _guards_of(store, str(one.get("name") or ""), saved, known)


def _guards_of(
    store: Any, name: str, saved: Mapping[str, Any], known: Known
) -> list[Part]:
    config = unpack_agent_config(sift(saved, known)[0])
    config.name = name
    folder = str(config.agent_path or "")
    plugins = init_plugins(
        config.plugins or [],
        ModuleLoader(Path(folder) if folder else None, of_session=True),
        default_plugins=config.default_plugins or [],
    )
    left = LeftOut()
    left.take(known, [])
    creature = SimpleNamespace(config=config, plugins=plugins, left_out=left)
    restore_plugin_selection(creature, store)
    options = store.state.get(f"{name}:{ROW}") or {}
    left.guards.options(creature, left.options(ROW, options))
    return left.guards.parts + word_elsewhere(store, name, left.may_use)


__all__ = ["would_go_without"]
