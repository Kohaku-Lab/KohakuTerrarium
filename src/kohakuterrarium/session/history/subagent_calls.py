"""Calls of sub-agents as the model made them: calls of a function like any other."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.session.history.told import JOB_TOLD

_KINDS = {"subagent_call": "tool_call", "subagent_result": "tool_result"}


def as_function_calls(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``events`` where each sub-agent stands as the call and the result of a function.

    The way to read a log for the model. Pages, which draw a sub-agent as one, read
    the events as they are.
    """
    if not any(event.get("type") in _KINDS for event in events):
        return events
    answered = {
        job: event["tool_call_id"]
        for event in events
        if event.get("type") == JOB_TOLD and event.get("tool_call_id")
        for job in (*event["jobs"], *event["running"])
    }
    announced = _announced_ids(events)
    shown = []
    for event in events:
        if (kind := _KINDS.get(event.get("type") or "")) is None:
            shown.append(event)
            continue
        event = {**event, "type": kind, "call_id": event.get("job_id") or ""}
        if kind == "tool_call":
            event.setdefault("args", {"task": event.get("task") or ""})
        if kind == "tool_call" and not event.get("tool_call_id"):
            waiting = announced.get(_place(event), {}).get(event.get("name"))
            if event["call_id"] in answered:
                event["tool_call_id"] = answered[event["call_id"]]
            elif waiting:
                event["tool_call_id"] = waiting.pop(0)
        shown.append(event)
    return shown


def _announced_ids(
    events: Iterable[dict[str, Any]],
) -> dict[tuple[Any, Any], dict[str, list[str]]]:
    """The ids that answers of the model gave to calls and that no call event names.

    By turn and branch, then by the name of the function, in the order of the answers.
    """
    found: dict[tuple[Any, Any], dict[str, list[str]]] = {}
    named = {
        str(event["tool_call_id"]) for event in events if event.get("tool_call_id")
    }
    for event in events:
        answer = event if event.get("tool_calls") else event.get("message")
        calls = answer.get("tool_calls") if isinstance(answer, dict) else ()
        for call in calls or ():
            if not isinstance(call, dict) or not call.get("id"):
                continue
            identity = str(call["id"])
            if identity in named:
                continue
            named.add(identity)
            name = (call.get("function") or {}).get("name") or ""
            found.setdefault(_place(event), {}).setdefault(name, []).append(identity)
    return found


def _place(event: dict[str, Any]) -> tuple[Any, Any]:
    return event.get("turn_index"), event.get("branch_id")


__all__ = ["as_function_calls"]
