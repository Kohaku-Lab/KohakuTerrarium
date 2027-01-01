"""Render a ``group_status`` snapshot as the text report the model reads."""

from collections import Counter
from datetime import datetime
from typing import Any

from kohakuterrarium.core.config.attention import ADDRESSED, EVERYONE, NAMED
from kohakuterrarium.core.output_wiring import ROOT_TARGET
from kohakuterrarium.terrarium.spawn.planned import plan_in_words
from kohakuterrarium.terrarium.tools.messages_text import message_line

NONE = "(none)"


def render_group_status(snapshot: dict[str, Any]) -> str:
    """The snapshot as sections: members, channels, wiring, messages, spawnable.

    Default values are left out; a section that was not asked for is absent,
    and one that was asked for but is empty says ``(none)``.
    """
    me = snapshot["self"]
    labels = {c["creature_id"]: _label(c) for c in snapshot["creatures"]}
    role = " (privileged)" if me["is_privileged"] else ""
    name = labels.get(me["creature_id"], me["name"])
    sections = [
        f"Group {snapshot['graph_id']}. You are {name}{role}. {_room(snapshot)}"
    ]
    elsewhere = _elsewhere(snapshot)
    if elsewhere:
        sections.append(elsewhere)
    if snapshot.get("waiting"):
        sections.append(_waiting(snapshot["waiting"]))
    channels = snapshot["channels"]
    sections.append(
        _members(snapshot["creatures"], me["creature_id"], labels, channels)
    )
    sections.append(_channels(channels, labels))
    if snapshot["output_edges"]:
        sections.append(_wiring(snapshot["output_edges"], labels))
    histories = [c for c in channels if "history" in c]
    if histories:
        sections.append(_messages(histories))
    if snapshot.get("outside"):
        names = "\n".join(f"- {name}" for name in snapshot["outside"])
        sections.append(f"## Outside the group, group_send reaches\n{names}")
    if "spawnable" in snapshot:
        sections.append(_spawnable(snapshot["spawnable"]))
    if snapshot.get("spawn_on"):
        machines = ", ".join(snapshot["spawn_on"])
        sections.append(f"## Machines group_add_node can use\n{machines}")
    sections += snapshot.get("models", [])
    return "\n\n".join(sections)


def _elsewhere(snapshot: dict[str, Any]) -> str:
    """The machines of a group on several, and what is missing below."""
    lines = []
    own, *others = snapshot.get("machines") or [{}]
    if others:
        named = {part["machine"]: _machine(part) for part in others}
        machines = {**named, own["machine"]: f"{own['machine']} (yours)"}
        first = [machines.pop(own["machine"]), *machines.values()]
        lines.append(f"This group runs on several machines: {', '.join(first)}.")
        if any("away_since" in part or part.get("silent") for part in others):
            lines.append("Of a machine that is away you see what was known last.")
    unseen = snapshot.get("unseen") or {}
    if unseen:
        parts = [
            ("the host" if name == "_host" else f"machine {name}")
            + (f" (channels: {', '.join(channels)})" if channels else "")
            for name, channels in unseen.items()
        ]
        lines.append(
            f"INCOMPLETE: this group has more creatures on {'; '.join(parts)}. They "
            f"are not listed below, because the host gave no list of them. Channels "
            f"and group_send still reach them."
        )
    here = {ROOT_TARGET}.union(
        *({c["creature_id"], c["name"]} for c in snapshot["creatures"])
    )
    targets = {str(e.get("to")) for e in snapshot["output_edges"]} - here
    if snapshot.get("in_cluster") and targets:
        lines.append(f"Wired to, but not listed: {', '.join(sorted(targets))}.")
    return "\n".join(lines)


def _waiting(places: list[str]) -> str:
    """The caller's messages that wait for a machine, counted by place."""
    counted = [f"{number} for {place}" for place, number in Counter(places).items()]
    return f"Your messages that wait for a machine: {', '.join(counted)}."


def _machine(part: dict[str, Any]) -> str:
    """The name of a machine, and since when it is away."""
    if "away_since" in part:
        return f"{part['machine']} (away{away_since(part['away_since'])})"
    return f"{part['machine']} (no answer)" if part.get("silent") else part["machine"]


def away_since(at: float) -> str:
    """`` since 10:32`` in local time, with the date when that was another day."""
    if not at:
        return ""
    then = datetime.fromtimestamp(at)
    today = then.date() == datetime.now().date()
    return f" since {then:%H:%M}" if today else f" since {then:%Y-%m-%d %H:%M}"


def _room(snapshot: dict[str, Any]) -> str:
    """How many creatures the caller's line holds, with its limits, and the size planned
    for the group."""
    room = snapshot["team"]
    text = f"Creatures below you: {room.in_words}."
    if room.limit is not None and room.left < room.limit - room.used:
        text += f" Those above you leave room for {room.left} more."
    living = sum(1 for c in snapshot["creatures"] if not c.get("is_guest"))
    planned = plan_in_words(snapshot["max_creatures"], living)
    return f"{text} {planned}" if planned else text


def _idle_for(seconds: float | None) -> str:
    """`` for 3 h``, once a creature has been idle for some minutes."""
    return f" for {span}" if (span := _span(seconds or 0)) else ""


def _span(seconds: float) -> str:
    """A length of time in its largest unit; empty for less than five minutes."""
    minutes = int(seconds // 60)
    if minutes < 5:
        return ""
    if minutes < 120:
        return f"{minutes} min"
    hours = minutes // 60
    return f"{hours} h" if hours < 48 else f"{hours // 24} days"


def _last_said(ago: float | None) -> str:
    """What is known of the last message of a channel, as a note on its line."""
    if ago is None:
        return ""
    span = _span(ago)
    return f"last message {span} ago" if span else "last message just now"


def _label(creature: dict[str, Any]) -> str:
    """A member's name, with its id when the two differ."""
    name, cid = creature["name"], creature["creature_id"]
    return name if name == cid else f"{name} [{cid}]"


def _members(
    creatures: list[dict[str, Any]],
    me: str,
    labels: dict[str, str],
    channels: list[dict[str, Any]],
) -> str:
    lines = [f"## Members ({len(creatures)})"]
    for c in creatures:
        you = " (you)" if c["creature_id"] == me else ""
        facts = [str(c["status"]) + _idle_for(c.get("idle_for"))]
        facts += [flag for flag in ("paused", "killed") if c.get(flag)]
        if c.get("is_privileged"):
            facts.append("privileged")
        parent = c.get("parent_id")
        if parent:
            whose = "you" if parent == me else labels.get(parent, parent)
            facts.append(f"child of {whose}")
        limit = c.get("spawn_limit")
        if limit == 0:
            facts.append("cannot spawn")
        elif limit is not None:
            facts.append(f"at most {limit} below it")
        if c.get("machine"):
            facts.append(f"on {c['machine']}")
        lines.append(f"- {labels[c['creature_id']]}{you}: {', '.join(facts)}")
        listens = ", ".join(c["listen_channels"]) or NONE
        sends = ", ".join(c["send_channels"]) or NONE
        if c.get("is_privileged") and channels:
            sends = "every channel"
        lines.append(f"    listens: {listens} | sends: {sends}")
    return "\n".join(lines)


_READ_BY = {
    ADDRESSED: "read at once by those a message is for",
    EVERYONE: "read at once by everyone",
    NAMED: "read at once only by who is named",
}


def _channels(channels: list[dict[str, Any]], labels: dict[str, str]) -> str:
    lines = [f"## Channels ({len(channels)})"]
    if not channels:
        lines.append(NONE)
    for ch in channels:
        senders = ", ".join(labels.get(c, c) for c in ch["senders"]) or NONE
        listeners = ", ".join(labels.get(c, c) for c in ch["listeners"]) or NONE
        notes = ["closed"] if ch.get("closed") else []
        if mode := (ch.get("attention") or {}).get("mode"):
            notes.append(_READ_BY[mode])
        if ch.get("creator"):
            notes.append(f"made by {labels.get(ch['creator'], ch['creator'])}")
        if said := _last_said(ch.get("last_message_ago")):
            notes.append(said)
        about = f" ({', '.join(notes)})" if notes else ""
        lines.append(f"- {ch['name']}{about}: {senders} → {listeners}")
        if ch.get("description"):
            lines.append(f"    {ch['description']}")
    return "\n".join(lines)


def _wiring(edges: list[dict[str, Any]], labels: dict[str, str]) -> str:
    lines = [f"## Output wiring ({len(edges)})"]
    for edge in edges:
        options = ["with content" if edge.get("with_content") else "ping only"]
        if edge.get("allow_self_trigger"):
            options.append("self-trigger")
        if edge.get("prompt"):
            options.append("custom prompt")
        source = labels.get(edge["from"], edge["from"])
        target = labels.get(edge.get("to"), edge.get("to"))
        line = f"- {source} → {target} ({', '.join(options)})"
        if edge.get("id"):
            line += f" [{edge['id']}]"
        lines.append(line)
    return "\n".join(lines)


def _messages(channels: list[dict[str, Any]]) -> str:
    lines = ["## Recent messages"]
    for ch in channels:
        history = ch["history"]
        total = ch.get("history_total", len(history))
        lines.append(f"### {ch['name']} (last {len(history)} of {total})")
        if not history:
            lines.append(NONE)
        lines += [message_line(msg) for msg in history]
    return "\n".join(lines)


def _spawnable(entries: list[dict[str, Any]]) -> str:
    lines = [f"## Spawnable ({len(entries)})"]
    if not entries:
        lines.append(NONE)
    for entry in entries:
        ref = entry.get("ref") or entry.get("name") or ""
        description = entry.get("description") or ""
        lines.append(f"- {ref}: {description}" if description else f"- {ref}")
    return "\n".join(lines)
