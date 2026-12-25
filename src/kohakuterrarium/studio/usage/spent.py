"""What all sessions of an account used in the last days."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.cost import add_cost, no_cost
from kohakuterrarium.session.repair.damage import shows_damage
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.session_index.only import is_studios
from kohakuterrarium.studio.usage.recorded import Used, recorded_in, starter_in
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Sum:
    """Tokens, pictures and videos added up, with their cost."""

    tokens_in: int = 0
    tokens_out: int = 0
    cached: int = 0
    cost: dict[str, float] = field(default_factory=no_cost)

    def add(self, used: Used) -> None:
        self.tokens_in += used.tokens_in
        self.tokens_out += used.tokens_out
        self.cached += used.cached
        add_cost(self.cost, used.costs)

    def join(self, other: "Sum") -> None:
        self.tokens_in += other.tokens_in
        self.tokens_out += other.tokens_out
        self.cached += other.cached
        add_cost(self.cost, other.cost)

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    @property
    def size(self) -> tuple[float, ...]:
        """What sums are ordered by: money, then tokens, then pictures and videos."""
        made = self.cost["pictures"] + self.cost["videos"]
        return self.cost["cost_usd"], self.tokens, made


@dataclass(frozen=True)
class Session:
    """A session as its use is listed; all those of Studio are :data:`STUDIOS`."""

    # Empty for one that stands for several.
    name: str
    title: str
    started_by: str = ""
    summary: str = ""


# What raising creatures used is one line, whatever conversations it took.
STUDIOS = Session("", "Studio")


@dataclass
class Spent:
    """What was used since ``since``; ``unread`` sessions could not be opened.

    A damaged one is not among them: it has no use to tell.
    """

    since: datetime
    rows: list[tuple[Session, Used]] = field(default_factory=list)
    unread: int = 0

    def by(self, key: Callable[[Session, Used], Any]) -> list[tuple[Any, Sum]]:
        """Sums per ``key``, the largest first."""
        sums: dict[Any, Sum] = {}
        for session, used in self.rows:
            sums.setdefault(key(session, used), Sum()).add(used)
        return sorted(sums.items(), key=lambda one: one[1].size, reverse=True)

    def total(self, since: datetime | None = None) -> Sum:
        """The sum of all, or of what was used from ``since`` on."""
        out = Sum()
        start = since.timestamp() if since else 0
        for _, used in self.rows:
            if used.at >= start:
                out.add(used)
        return out


def start_of_day(now: datetime, days_ago: int = 0) -> datetime:
    """Midnight of the day ``days_ago`` before ``now``, by the clock of this computer."""
    day = (now - timedelta(days=days_ago)).date()
    return datetime(day.year, day.month, day.day).astimezone()


def spent(
    session_dirs: Iterable[Path],
    now: datetime,
    days: int = 7,
    owners: Mapping[Path, str] | None = None,
    started_by: str = "",
) -> Spent:
    """What the sessions of these folders used today and on the days before it.

    Of a folder in ``owners`` only the sessions of that owner count. ``started_by`` is
    the id of a Gems or agent: only its own session and those it started count.
    """
    out = Spent(since=start_of_day(now, days - 1))
    start = out.since.timestamp()
    rows = []
    for folder in session_dirs:
        index = current_index(folder)
        owner = (owners or {}).get(folder)
        rows += [
            (row, index)
            for row in index.matching(every_file=True)
            if row.get("file_mtime", 0) >= start
            and (owner is None or owner in (row.get("owners") or ()))
        ]
    # The latest session comes first and keeps what others are copies of.
    rows.sort(key=lambda one: one[0].get("last_active") or "", reverse=True)
    marks: set[tuple[Any, ...]] = set()
    for row, index in rows:
        path = index.path_of(row["filename"])
        if not path.is_file():
            continue
        try:
            if started_by and starter_in(path, index) != started_by:
                continue
            found = recorded_in(path, index)
        except Exception as exc:  # noqa: BLE001 - the other sessions still count
            if row.get("damage") or shows_damage(exc):
                continue
            logger.warning(
                "The use of a session is unreadable", path=str(path), error=str(exc)
            )
            out.unread += 1
            continue
        title = row.get("title") or row.get("preview") or ""
        about = row.get("summary") or ""
        session = Session(row["name"], title, found.started_by, about)
        session = STUDIOS if is_studios(row) else session
        # Somebody else has used what is older in a copy they gave.
        since = max(start, (row.get("given") or {}).get("at", 0))
        out.rows += [(session, used) for used in _new(found.rows, since, marks)]
    return out


def _new(found: Iterable[Used], start: float, marks: set) -> Iterable[Used]:
    """What is not older than ``start`` and in no file before this one."""
    fresh = [used for used in found if used.at >= start and used.mark not in marks]
    marks.update(used.mark for used in fresh)
    return fresh


def spent_in(
    folders: Iterable[tuple[Path, str | None]], now: datetime, days: int
) -> Spent:
    """As :func:`spent`, for session folders with the owner whose sessions count, None
    for all."""
    folders = list(folders)
    owners = {folder: owner for folder, owner in folders if owner is not None}
    return spent([folder for folder, _ in folders], now, days, owners)


def used_since(
    folders: Iterable[tuple[Path, str | None]],
    since: datetime,
    now: datetime,
    most_days: int,
) -> dict[str, Any]:
    """Tokens and cost from ``since`` on, in total and by session.

    The sessions of Studio are one, without a ``name``. It goes back ``most_days`` days at most.
    """
    since = max(since, start_of_day(now, most_days - 1))
    days = (now.date() - since.astimezone(now.tzinfo).date()).days + 1
    found = spent_in(folders, now, max(1, days))
    start = since.timestamp()
    found.rows = [(session, used) for session, used in found.rows if used.at >= start]
    total = found.total()
    return {
        "since": since.isoformat(),
        "tokens": total.tokens,
        **total.cost,
        "sessions": [
            {
                "name": session.name,
                "title": session.title,
                "summary": session.summary,
                "tokens": one.tokens,
                **one.cost,
            }
            for session, one in found.by(lambda session, _: session)
        ],
        "unread": found.unread,
    }


__all__ = [
    "STUDIOS",
    "Session",
    "Spent",
    "Sum",
    "spent",
    "spent_in",
    "start_of_day",
    "used_since",
]
