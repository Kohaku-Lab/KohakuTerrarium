"""Text an agent in persistent mode is given: its instructions and the runtime hint."""

from datetime import datetime
from typing import Any

from kohakuterrarium.builtins.command_words import ENGLISH, Say
from kohakuterrarium.builtins.plugins.persistent.state import (
    CONFIRM,
    FALLBACK,
    PersistentState,
    Wake,
)

INSTRUCTIONS = (
    "## Persistent mode\n\n"
    "Persistent mode is on: the user wants this task carried through to the end "
    "without waiting for them. Keep working across turns until it is finished "
    "or only the user can unblock it. There is no time or turn limit.\n\n"
    "- To come back later (a build, a deploy, a long job, a rate limit), call "
    "`wake_later` with the delay and what to check, then end the turn. Several "
    "wakes can be pending at once.\n"
    "- A wake message states the time, how long you have been on the task and "
    "what is still pending. Use it to judge whether something is stuck: a job "
    "that stopped making progress is yours to stop and replace.\n"
    "- When a turn ends with no wake scheduled and no background job running, "
    "you are asked once whether the task is finished. Say that it is, or "
    "continue."
)


def duration(seconds: float) -> str:
    """A span as ``45s``, ``12m``, ``2h 05m`` or ``3d 04h``."""
    total = max(0, int(seconds))
    if total < 60:
        return f"{total}s"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes:02d}m"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours:02d}h"


def clock_time(timestamp: float) -> str:
    """A timestamp as local date, time and UTC offset."""
    return (
        datetime.fromtimestamp(timestamp).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    )


def _wake_line(wake: Wake, now: float, say: Say = ENGLISH) -> str:
    left = wake.due - now
    time = duration(abs(left))
    when = (
        say("in {time}", time=time) if left >= 0 else say("{time} overdue", time=time)
    )
    note = f': "{wake.note}"' if wake.note else ""
    return f"- {clock_time(wake.due)} ({when}){note}"


def runtime_hint(state: PersistentState, jobs: list[Any], now: float) -> str:
    """Where the task stands: the time, time spent, pending wakes and running jobs."""
    lines = [f"Now: {clock_time(now)}"]
    if state.since:
        lines.append(f"In persistent mode for: {duration(now - state.since)}")
    if state.last_turn_end:
        lines.append(
            f"Since your last turn ended: {duration(now - state.last_turn_end)}"
        )
    if state.wakes:
        lines.append("Pending wakes:")
        lines.extend(
            _wake_line(wake, now) for wake in sorted(state.wakes, key=lambda w: w.due)
        )
    else:
        lines.append("Pending wakes: none")
    if jobs:
        lines.append("Running background jobs:")
        lines.extend(
            f"- {job.job_id} ({job.type_name}): running for {duration(job.duration)}"
            for job in jobs
        )
    else:
        lines.append("Running background jobs: none")
    return "\n".join(lines)


def wake_message(
    kind: str,
    due: list[Wake],
    state: PersistentState,
    jobs: list[Any],
    now: float,
    fallback_s: float,
) -> str:
    """The message a wake delivers: what woke the agent, then the runtime hint."""
    match kind:
        case "confirm":
            head = (
                "Persistent mode: your last turn ended with no wake scheduled and "
                "no background job running. If the task is finished, or only the "
                "user can unblock it, say so in one line and stop. Otherwise "
                "continue now, or schedule a wake with wake_later."
            )
        case "fallback":
            head = (
                f"Persistent mode: {duration(fallback_s)} passed with no wake "
                "scheduled. Check that the background work is still making "
                "progress; stop and replace anything that is stuck."
            )
        case _:
            head = "Persistent mode: a wake you scheduled is due.\n" + "\n".join(
                _wake_line(wake, now) for wake in due
            )
    return f"{head}\n\n{runtime_hint(state, jobs, now)}"


def status_text(state: PersistentState, now: float, say: Say = ENGLISH) -> str:
    """One paragraph for the user on the mode's current state."""
    if not state.on:
        return say("Persistent mode is off.")
    parts = [
        say("Persistent mode is on (for {time}).", time=duration(now - state.since))
    ]
    if state.paused:
        parts.append(say("Paused until your next message."))
    if state.wakes:
        parts.append(
            say.many(len(state.wakes), "{n} wake pending:", "{n} wakes pending:")
        )
        parts.extend(
            _wake_line(wake, now, say)
            for wake in sorted(state.wakes, key=lambda w: w.due)
        )
    elif state.check_kind == FALLBACK:
        left = state.check_due - now
        parts.append(
            say("Next check in {time}.", time=duration(left))
            if left > 0
            else say("Next check now.")
        )
    elif state.check_kind == CONFIRM:
        parts.append(say("About to ask the agent whether the task is finished."))
    else:
        parts.append(say("Nothing is scheduled."))
    return "\n".join(parts)
