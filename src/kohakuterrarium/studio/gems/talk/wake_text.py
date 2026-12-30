"""What a Gem reads when it wakes up."""

import re
from collections.abc import Iterable, Sequence
from functools import partial
from typing import Any

from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.gems.rhythm.plan import FIRST, LOOK, MORNING, WEEK
from kohakuterrarium.studio.gems.rhythm.times import local, say_rule, say_time, zone_of
from kohakuterrarium.studio.gems.talk.reasons import UNANSWERED
from kohakuterrarium.studio.gems.talk.ways import ANSWERS
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.studio.manage.record.entries import work_lines
from kohakuterrarium.studio.manage.record.work import WorkItem

LATE_S = 20 * 60
NEWS_SHOWN = 20
UNOPENED_SHOWN = 5
# Wakes for nothing in particular.
_FREE = {MORNING, LOOK}
_SHORTENED = """
Of what your tools returned at earlier wakes only the first lines are left above. What has
changed since you learn from what is there now, held against your notes, the history of the
project or the full text in search_history."""
_FIRST = """
This is the first time you are awake, and your user is probably looking at your page. They
read what you write as you write it, so begin with the hello, {language}, before your first
tool: in a sentence or two who you are and that you are there for them from now on.
When they have already told you one certain thing to do, begin with it now and do it.
Otherwise this wake is for getting to know each other: a short look around, only as much as
tells you who lives here and what they are at. Then turn to them: say in two or three
sentences what you noticed about them, and ask what would help them most, and how they like
to be called. End your turn there; they answer. What you noticed about the house can wait
for a later day. What they tell you of themselves goes into the book about them."""
_FREE_TIME = """
Nothing has come in, so the time is yours. Think of your user first: what will they meet
today and this week, what do they wait for, what did you promise, what helps to have ready
for it, like a letter, a route, a question asked in time? See to that. Then look around the
place, and tell them what is stuck there and what you would do. When there is nothing,
rest."""
_END = """
Your diary reaches nobody by itself. When you found what costs your user money, data or
work if they learn of it late, tell them now, once: with a card, or with kt_send.
Then end your turn with one or two sentences to them, {language}: only what is new to
them since your entry before, or in a few words that nothing is. Leave out what they know
already, what still waits on a card and every id."""
_WEEK = """
Your user reads the end of your turn as the look back at their week, {language}: in three
or four sentences what became better for them, what they decided, and what is still open,
also where you have said it before."""
_RESTS = """
Your user has you rest until {until} and calls you for this alone. Answer there; you
rest on after it, and everything else is for later."""
_LIST = "\nYour list:"
# From the list on, a text says how things stand and what to do at that moment.
_OF_ITS_MOMENT = re.compile(
    f"\n{_LIST}\n.*?(?:"
    + "|".join(re.escape(rules[-30:]) for rules in (_FIRST, _END, _WEEK))
    + ")",
    re.DOTALL,
)
_LEFT_OUT = "\n[Your list and what ran then are left out.]"
# By the tags of the page.
_NAMES = {
    "en": "English",
    "zh-TW": "Traditional Chinese",
    "zh-CN": "Simplified Chinese",
    "ja": "Japanese",
    "de": "German",
    "ko": "Korean",
}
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
    "overheard": "{creature} wrote there",
    "spoken_to": "{creature} wrote there; " + ANSWERS,
    UNANSWERED: "{creature} spoke to you there and has seen no answer: what you wrote is "
    'only in this conversation. Send them theirs with kt_send(to="{place}", text="..."). '
    "If you meant to stay silent, leave it so",
    "manager": "{creature}, who looks after this KT as you do, writes to you. If it asks "
    "for something, answer with kt_send to {creature}; else it expects nothing",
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
    held: Iterable[str] = (),
    shortened: bool = False,
    changed: Sequence[str] = (),
    looked_at: float | None = None,
    unopened: Sequence[str] = (),
    around: tuple[str, str] = ("", ""),
    others: Sequence[str] = (),
    book: Sequence[str] = (),
    language: str = "en",
    rests_until: float | None = None,
) -> str:
    """The text of one wake: time, why, what happened, and the list.

    ``since`` is when the earliest reason was due; ``states`` tells for a session
    file what its session does now; ``held`` says what of its words waits in KT.
    ``unopened`` are the results nobody opened yet, newest first. ``shortened``:
    of what its tools returned earlier only the first lines are left. ``around`` is
    what runs, and which sessions have something new since ``looked_at``; ``changed``
    tells the same of the projects, line by line. ``others`` has a line for each other
    manager with something in hand, ``book`` what the book about the user tells now.
    ``language`` is the one in which
    KT speaks to the user. ``rests_until`` is the end of a rest that goes on after this
    wake: the user called it into a room.
    """
    spoken = (
        f"in {_NAMES.get(language, language)} unless they write in another language"
    )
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
    if changed and looked_at is not None:
        at = say_time(looked_at, zone)
        lines += [f"\nCommitted or written in the projects since {at}, by whoever:"]
        lines += changed
    lines += held
    lines.append(_LIST)
    lines += work_lines(items, states, partial(say_rule, zone=zone)) or ["- empty"]
    runs, new = around
    if runs:
        lines += ["\nWhat runs now:", runs]
    if new:
        lines += ["\nSessions with something new since you last looked:", new]
    if others:
        lines += ["\nWhat the others here have in hand:", *others]
    lines += book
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
    if rests_until is not None:
        lines.append(_RESTS.format(until=say_time(rests_until, zone)))
    elif FIRST in reasons:
        lines.append(_FIRST.format(language=spoken))
    elif not news and _FREE.issuperset(reasons):
        lines.append(_FREE_TIME)
    else:
        lines.append(
            "\nNow do what is useful, as your instructions say. That can be nothing."
        )
    if FIRST not in reasons:
        end = _WEEK if WEEK in reasons else _END
        lines.append(end.format(language=spoken))
    return "\n".join(lines)


def shorter(text: str) -> str:
    """What stays of the text of an earlier wake: when, why, and what had happened."""
    if "You wake up." not in text:
        return text
    return _OF_ITS_MOMENT.sub(_LEFT_OUT, text)


def _news_line(entry: dict[str, Any]) -> str:
    kind = "hands_in" if entry.get("for_user") else entry["kind"]
    kind = "manager" if entry.get("manager") else kind
    if kind == "message" and entry.get("place"):
        kind = "spoken_to" if entry.get("asked_by") else "overheard"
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


__all__ = ["shorter", "wake_text"]
