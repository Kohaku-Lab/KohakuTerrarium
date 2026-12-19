"""Render a ``group_status`` snapshot as the text report the model reads."""

import json
from typing import Any

NONE = "(none)"
CONTINUATION = "  "


def render_group_status(snapshot: dict[str, Any]) -> str:
    """The snapshot as sections: members, channels, wiring, messages, spawnable.

    Default values are left out; a section that was not asked for is absent,
    and one that was asked for but is empty says ``(none)``.
    """
    me = snapshot["self"]
    labels = {c["creature_id"]: _label(c) for c in snapshot["creatures"]}
    role = " (privileged)" if me["is_privileged"] else ""
    name = labels.get(me["creature_id"], me["name"])
    sections = [f"Group {snapshot['graph_id']}. You are {name}{role}."]
    sections.append(_members(snapshot["creatures"], me["creature_id"], labels))
    sections.append(_channels(snapshot["channels"], labels))
    if snapshot["output_edges"]:
        sections.append(_wiring(snapshot["output_edges"], labels))
    histories = [c for c in snapshot["channels"] if "history" in c]
    if histories:
        sections.append(_messages(histories))
    if "spawnable" in snapshot:
        sections.append(_spawnable(snapshot["spawnable"]))
    return "\n\n".join(sections)


def _label(creature: dict[str, Any]) -> str:
    """A member's name, with its id when the two differ."""
    name, cid = creature["name"], creature["creature_id"]
    return name if name == cid else f"{name} [{cid}]"


def _members(creatures: list[dict[str, Any]], me: str, labels: dict[str, str]) -> str:
    lines = [f"## Members ({len(creatures)})"]
    for c in creatures:
        you = " (you)" if c["creature_id"] == me else ""
        facts = [str(c["status"])]
        facts += [flag for flag in ("paused", "killed") if c.get(flag)]
        if c.get("is_privileged"):
            facts.append("privileged")
        parent = c.get("parent_id")
        if parent:
            whose = "you" if parent == me else labels.get(parent, parent)
            facts.append(f"child of {whose}")
        if not c.get("in_my_graph", True):
            facts.append(f"other graph {c['graph_id']}")
        lines.append(f"- {labels[c['creature_id']]}{you}: {', '.join(facts)}")
        listens = ", ".join(c["listen_channels"]) or NONE
        sends = ", ".join(c["send_channels"]) or NONE
        lines.append(f"    listens: {listens} | sends: {sends}")
    return "\n".join(lines)


def _channels(channels: list[dict[str, Any]], labels: dict[str, str]) -> str:
    lines = [f"## Channels ({len(channels)})"]
    if not channels:
        lines.append(NONE)
    for ch in channels:
        senders = ", ".join(labels.get(c, c) for c in ch["senders"]) or NONE
        listeners = ", ".join(labels.get(c, c) for c in ch["listeners"]) or NONE
        lines.append(f"- {ch['name']}: {senders} → {listeners}")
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
        answered = {m["reply_to"] for m in history if m.get("reply_to")}
        for msg in history:
            head = str(msg["sender"])
            if msg["message_id"] in answered:
                head += f" #{msg['message_id']}"
            if msg.get("reply_to"):
                head += f", reply to #{msg['reply_to']}"
            lines.append(f"[{head}] {_body(msg['content'])}")
    return "\n".join(lines)


def _body(content: Any) -> str:
    """Message content as text; later lines are indented under the first."""
    if not isinstance(content, str):
        content = json.dumps(content, ensure_ascii=False, default=str)
    return content.replace("\n", "\n" + CONTINUATION)


def _spawnable(entries: list[dict[str, Any]]) -> str:
    lines = [f"## Spawnable ({len(entries)})"]
    if not entries:
        lines.append(NONE)
    for entry in entries:
        ref = entry.get("ref") or entry.get("name") or ""
        description = entry.get("description") or ""
        lines.append(f"- {ref}: {description}" if description else f"- {ref}")
    return "\n".join(lines)
