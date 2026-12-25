"""The saved sessions of a folder in which something was said, for a terminal."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from kohakuterrarium.session.search.query import searched_words
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.said.collect import collect_said
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long sessions are read before the next answer.
_ROUND_SECONDS = 0.3
# Answers in a row with as many sessions left: a long one is still read, or none can be.
PATIENCE = 20


@dataclass(frozen=True)
class SaidPlaces:
    """``parts`` has, by the name of a session file, the part of what was said with the words;
    "" for sessions of long ago when there are many.

    ``unread`` sessions are read next, before the following answer.
    """

    parts: dict[str, str] = field(default_factory=dict)
    unread: int = 0


def find_said(folder: Path, query: str) -> Iterator[SaidPlaces]:
    """The session files of ``folder`` in which each word of ``query`` was said.

    The first answer is from what is read already, each further one comes after reading
    more of the sessions, until none is left. The iterator blocks.
    """
    if not searched_words(query):
        yield SaidPlaces()
        return
    try:
        index = get_session_index_default(folder)
        joined = JoinedIndex((index, None))
        left, same = collect_said(joined, seconds=0), 0
        while left and same < PATIENCE:
            yield SaidPlaces(index.said_with(query), left)
            before, left = left, collect_said(joined, seconds=_ROUND_SECONDS)
            same = same + 1 if left >= before else 0
        yield SaidPlaces(index.said_with(query))
    except Exception as error:  # noqa: BLE001 - titles and names are found without it
        logger.warning("What was said not searched", error=str(error), exc_info=True)
        yield SaidPlaces()


__all__ = ["PATIENCE", "SaidPlaces", "find_said"]
