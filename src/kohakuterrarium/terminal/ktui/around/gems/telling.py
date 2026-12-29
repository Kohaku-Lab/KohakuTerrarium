"""How a Gems stands and what it did, in words."""

from datetime import date, datetime, timedelta
from typing import Any

from kohakuterrarium.builtins.kt_ui.inline_text import inline_ui_text
from kohakuterrarium.studio.gems.words import trouble, why
from kohakuterrarium.studio.usage.report import money
from kohakuterrarium.terminal.ktui.around.gems.changed import changed_text
from kohakuterrarium.terminal.ktui.format import duration, literal, tokens
from kohakuterrarium.terminal.ktui.words import say

ELSEWHERE = "elsewhere"
_DEEDS = {
    "noted": "Noted: {what}",
    "finished": "Finished: {what}",
    "wrote": "Wrote to {where}: {what}",
    "answered": "Answered in {where}: {what}",
    "point": "Showed how: {what}",
}
_SESSIONS = ("started", "continued")


def day_name(day: date) -> str:
    """Today, tomorrow or yesterday, else the date."""
    away = (day - date.today()).days
    near = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(away)
    return say(near) if near else f"{day:%Y-%m-%d}"


def when(at: float) -> str:
    """The clock alone today, with the day before it on another one."""
    moment = datetime.fromtimestamp(at)
    clock = f"{moment:%H:%M}"
    if moment.date() == date.today():
        return clock
    return say("{day} {time}", day=day_name(moment.date()), time=clock)


def standing(gem: dict[str, Any]) -> str:
    """What it does now, or when it wakes next and why."""
    state, coming = gem["state"], gem.get("next_wake")
    if state == ELSEWHERE or coming is None:
        return say("In another KT")
    if state == "working":
        return say("Working")
    if gem.get("questions"):
        return say("waiting for you")
    if gem.get("trouble"):
        return say("Did not finish, tries again {when}", when=when(coming["at"]))
    if gem.get("rest_until"):
        return say("Rests until {when}", when=when(gem["rest_until"]))
    because = why(coming["why"])
    return say("Wakes {when} · {why}", when=when(coming["at"]), why=because)


def used_text(used: dict[str, Any]) -> str:
    """Tokens and money of its last days."""
    text = "Last {days} days, with the sessions it started: {tokens} tokens, {cost}"
    return say(
        text, days=used["days"], tokens=tokens(used["tokens"]), cost=money(used, say)
    )


def deed(did: dict[str, Any]) -> str:
    """One small thing it did."""
    where = did.get("title") or did.get("session") or ""
    what = str(did.get("text") or "")
    if words := _DEEDS.get(did["do"]):
        return say(words, what=what, where=where)
    if did["do"] == "set" and did.get("changes"):
        return say("Changed a setting: {what}", what=changed_text(did))
    if did["do"] == "set":
        return say("Changed a setting: {what}", what=what or did.get("name") or where)
    changed = " ".join(filter(None, (did["do"], did.get("place"))))
    return say("Changed in {where}: {what}", where=where, what=changed)


def sessions_of(entries: list[dict[str, Any]]) -> dict[str, str]:
    """What the sessions are called that it started or went on with, newest first, by id."""
    found: dict[str, str] = {}
    for entry in entries:
        for did in entry["did"]:
            if did["do"] in _SESSIONS and did.get("session"):
                found.setdefault(did["session"], did.get("title") or did["session"])
    return found


def is_quiet(entry: dict[str, Any]) -> bool:
    return bool(entry.get("nothing")) and not entry.get("error")


def diary_text(entries: list[dict[str, Any]], unopened: set[str]) -> str:
    """The wakes by day, newest first, as Markdown; those in a row that found nothing are
    one line."""
    lines: list[str] = []
    day, quiet = None, []

    def end_quiet() -> None:
        if quiet:
            lines.extend((_quiet(quiet), ""))
            quiet.clear()

    for entry in entries:
        started = datetime.fromtimestamp(entry["started"])
        if started.date() != day:
            end_quiet()
            day = started.date()
            lines.extend((f"## {day_name(day)}", ""))
        if is_quiet(entry):
            quiet.append(entry)
            continue
        end_quiet()
        lines.extend((*_wake(entry, unopened), ""))
    end_quiet()
    return "\n".join(lines).rstrip()


def _quiet(entries: list[dict[str, Any]]) -> str:
    """``entries`` newest first."""
    first, last = (f"{_clock(entries[at])}" for at in (-1, 0))
    if len(entries) == 1:
        return f"**{first}** {say('Woke, nothing to do.')}"
    text = say("Woke {n} times, nothing to do.", n=len(entries))
    return f"**{first}–{last}** {text}"


def _clock(entry: dict[str, Any]) -> str:
    return f"{datetime.fromtimestamp(entry['started']):%H:%M}"


def _wake(entry: dict[str, Any], unopened: set[str]) -> list[str]:
    reasons = " · ".join(dict.fromkeys(literal(why(one)) for one in entry["why"]))
    head = [f"**{_clock(entry)}**", reasons]
    if (took := _took(entry)) is not None:
        head.append(f"({took})")
    lines, told = [" ".join(head)], []
    for did in entry["did"]:
        if did["do"] == "told":
            new = f"**{say('New')}** " if did.get("result") in unopened else ""
            told.append(f"{new}{inline_ui_text(did.get('text') or '')}")
            told += [f"- `{path}`" for path in did.get("files") or ()]
    last = (
        []
        if entry.get("repeats") or not entry.get("said")
        else [inline_ui_text(entry["said"])]
    )
    for text in (*told, *last):
        lines += ["", text]
    if entry.get("outcome") == "interrupted":
        lines += ["", say("You stopped it.")]
    elif failed := entry.get("trouble"):
        lines += ["", f"! {literal(trouble(failed))}"]
    small = [f"◆ {name}" for name in sessions_of([entry]).values()]
    small += [
        deed(did) for did in entry["did"] if did["do"] not in ("told", *_SESSIONS)
    ]
    if small:
        lines += ["", *(f"- {literal(one)}" for one in dict.fromkeys(small))]
    return lines


def _took(entry: dict[str, Any]) -> str | None:
    """How long it was awake; None while it is, or for less than a minute."""
    ended = entry.get("ended")
    if not ended:
        return None
    took = timedelta(seconds=ended - entry["started"])
    return duration(took.total_seconds()) if took >= timedelta(minutes=1) else None


__all__ = [
    "ELSEWHERE",
    "day_name",
    "deed",
    "diary_text",
    "sessions_of",
    "standing",
    "used_text",
    "when",
]
