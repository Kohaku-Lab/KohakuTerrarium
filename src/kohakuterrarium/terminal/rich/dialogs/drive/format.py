"""Pure presentation helpers for the rich-CLI Drive surfaces.

Shared by the Drive record overlay and the Drives settings tab. Every state
carries a text/icon label plus a colour so status is never signalled by colour
alone (design §12.1). All functions here are pure — no service, no I/O — so the
renderers and their unit tests stay deterministic.
"""

from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.drive.standing import standing_text, standing_word
from kohakuterrarium.terrarium.drive.status_change import change_to_dict
from kohakuterrarium.terrarium.drive.words import last_change as change_line
from kohakuterrarium.terrarium.drive.words import said_change

# Labels preserve status meaning when color or glyph rendering is unavailable.
_STATUS_META: dict[str, tuple[str, str, str]] = {
    "draft": ("○", "draft", "bright_black"),
    "active": ("●", "active", "green"),
    "waiting": ("◔", "waiting", "cyan"),
    "blocked": ("▲", "blocked", "red"),
    "paused": ("‖", "paused", "yellow"),
    "completed": ("✓", "completed", "bright_green"),
    "failed": ("✗", "failed", "bright_red"),
    "cancelled": ("⊘", "cancelled", "bright_black"),
    "retired": ("⊟", "retired", "bright_black"),
    # An active one that has no turn now; see ``drive.standing``.
    "stopped": ("■", "stopped", "yellow"),
    "resting": ("◔", "resting", "cyan"),
    "waits": ("⚙", "working", "green"),
}

_AVAILABILITY_LABEL: dict[str, str] = {
    "registration_disabled": "its kind is switched off",
    "registration_unavailable": "its kind is not there",
    "registration_incompatible": "its kind does not fit this KT",
}

TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "retired"})

_NON_TERMINAL = frozenset({"draft", "active", "waiting", "blocked", "paused"})

# Client-side gates hide invalid actions; the service still re-authorizes them.
ACTIONS: list[dict[str, Any]] = [
    {
        "id": "pause",
        "key": "p",
        "label": "pause",
        "gate": "transition",
        "statuses": frozenset({"active", "waiting"}),
        "target": "paused",
    },
    {
        "id": "resume",
        "key": "r",
        "label": "resume",
        "gate": "transition",
        "statuses": frozenset({"paused", "blocked"}),
        "target": "active",
    },
    {
        "id": "restart",
        "key": "r",
        "label": "start again",
        "gate": "transition",
        "statuses": frozenset({"cancelled"}),
        "target": "active",
    },
    {
        "id": "wake",
        "key": "w",
        "label": "wake",
        "gate": "transition",
        "statuses": frozenset({"waiting"}),
        "target": None,
    },
    {
        "id": "cancel",
        "key": "c",
        "label": "cancel",
        "gate": "transition",
        "statuses": _NON_TERMINAL,
        "target": "cancelled",
    },
    {
        "id": "progress",
        "key": "g",
        "label": "log progress",
        "gate": "report_progress",
        "statuses": _NON_TERMINAL,
        "target": None,
    },
]


def action_enabled(row: dict[str, Any], action: dict[str, Any]) -> bool:
    """Return whether capability and state permit an action."""
    if action["gate"] not in row.get("allowed_actions", ()):
        return False
    return row.get("status") in action["statuses"]


def enabled_actions(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Capability-filtered UI actions for a Drive row."""
    return [a for a in ACTIONS if action_enabled(row, a)]


def project_view(view: Any) -> dict[str, Any]:
    """Flatten a Drive view into the fields required by renderers."""
    record = view.record
    not_before = getattr(record, "not_before", None)
    # A row read from a server carries the change as a dict already.
    change = record.status_change
    return {
        "drive_id": record.drive_id,
        "kind": record.kind,
        "revision": record.revision,
        "title": record.title,
        "status": record.status.value,
        "status_reason": record.status_reason,
        "status_change": change if isinstance(change, dict) else change_to_dict(record),
        "stopped": view.stopped,
        "waits_for": view.waits_for,
        "goes_on_at": view.goes_on_at,
        "priority": record.priority,
        "scope_type": record.scope_type,
        "owner": record.owner.format(),
        "assignee_creature_id": view.assignee_creature_id,
        "assignment_state": view.assignment_state,
        "availability": view.availability,
        "durability": view.durability,
        "allowed_actions": tuple(view.allowed_actions),
        "not_before": not_before.isoformat() if not_before else None,
    }


def last_change(row: dict[str, Any]) -> str:
    """Who gave the Drive its status, once it moved after it was started."""
    change = row.get("status_change")
    if not change or change["what"] == "started":
        return ""
    return said_change(say, change)


def last_change_at(row: dict[str, Any]) -> str:
    """:func:`last_change` with its time."""
    return change_line(say, row["status_change"]) if last_change(row) else ""


def status_meta(status: str) -> tuple[str, str, str]:
    """(icon, label, style) for a status value; unknown -> neutral."""
    icon, label, style = _STATUS_META.get(status, ("•", status or "?", "white"))
    return icon, say(label), style


def standing_meta(row: dict[str, Any]) -> tuple[str, str, str]:
    """(icon, label, style) for how a Drive row stands."""
    icon, _, style = status_meta(standing_word(row))
    return icon, standing_text(row, say), style


def standing_label(row: dict[str, Any]) -> str:
    """``icon label`` for how a Drive row stands (colour applied by the caller)."""
    icon, label, _ = standing_meta(row)
    return f"{icon} {label}"


def warning_badges(view: dict[str, Any]) -> list[tuple[str, str]]:
    """Return badges for availability, assignment, and blocked-state warnings."""
    badges: list[tuple[str, str]] = []
    availability = view.get("availability", "available")
    if availability and availability != "available":
        label = say(_AVAILABILITY_LABEL.get(availability, availability))
        badges.append((label, "yellow"))
    if view.get("assignment_state") == "orphaned":
        badges.append((say("nobody has it"), "red"))
    if view.get("status") == "blocked":
        badges.append((say("needs you"), "red"))
    return badges


def owner_assignee(view: dict[str, Any]) -> str:
    """``owner -> assignee`` line for a Drive view."""
    owner = view.get("owner", "?")
    assignee = view.get("assignee_creature_id") or f"({say('nobody')})"
    return f"{owner} -> {assignee}"


def next_wake(view: dict[str, Any]) -> str:
    """Human ``not_before`` summary for a waiting Drive, or ''."""
    raw = view.get("not_before")
    if not raw:
        return ""
    dt = _parse_dt(raw)
    if dt is None:
        return str(raw)
    now = datetime.now(timezone.utc)
    delta = (dt - now).total_seconds()
    if delta <= 0:
        return say("now")
    if delta < 60:
        return say("in {time}", time=f"{int(delta)}s")
    if delta < 3600:
        return say("in {time}", time=f"{int(delta // 60)}m")
    if delta < 86400:
        return say("in {time}", time=f"{int(delta // 3600)}h")
    return say("in {time}", time=f"{int(delta // 86400)}d")


def durability_label(view: dict[str, Any]) -> str:
    """Whether a Drive is kept with the session."""
    return say(str(view.get("durability") or "unknown"))


def scope_label(view: dict[str, Any]) -> str:
    """Whether a Drive belongs to one creature or to the whole graph."""
    scope = str(view.get("scope_type") or "unknown")
    of = {"graph": "whole graph", "creature": "of this creature"}
    return say(of.get(scope, scope))


def _parse_dt(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


__all__ = [
    "ACTIONS",
    "TERMINAL_STATUSES",
    "last_change",
    "last_change_at",
    "action_enabled",
    "durability_label",
    "enabled_actions",
    "next_wake",
    "owner_assignee",
    "project_view",
    "scope_label",
    "standing_label",
    "standing_meta",
    "status_meta",
    "warning_badges",
]
