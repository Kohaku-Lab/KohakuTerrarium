"""What a Gem reads when it wakes up."""

from collections.abc import Iterable, Sequence
from datetime import tzinfo
from functools import partial
from typing import Any, NamedTuple

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.rhythm.plan import FIRST, LOOK, MORNING
from kohakuterrarium.studio.gems.rhythm.times import local, say_rule, say_time, zone_of
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.record.entries import work_lines
from kohakuterrarium.studio.manage.record.work import WorkItem

LATE_S = 20 * 60
NEWS_SHOWN = 20
UNOPENED_SHOWN = 5
FILES_SHOWN = 8
# Wakes for nothing in particular.
_FREE = {MORNING, LOOK}
_SHORTENED = """
Of what your tools returned at earlier wakes only the first lines are left above. What has
changed since you learn from what is there now, held against your notes, the history of the
project or the full text in search_history."""
_FIRST = """
This is your first wake, and your user is probably looking at your page. Look around and
do a first piece of work if there is one. End your turn with two or three sentences to
them, in the language they use: what you found here, by its name, and what comes next.
Where there is no project and no session yet, say nothing of what is missing and nothing
of KT's own records: say what you will do once there is something, and ask for one thing,
the folder of a project to begin with. They can write it into your list on that page."""
_HAPPENED = {
    "asks": "{creature} asks, answer with kt_send to {question}",
    "hands_in": "{creature} hands in {question} for the user to decide; what you send to "
    "it with kt_send is kept on its card",
    "ended": "{creature} has finished its turn",
    "failed": "{creature} has failed; kt_look shows how far it came",
    "interrupted": "the user interrupted {creature}",
    "stopped": "the user stopped the session",
    "gone": "the session ended with KT on its machine; a message resumes it there",
    "cut_off": "{creature} was at work when KT ended on its machine and is back without "
    "going on; a message has it go on",
    "message": "{creature} writes to you",
    "manager": "{creature}, who looks after this KT as you do, writes to you. If it asks "
    "for something, answer with kt_send to {creature}; else it expects nothing",
}


class Written(NamedTuple):
    """The files of one folder that were written since the last wake, newest first."""

    folder: str
    files: list[tuple[float, str]]


def wake_text(
    gem: Gem,
    *,
    now: float,
    reasons: list[str],
    since: float | None,
    news: list[dict[str, Any]],
    items: Iterable[WorkItem],
    states: dict[str, str],
    held: Iterable[str] = (),
    shortened: bool = False,
    written: Iterable[Written] = (),
    unopened: Sequence[str] = (),
    around: tuple[str, str] = ("", ""),
) -> str:
    """The text of one wake: time, why, what happened, and the list.

    ``since`` is when the earliest reason was due; ``states`` tells for a session
    file what its session does now; ``held`` says what of its words waits in KT.
    ``unopened`` are the results nobody opened yet, newest first. ``shortened``:
    of what its tools returned earlier only the first lines are left. ``written``
    tells what became of the folders it looks after. ``around`` is what runs, and
    which sessions have something new since the last finished wake.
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
    if told := [_written_line(one, zone) for one in written]:
        lines += ["\nFiles written since your last wake, by whoever:", *told]
    lines += held
    lines.append("\nYour list:")
    lines += work_lines(items, states, partial(say_rule, zone=zone)) or ["- empty"]
    runs, new = around
    if runs:
        lines += ["\nWhat runs now:", runs]
    if new:
        lines += ["\nSessions with something new since you last looked:", new]
    if unopened:
        lines.append(
            "\nYour user has these results and, as far as KT knows, has not opened them "
            "yet. Do not tell them again, and do not wait for an answer:"
        )
        lines += [f'- "{cut(text, 160)}"' for text in unopened[:UNOPENED_SHOWN]]
        if len(unopened) > UNOPENED_SHOWN:
            lines.append(f"- and {len(unopened) - UNOPENED_SHOWN} older ones")
    if shortened:
        lines.append(_SHORTENED)
    if FIRST in reasons:
        lines.append(_FIRST)
    elif not news and _FREE.issuperset(reasons):
        lines.append(
            "\nNothing has come in, so this time is your own. Look closely at one part of "
            "a project you have not been through yet; your memory says which you have. "
            "When there is none left and nothing changed, end your turn with one short "
            "sentence to your user."
        )
    else:
        lines.append(
            "\nNow do what is useful, as your instructions say. If nothing is, end your "
            "turn with one short sentence to your user."
        )
    return "\n".join(lines)


def _written_line(one: Written, zone: tzinfo | None) -> str:
    files = [
        f"{name} ({local(at, zone):%m-%d %H:%M})"
        for at, name in one.files[:FILES_SHOWN]
    ]
    if len(one.files) > FILES_SHOWN:
        files.append(f"{len(one.files) - FILES_SHOWN} more")
    return f"- {one.folder}: {', '.join(files) or 'none'}"


def _news_line(entry: dict[str, Any]) -> str:
    kind = "hands_in" if entry.get("for_user") else entry["kind"]
    kind = "manager" if entry.get("manager") else kind
    what = _HAPPENED[kind].format_map({"question": "", **entry})
    where = (
        f'{entry["session"]} "{cut(entry["title"], 60)}": ' if entry["title"] else ""
    )
    if entry.get("place"):
        where = f"{entry['place']}: "
    text = f' > "{entry["text"]}"' if entry.get("text") else ""
    choices = entry.get("choices")
    options = f" [{' | '.join(choices)}]" if choices else ""
    return f"- {where}{what}{text}{options}"


__all__ = ["Written", "wake_text"]
