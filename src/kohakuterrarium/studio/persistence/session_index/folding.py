"""List several saved sessions as one: those merged into it, those of its team, and those
that were removed from it on other machines."""

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from kohakuterrarium.hypha.place import files_node
from kohakuterrarium.session import run_state
from kohakuterrarium.session.resume.joined import home_of
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.persistence.teams.teams import belongs_to, team_of

Row = dict[str, Any]
Place = tuple[str, str]

# Where the sessions a listed row stands for were, for project filters and counts.
PLACES = "_places"
# The rows of the sessions of a team, each on a machine of its own.
PARTS = "parts"
# How well a row answers a search; more is better.
SCORE = "_fts_score"
# Where in the session the words of a search were said, a ``SaidHit`` for each word.
SAID = "_said"

_PART_KEYS = (
    "name",
    "node_id",
    "place",
    "pwd",
    "agents",
    "status",
    "lifecycle",
    "merged_into",
)
# What a list says about the talk of a session: all of it is that of one creature.
_TALK = ("last_user", "last_reply", "turn_count")
_ORIGIN = ("node_id", "place", "pwd", "config_path", "config_type", "created_at")


def fold(rows: Iterable[Row], every: Iterable[Row]) -> list[Row]:
    """``rows`` with each session replaced by the one it is listed as, once.

    A session that was merged is listed as the one it went into, when that is there;
    a team as one row, in which those that were removed from it are found too. ``every``
    is all rows of the index. The first row of several for one session gives the score.
    """
    by_name = _named(every)
    teams = _teams(by_name)
    homes = {name: _listed_as(name, by_name, teams) for name in by_name}
    places: dict[str, list[Place]] = {}
    removed: dict[str, list[Row]] = {}
    for name, row in by_name.items():
        if _is_removed(name, row, homes):
            removed.setdefault(homes[name], []).append(row)
            continue
        if _gives_place(name, by_name, teams):
            places.setdefault(homes[name], []).append(place_of_row(row))
    listed: dict[str, Row] = {}
    for row in rows:
        name = str(row.get("name") or "")
        home = homes.get(name, name)
        if home not in listed:
            shown = row if home == name else by_name[home]
            if len(team := teams.get(home, ())) > 1:
                shown = _one_row([by_name[one] for one in team])
            if home in removed:
                shown = _with_removed(shown, removed[home])
            score = {key: row[key] for key in (SCORE, SAID) if key in row}
            where = places.get(home) or [place_of_row(row)]
            listed[home] = {**shown, **score, PLACES: where}
    return list(listed.values())


def _is_removed(name: str, row: Row, homes: Mapping[str, str]) -> bool:
    """Whether a session is listed as the team it was removed from."""
    return bool(row.get("removed_from")) and homes[name] != name


def _with_removed(shown: Row, removed: list[Row]) -> Row:
    """The row of a team with who was removed from it, as one machine alone has it."""
    every = [shown, *removed]
    return {
        **shown,
        "agents": _union(every, "agents"),
        "last_active": max(str(one.get("last_active") or "") for one in every),
    }


def with_forks(rows: list[Row]) -> list[Row]:
    """``rows``, each with the forks that name it beside those it records itself.

    A session in an older format records none, for its file stays as it was.
    """
    made: dict[str, dict[str, frozenset[str]]] = {}
    for row in rows:
        parent = str(row.get("parent_session_id") or "")
        if parent and not row.get("kept_from"):
            names = names_of(row)
            child = min(names - {row["name"]}, default=row["name"])
            made.setdefault(parent, {})[child] = names
    if not made:
        return rows
    out = []
    for row in rows:
        known = list(row.get("forked_children") or ())
        found = {k: v for name in names_of(row) for k, v in made.get(name, {}).items()}
        more = [child for child, names in found.items() if names.isdisjoint(known)]
        out.append({**row, "forked_children": known + more} if more else row)
    return out


def names_of(row: Row) -> frozenset[str]:
    """The name of a session's file and the id it gave itself."""
    return frozenset(((row.get("kin") or {}).get("names") or ())) | {row["name"]}


def fold_words(found: Iterable[Iterable[Row]], every: Iterable[Row]) -> list[Row]:
    """The listed rows that answer every word of a search, each in any of their sessions.

    ``found`` has the rows of each word. The scores of the words are added up.
    """
    words = [{row["name"]: row for row in fold(rows, every)} for rows in found]
    if not words:
        return []
    return [
        {
            **row,
            SCORE: sum(word[name].get(SCORE, 0.0) for word in words),
            SAID: tuple(hit for word in words for hit in word[name].get(SAID, ())),
        }
        for name, row in words[0].items()
        if all(name in word for word in words)
    ]


def merged_under(name: str, every: Iterable[Row]) -> list[Row]:
    """The sessions merged into ``name`` or its team, those active last first."""
    by_name = _named(every)
    teams = _teams(by_name)
    home = _listed_as(name, by_name, teams)
    parts = {name, *teams.get(home, ())}
    found = [
        row
        for other, row in by_name.items()
        if other not in parts
        and not row.get("removed_from")
        and _listed_as(other, by_name, teams) == home
    ]
    return _last_first(found)


def removed_under(names: Collection[str], every: Iterable[Row]) -> list[Row]:
    """The sessions that were removed from ``names``, one team, the oldest first."""
    by_name = _named(every)
    teams = _teams(by_name)
    own = [one for one in names if one in by_name and not is_inside(by_name[one])]
    homes = {_listed_as(name, by_name, teams) for name in own}
    return sorted(
        (
            row
            for name, row in by_name.items()
            if row.get("removed_from")
            and name not in names
            and _listed_as(name, by_name, teams) in homes
        ),
        key=lambda row: (_began(row), row["name"]),
    )


def went_into(names: Collection[str], every: Iterable[Row]) -> list[Row]:
    """The sessions that go on in one of ``names`` since they were merged, or belong to it
    since they were removed, also through others; those active last first."""
    by_name = _named(every)

    def goes_on_there(name: str) -> bool:
        seen: set[str] = set()
        while name in by_name and name not in seen:
            seen.add(name)
            name = _goes_on_in(name, by_name) or ""
            if name in names:
                return True
        return False

    return _last_first(
        row
        for name, row in by_name.items()
        if name not in names and goes_on_there(name)
    )


def _last_first(rows: Iterable[Row]) -> list[Row]:
    return sorted(rows, key=lambda row: row.get("last_active") or "", reverse=True)


def merged_homes(
    names: Iterable[str], every: Iterable[Row]
) -> dict[str, tuple[str, ...]]:
    """For each of ``names`` that was merged, or removed from its team, the sessions of the
    row it is listed in."""
    by_name = _named(every)
    merged = [one for one in names if is_inside(by_name.get(one, {}))]
    teams = _teams(by_name) if merged else {}
    found = {}
    for name in merged:
        home = _listed_as(name, by_name, teams)
        if name not in (parts := teams.get(home, (home,))):
            found[name] = parts
    return found


def home_part(name: str, every: Iterable[Row]) -> Row | None:
    """The row whose folder and machine the listed row of ``name`` has."""
    by_name = _named(every)
    team = _teams(by_name).get(name, (name,))
    return _home([by_name[one] for one in team if one in by_name])


def places_of(row: Row) -> list[Place]:
    """Every ``(node_id, pwd)`` a listed row stands for."""
    return row.get(PLACES) or [place_of_row(row)]


def nodes_of(row: Row) -> set[str]:
    """The machines of a listed row: its own, or all of its team."""
    return {str(one.get("node_id") or "") for one in row.get(PARTS) or (row,)}


def judge(row: Row) -> None:
    """Say of a listed team how it stands: it runs when one of its parts does.

    One whose leading part was cut off, and whose rest the user stopped later, was
    stopped by the user.
    """
    parts = row.get(PARTS) or ()
    for part in parts:
        live = (part.get("lifecycle") or {}).get("live")
        if live and part.get("stop_reason") is None:
            row["stop_reason"], row["lifecycle"] = None, part["lifecycle"]
            return
    if row.get("stop_reason") == run_state.STOP_CRASH and any(
        part.get("stop_reason") == run_state.STOP_USER
        and _changed_at(part) > _changed_at(parts[0])
        for part in parts[1:]
    ):
        row["stop_reason"] = run_state.STOP_USER


def _changed_at(part: Row) -> float:
    return (part.get("lifecycle") or {}).get("updated_at") or 0.0


def with_stop_reasons(row: Row) -> Row:
    """A listed row with ``stop_reason``, judged now, also for each of its parts."""
    parts = [
        {**part, "stop_reason": run_state.saved_stop_reason(part)}
        for part in row.get(PARTS) or ()
    ]
    # A team stands as its leading part, whose machine need not be that of the row.
    reason = run_state.saved_stop_reason((parts or [row])[0])
    row = {**row, "stop_reason": reason, PARTS: parts}
    judge(row)
    return row


def _named(rows: Iterable[Row]) -> dict[str, Row]:
    return {str(row.get("name") or ""): row for row in rows}


def _teams(by_name: Mapping[str, Row]) -> dict[str, tuple[str, ...]]:
    """The members of the team of each session that is in one, the leading one first."""

    def look(name: str) -> dict[str, str] | None:
        row = by_name.get(name)
        return None if row is None else row.get("team") or {}

    teams: dict[str, tuple[str, ...]] = {}
    for name, row in by_name.items():
        if row.get("team") and name not in teams:
            members = tuple(team_of(name, look)[0])
            teams |= dict.fromkeys(members, members)
    return teams


def called(parts: Iterable[Row]) -> dict[str, str]:
    """What the lists call a session with these parts, all of them, also those whose
    machine is away: ``title`` goes before ``summary``, then comes ``preview``, what was
    said first, and at last ``kt_name``.

    Each is that of the first part that has one: the part here goes first, then the one
    that began first.
    """
    ordered = sorted(parts, key=_from_home)
    told = {
        key: next((str(one[key]) for one in ordered if one.get(key)), "")
        for key in ("title", "preview", "kt_name")
    }
    about = next((one for one in ordered if one.get("summary")), {})
    keys = ("summary", "summary_source")
    return told | {key: str(about.get(key) or "") for key in keys}


def is_old_row(row: Row) -> bool:
    """Whether the session of a row is converted when it is resumed."""
    return int(row.get("format_version") or FORMAT_VERSION) < FORMAT_VERSION


def _one_row(parts: list[Row]) -> Row:
    """The row of a team: that of the leading session with what the others add.

    Where it is and what it was started from are those of its home, see :func:`_home`.
    """
    lead, home = parts[0], _home(parts)
    talk = next((one for one in parts if one.get("turn_count")), lead)
    return {
        **lead,
        **{key: home.get(key) for key in _ORIGIN},
        **{key: talk.get(key) for key in _TALK},
        **called(parts),
        "agents": _union(parts, "agents"),
        "creatures": [name for one in parts for name in one.get("creatures") or ()],
        "owners": _union(parts, "owners"),
        **{
            key: [one for part in parts for one in part.get(key) or ()]
            for key in ("questions", "stopped_drives", "cut_off")
        },
        "last_active": max(str(one.get("last_active") or "") for one in parts),
        "last_turn_failed": any(one.get("last_turn_failed") for one in parts),
        "conversation_open": any(one.get("conversation_open") for one in parts),
        PARTS: [{key: one.get(key) for key in _PART_KEYS} for one in parts],
    }


def _union(parts: list[Row], key: str) -> list[str]:
    return list(dict.fromkeys(one for part in parts for one in part.get(key) or ()))


def _home(parts: list[Row]) -> Row | None:
    """The part of a team on this computer, else the one that began first."""
    return min(parts, key=_from_home, default=None)


def _from_home(one: Row) -> tuple[bool, str, str]:
    there = str(one.get("node_id") or "") not in ("", "_host")
    return there, _began(one), str(one.get("name") or "")


def _gives_place(
    name: str, by_name: Mapping[str, Row], teams: Mapping[str, tuple[str, ...]]
) -> bool:
    """Whether its folder is one of its listed row: of a team that of its home, and those
    in which a part began before the home did."""
    team = teams.get(name)
    if team is None:
        return True
    row, home = by_name[name], _home([by_name[one] for one in team])
    return row is home or _began(row) < _began(home)


def place_of_row(row: Row) -> Place:
    """The raw ``(node, pwd)`` in which a listed session works; ``place`` in a row is the
    place its tools work at, beside the ``node_id`` it lives on."""
    node, place = str(row.get("node_id") or ""), str(row.get("place") or "")
    return files_node(node, place), str(row.get("pwd") or "")


def _began(row: Row) -> str:
    return str(row.get("created_at") or "~")


def is_inside(row: Mapping[str, Any]) -> bool:
    """Whether a session may be listed as another one: merged, or removed from a team."""
    return bool(row.get("merged_into") or row.get("removed_from"))


def _goes_on_in(name: str, by_name: Mapping[str, Row]) -> str | None:
    """The session that stands for ``name`` since it was merged or removed, if it is there."""
    row = by_name.get(name) or {}
    if (after := row.get("merged_into")) in by_name:
        return after
    return belongs_to(name, row.get("removed_from"), by_name)


def _listed_as(
    name: str, by_name: Mapping[str, Row], teams: Mapping[str, tuple[str, ...]]
) -> str:
    home = home_of(name, lambda one: _goes_on_in(one, by_name))
    return teams.get(home, (home,))[0]


__all__ = [
    "PARTS",
    "PLACES",
    "SAID",
    "SCORE",
    "fold",
    "fold_words",
    "home_part",
    "is_inside",
    "is_old_row",
    "judge",
    "merged_homes",
    "merged_under",
    "names_of",
    "nodes_of",
    "place_of_row",
    "places_of",
    "removed_under",
    "went_into",
    "with_forks",
    "with_stop_reasons",
]
