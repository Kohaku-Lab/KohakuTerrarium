"""What a Gem reads when it wakes up."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.record.work import WorkItem
from kohakuterrarium.studio.gems.rhythm.times import local, say_rule, say_time, zone_of
from kohakuterrarium.studio.manage.look import cut

LATE_S = 20 * 60
NEWS_SHOWN = 20
ITEMS_SHOWN = 40
_HAPPENED = {
    "asks": "{creature} asks, answer with kt_send to {question}",
    "ended": "{creature} has finished its turn",
    "failed": "{creature} has failed; kt_look shows how far it came",
    "interrupted": "the user interrupted {creature}",
    "stopped": "the user stopped the session",
    "message": "{creature} writes to you",
}


def wake_text(
    gem: Gem,
    *,
    now: float,
    reasons: list[str],
    since: float | None,
    news: list[dict[str, Any]],
    items: Iterable[WorkItem],
    states: dict[str, str],
) -> str:
    """The text of one wake: time, why, what happened, and the list.

    ``since`` is when the earliest reason was due; ``states`` tells for a session
    file what its session does now.
    """
    zone = zone_of(gem.settings.timezone)
    moment = local(now, zone)
    lines = [f"You wake up. It is {moment:%A}, {moment:%Y-%m-%d %H:%M}."]
    lines += [f"Why: {reason}" for reason in dict.fromkeys(reasons)]
    if since is not None and now - since > LATE_S:
        lines.append(
            f"This was due at {say_time(since, zone)}; KT was not running, or you "
            "were busy or resting."
        )
    if gem.state.error:
        lines.append(f"The wake before did not finish: {gem.state.error}")
    if news:
        lines.append("\nWhat happened (texts are quoted from the sessions):")
        if len(news) > NEWS_SHOWN:
            lines.append(f"- {len(news) - NEWS_SHOWN} earlier events are left out")
        lines += [_news_line(entry) for entry in news[-NEWS_SHOWN:]]
    lines.append("\nYour list:")
    lines += work_lines(items, states, zone) or ["- empty"]
    lines.append(
        "\nNow do what is useful, as your instructions say. If nothing is, end your "
        "turn with one short sentence."
    )
    return "\n".join(lines)


def _news_line(entry: dict[str, Any]) -> str:
    what = _HAPPENED[entry["kind"]].format_map({"question": "", **entry})
    where = (
        f'{entry["session"]} "{cut(entry["title"], 60)}": ' if entry["title"] else ""
    )
    text = f' > "{entry["text"]}"' if entry.get("text") else ""
    choices = entry.get("choices")
    options = f" [{' | '.join(choices)}]" if choices else ""
    return f"- {where}{what}{text}{options}"


def work_lines(
    items: Iterable[WorkItem], states: dict[str, str], zone: Any
) -> list[str]:
    """The open entries of a list, one line each."""
    items = [item for item in items if item.is_open]
    lines = []
    for item in items[-ITEMS_SHOWN:]:
        line = f"- {item.id} [{item.state}] {cut(item.what)}"
        if item.source == "user":
            line += " (from the user)"
        if item.note:
            line += f" | {cut(item.note)}"
        if item.session_path:
            line += f" | session {item.session}: "
            line += states.get(item.session_path, "not running")
        if item.wake:
            line += f" | wakes you {say_rule(item.wake, zone)}"
        lines.append(line)
    if len(items) > ITEMS_SHOWN:
        lines.append(f"- {len(items) - ITEMS_SHOWN} older entries are left out")
    return lines


__all__ = ["wake_text", "work_lines"]
