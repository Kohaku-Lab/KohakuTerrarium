"""Record widget events for :class:`SessionOutput`."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.model import split_version_id
from kohakuterrarium.session.pearls.record import EVENT_TYPE, is_deletion
from kohakuterrarium.session.resume.checkpoint import verified_text_checkpoint

# Display-only legacy kinds were never part of the session history.
UNRECORDED_RENDERERS = frozenset({"kt.progress", "kt.notification"})
MAX_UNRECORDED = 1024


def close_left_open(store: Any, agent_name: str, waited_for: Collection[str]) -> None:
    """Record the end of every question whose process ended while it was open.

    One of ``ask`` stays open; only the call that waited for it is gone.

    ``waited_for`` are those that somebody still waits for (requires blocking).
    """
    if verified_text_checkpoint(store, agent_name) is not None:
        # The session ended with a finished turn of text alone.
        return
    for question_id in store.open_questions(agent_name):
        if question_id in waited_for:
            continue
        if split_version_id(question_id):
            patch = {"awaiting": False, "left_open": True}
            data = {"widget_id": question_id, "patch": patch}
            store.append_event(agent_name, "widget_update", data)
        else:
            data = {"widget_id": question_id, "reason": "cancelled"}
            store.append_event(agent_name, "widget_close", data)


def nothing_open(store: Any, agent_name: str) -> bool:
    """Whether the session is known to hold no open question, without its events."""
    return (
        verified_text_checkpoint(store, agent_name) is not None
        and not store.open_questions_noted().get(agent_name)
        and not store.forked_at()
    )


class SessionWidgetsMixin:
    """Persist widget opens, updates, state, messages, closes, inline-UI state and pearls."""

    _unrecorded_widgets: dict[str, None]
    # Turn and branch of the row of each widget that may still be closed.
    _widget_places: dict[str, tuple[int | None, int | None]]

    def _close_questions_left_open(self) -> None:
        recorded = getattr(self._store, "event_sequence", None)
        if recorded is None or not recorded(self._event_key_prefix):
            return
        if getattr(self._store, "_readonly", False):
            return
        router = getattr(self._agent, "output_router", None)
        widgets = getattr(router, "widgets", None)
        waited_for = getattr(widgets, "waited_for", set)()
        self._submit_store_write(
            close_left_open, self._store, self._event_key_prefix, waited_for
        )
        if (questions := getattr(widgets, "questions", None)) is not None:
            questions.begin(nothing_open(self._store, self._event_key_prefix))

    async def on_widget(self, event: OutputEvent) -> None:
        if not self._capture_activity:
            return
        payload = event.payload
        match event.type:
            case "widget" if event.update_target is None:
                if payload.get("renderer") in UNRECORDED_RENDERERS:
                    self._unrecorded_widgets[event.id] = None
                    while len(self._unrecorded_widgets) > MAX_UNRECORDED:
                        self._unrecorded_widgets.pop(
                            next(iter(self._unrecorded_widgets))
                        )
                    return
                self._widget_places[event.id] = self._current_turn_branch("widget")
                self._record(
                    "widget",
                    {
                        "widget_id": event.id,
                        "renderer": payload.get("renderer"),
                        "version": payload.get("version", 1),
                        "surface": event.surface,
                        "interactive": bool(event.interactive),
                        "title": payload.get("title", ""),
                        "spec": payload.get("spec"),
                        "state": dict(payload.get("state") or {}),
                        "fallback": payload.get("fallback", ""),
                        "routing": payload.get("routing", "agent"),
                        **({"asks": True} if payload.get("asks") else {}),
                    },
                )
            case "widget" if set(payload) == {"awaiting"}:
                return
            case "widget" if event.update_target not in self._unrecorded_widgets:
                self._record(
                    "widget_update",
                    {"widget_id": event.update_target, "patch": dict(payload)},
                )
            case "widget_state":
                self._record(
                    "widget_state",
                    {
                        "widget_id": event.update_target,
                        "state": dict(payload.get("state") or {}),
                    },
                )
            case "widget_message":
                self._record(
                    "widget_message",
                    {
                        "widget_id": event.update_target,
                        "name": payload.get("name"),
                        "data": payload.get("data"),
                        "origin": payload.get("origin"),
                        "routed_to": payload.get("routed_to"),
                    },
                )
            case "widget_close":
                self.on_widget_close(event)
            case "inline_ui_state":
                self._record("inline_ui_state", dict(payload))
            case kind if kind == EVENT_TYPE:
                # A deletion belongs to no turn, so that it counts in every branch.
                in_turn = not is_deletion(payload)
                self._record(EVENT_TYPE, dict(payload), in_turn=in_turn)

    def on_widget_close(self, event: OutputEvent) -> None:
        """Record a close, with the reason a question ended.

        One in a later turn than its widget belongs to no turn, so that it
        counts in every branch that shows the widget.
        """
        if not self._capture_activity:
            return
        widget_id = event.update_target
        if widget_id in self._unrecorded_widgets:
            self._unrecorded_widgets.pop(widget_id, None)
            return
        opened_at = self._widget_places.pop(widget_id, None)
        self._record(
            "widget_close",
            {"widget_id": widget_id, **dict(event.payload)},
            in_turn=opened_at == self._current_turn_branch("widget_close"),
        )
