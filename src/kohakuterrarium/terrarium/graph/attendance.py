"""Who joined and who left the channels of a graph, told to the user only."""

from collections.abc import Container, Mapping
from dataclasses import asdict, replace
from typing import Any

from kohakuterrarium.core.config.attention import newer_block
from kohakuterrarium.terrarium.events import EventKind
from kohakuterrarium.terrarium.graph.topology import (
    Attendance,
    ChannelInfo,
    GraphTopology,
)

# A longer record forgets the oldest lines of creatures that are gone.
KEPT = 200

STRUCTURE = frozenset(
    {
        EventKind.TOPOLOGY_CHANGED,
        EventKind.CREATURE_ADDED,
        EventKind.CREATURE_STOPPED,
    }
)


def record_attendance(
    graph: GraphTopology, names: Mapping[str, str], ts: float
) -> None:
    """Record who joined or left each channel since the last time, as of ``ts``.

    ``names`` are those of the creatures by id.
    """
    for channel, info in graph.channels.items():
        members = {
            cid: names.get(cid, cid)
            for cid in graph.creature_ids
            if channel in graph.listen_edges.get(cid, ())
            or channel in graph.send_edges.get(cid, ())
        }
        lines = attendance_now(_renamed(info, names), members, ts)
        if lines != info.attendance:
            graph.channels[channel] = replace(info, attendance=lines)


def _renamed(info: ChannelInfo, names: Mapping[str, str]) -> ChannelInfo:
    """``info`` with every line under the name its creature has now."""
    if info.attendance is None:
        return info
    lines = (
        replace(line, name=names.get(line.creature_id, line.name))
        for line in info.attendance
    )
    return replace(info, attendance=tuple(lines))


def forget_attendance(graph: GraphTopology) -> None:
    """Take the members as they are now for those who were always there."""
    for name, info in graph.channels.items():
        graph.channels[name] = replace(info, attendance=None)


def joined_info(info: ChannelInfo, other: ChannelInfo) -> ChannelInfo:
    """``info`` with what the same channel has on another machine: its lines, its
    description where ``info`` has none, and what was said last of when it is read."""
    info = replace(
        info,
        description=info.description or other.description,
        attention=newer_block(info.attention, other.attention),
    )
    if other.attendance is None:
        return info
    lines = dict.fromkeys((*(info.attendance or ()), *other.attendance))
    return replace(info, attendance=tuple(sorted(lines, key=lambda line: line.ts)))


def attendance_rows(info: ChannelInfo | None) -> list[dict[str, Any]]:
    """The lines of a channel for the page, without who was always there."""
    return [asdict(line) for line in getattr(info, "attendance", None) or () if line.ts]


def attendance_now(
    info: ChannelInfo, members: Mapping[str, str], ts: float
) -> tuple[Attendance, ...]:
    """The lines of ``info`` with those of ``members`` (id to name) up to now.

    Members of a channel without a record were there before it: their time is 0.
    """
    if info.attendance is None:
        return tuple(Attendance(cid, name, 0, True) for cid, name in members.items())
    last = {line.creature_id: line for line in info.attendance}
    present = {cid for cid, line in last.items() if line.joined}
    lines = list(info.attendance)
    lines += [
        Attendance(cid, last[cid].name, ts, False)
        for cid in last
        if cid in present and cid not in members
    ]
    lines += [
        Attendance(cid, name, ts, True)
        for cid, name in members.items()
        if cid not in present
    ]
    return _shortened(lines, members)


def _shortened(
    lines: list[Attendance], members: Container[str]
) -> tuple[Attendance, ...]:
    spare = len(lines) - KEPT
    kept = []
    for line in lines:
        if spare > 0 and line.creature_id not in members:
            spare -= 1
        else:
            kept.append(line)
    return tuple(kept)


__all__ = [
    "KEPT",
    "STRUCTURE",
    "attendance_now",
    "attendance_rows",
    "forget_attendance",
    "record_attendance",
    "with_attendance",
]
