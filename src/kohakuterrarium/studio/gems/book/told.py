"""The book about the user in words, for the Gems that read it."""

from collections.abc import Collection, Iterable
from datetime import date, timedelta, tzinfo
from typing import Any

from kohakuterrarium.studio.gems.book.model import PORTRAIT, Line, Page
from kohakuterrarium.studio.gems.rhythm.times import local

PORTRAIT_CHARS = 1500
TITLES = 60
NEWS_SHOWN = 8
YOUR_USER = "your user"
# How the page that says who the user is is called, by the language of KT.
PORTRAIT_TITLES = {
    "en": "Who you are",
    "zh-TW": "你是怎樣的人",
    "zh-CN": "你是怎样的人",
    "ja": "あなたについて",
    "ko": "당신에 대해",
    "de": "Wer du bist",
}
HEAD = "## What you know of your user"
_NOTHING = (
    "Nothing stands in the book about them yet. What you learn of them goes there, with "
    "`kt_book`."
)


def always_in_view(pages: Iterable[Page]) -> str:
    """The portrait and the names of all other pages, as a part of the system prompt."""
    portrait, others = [], []
    for page in pages:
        if page.id == PORTRAIT:
            portrait = page.shown
        elif lines := page.shown:
            others.append((max(line.at for line in lines), page.title))
    if not portrait and not others:
        return f"{HEAD}\n\n{_NOTHING}"
    said, room = [], PORTRAIT_CHARS
    for line in reversed(portrait):
        room -= len(line.text)
        if room < 0:
            said.append("- (kt_book page='portrait' has more)")
            break
        said.append(f"- {line.text} ({line.id})")
    parts = ["\n".join(reversed(said))] if said else []
    if others:
        # Those written last are the ones a long list keeps; the order holds still.
        kept = sorted(sorted(others)[-TITLES:], key=lambda one: one[1].casefold())
        names = "; ".join(title for _at, title in kept)
        more = len(others) - len(kept)
        names += f"; and {more} more" if more else ""
        parts.append(f"Pages of the book about them, which `kt_book` opens: {names}.")
    return "\n\n".join([HEAD, *parts])


def whole(pages: Iterable[Page]) -> str:
    """Every line of every page, each with its page and its day."""
    return "\n".join(
        f"- {page.title}: {_said(line)}" if page.title else f"- {_said(line)}"
        for page in pages
        for line in page.shown
    )


def _said(line: Line) -> str:
    return f"{line.text} (due {line.due})" if line.due else line.text


def page_text(page: Page, zone: tzinfo | None) -> str:
    """All lines of a page, with what the last change of each took away."""
    lines = [f"{page.title or 'Who they are'}:"]
    for line in page.shown:
        day = f"{local(line.at, zone):%Y-%m-%d}"
        due = f", due {line.due}" if line.due else ""
        said = f"- {line.id}: {line.text} ({writer(line.by)}, {day}{due})"
        if line.before:
            said += f' [before: "{line.before[-1]["text"]}"]'
        lines.append(said)
    return "\n".join(lines)


def writer(by: dict[str, str] | None) -> str:
    return by["name"] if by else YOUR_USER


def coming(
    pages: Iterable[Page], reader: str, others: Collection[str], today: date
) -> list[tuple[str, str]]:
    """The lines whose day comes soon: a mark for each time to tell it, and its words.

    Each has one reader: the Gems that wrote it, else the first of the ids ``others``
    and ``reader``.
    """
    ids = {reader, *others}
    found = []
    for page in pages:
        for line in page.shown:
            day = line.next_due(today)
            if day is None or day - today > timedelta(days=line.ahead):
                continue
            wrote = (line.by or {}).get("id")
            if reader != (wrote if wrote in ids else min(ids)):
                continue
            when = {0: "today", 1: "tomorrow"}.get(
                (day - today).days, f"in {(day - today).days} days"
            )
            mark = f"{line.id} {day} {'day' if day == today else 'before'}"
            about = f"{page.title}: " if page.title else ""
            words = f"- {when}, {day:%A} {day}: {about}{line.text} ({line.id})"
            found.append((day, mark, words))
    return [(mark, words) for _day, mark, words in sorted(found)]


def news(pages: Iterable[Page], reader: str, since: float) -> list[str]:
    """What others wrote, changed or took out since then, oldest first."""
    found: list[tuple[float, str]] = []
    for page in pages:
        about = page.title or "who they are"
        for line in page.lines:
            by, at, says = line.by, line.at, _quoted(line.text, line.due)
            if line.removed is not None:
                by, at, says = line.removed_by, line.removed, f"took out {says}"
            elif line.before:
                was = line.before[-1]
                says = f"{says} instead of {_quoted(was['text'], was['due'])}"
            if at >= since and (by or {}).get("id") != reader:
                found.append((at, f"- {writer(by)}, {about}: {says}"))
    lines = [said for _at, said in sorted(found)]
    more = len(lines) - NEWS_SHOWN
    return [f"- {more} earlier ones", *lines[-NEWS_SHOWN:]] if more > 0 else lines


def _quoted(text: str, due: str) -> str:
    return f'"{text}"' + (f" (due {due})" if due else "")


def view(
    pages: Iterable[Page], names: dict[str, str], portrait: str, live: dict[str, Any]
) -> list[dict[str, Any]]:
    """The pages for a client. ``names`` are those the Gems have now, ``portrait`` is the
    title of that page, ``live`` has the running sessions by their file."""
    return [
        {
            "id": page.id,
            "title": page.title or portrait,
            "lines": [line_view(line, names, live) for line in page.shown],
        }
        for page in sorted(pages, key=lambda one: one.id != PORTRAIT)
        if page.shown
    ]


def line_view(
    line: Line, names: dict[str, str], live: dict[str, Any]
) -> dict[str, Any]:
    by = line.by and {**line.by, "name": names.get(line.by["id"], line.by["name"])}
    source = None
    if line.source is not None:
        title = line.source["title"]
        if line.by and title == line.by["name"]:
            title = by["name"]
        running = live.get(line.source["path"], "")
        source = {"session": line.source["name"], "title": title, "live": running}
    return {
        "id": line.id,
        "text": line.text,
        "at": line.at,
        "by": by,
        "from": source,
        "due": line.due,
        "earlier": bool(line.before),
        "before": _said_before(line),
    }


def _said_before(line: Line) -> dict[str, str] | None:
    """What the last change of a line took away."""
    if not line.before:
        return None
    return {key: line.before[-1][key] for key in ("text", "due")}


__all__ = [
    "HEAD",
    "PORTRAIT_TITLES",
    "always_in_view",
    "coming",
    "line_view",
    "news",
    "page_text",
    "view",
    "whole",
    "writer",
]
