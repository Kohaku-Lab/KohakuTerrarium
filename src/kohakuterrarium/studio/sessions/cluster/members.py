"""How a saved session file names the members of its team."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import error_text
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY, parse_manifest
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def saved_id(path: Path) -> str:
    """The session id a saved file records, which its file name may not match."""
    recorded = None
    if path.exists():
        recorded = read_session_meta(path, keys=("session_id",)).get("session_id")
    return str(recorded or normalize_session_stem(path))


def saved_member(session_id: str, node: str, path: Path) -> dict[str, str]:
    """The entry of a member, with the name of its file where that is not its id."""
    entry = {"sid": session_id, "on_node": node}
    if (name := normalize_session_stem(path)) != session_id:
        entry["file"] = name
    return entry


def saved_creatures(path: Path, graph_id: str) -> list[CreatureInfo]:
    """The creatures of a saved session as its machine listed them last."""
    meta = read_session_meta(path)
    if (raw := meta.get(MANIFEST_KEY)) is None:
        return [
            _info(str(name), str(name), graph_id) for name in meta.get("agents") or ()
        ]
    manifest = parse_manifest(raw)
    return [
        _info(
            one.creature_id,
            one.display_name or one.name,
            graph_id,
            is_privileged=one.is_privileged,
            parent_creature_id=one.parent_creature_id or one.parent_elsewhere,
            listen_channels=_channels_of(one.creature_id, manifest.listen),
            send_channels=_channels_of(one.creature_id, manifest.send),
            config_name=one.config_name,
            former_ids=one.former_ids,
            look=one.look or "",
        )
        for one in manifest.creatures
    ]


def creatures_in(path: Path, graph_id: str) -> list[CreatureInfo]:
    """As :func:`saved_creatures`; of a file that cannot be read one with its name."""
    try:
        return saved_creatures(path, graph_id)
    except Exception as exc:  # noqa: BLE001 - who runs it says what is wrong with it
        logger.warning("creatures not read", path=str(path), error=error_text(exc))
        return [_info(graph_id, graph_id, graph_id)]


def _channels_of(creature_id: str, edges: Iterable[tuple[str, str]]) -> tuple[str, ...]:
    return tuple(channel for one, channel in edges if one == creature_id)


def _info(creature_id: str, name: str, graph_id: str, **more: Any) -> CreatureInfo:
    plain = {
        "is_running": True,
        "is_privileged": False,
        "parent_creature_id": None,
        "listen_channels": (),
        "send_channels": (),
    }
    return CreatureInfo(creature_id, name, graph_id, **{**plain, **more})


__all__ = ["creatures_in", "saved_creatures", "saved_id", "saved_member"]
