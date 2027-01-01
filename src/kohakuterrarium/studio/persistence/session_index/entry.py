"""SessionIndexEntry — one row of the central session-listing sidecar.

The flat dataclass stores listing fields, the file fingerprint used to skip
unchanged sessions, and the TextVault row ID used for in-place FTS updates.
``asdict`` therefore produces both the KVault value and the source for search
columns without a separate document model.
"""

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import Place, parse_place
from kohakuterrarium.session import run_state
from kohakuterrarium.session.given import asked_by, given_in
from kohakuterrarium.session.machines.holder import workers_of
from kohakuterrarium.session.readonly.target import merged_into
from kohakuterrarium.session.repair.mark import SOURCE_KEY
from kohakuterrarium.session.search.query import storable
from kohakuterrarium.session.store.owners import owners_of
from kohakuterrarium.session.store.records.questions import (
    open_questions_in,
    stopped_drives_in,
)
from kohakuterrarium.session.store.workspace_move import FAILURE_KEY, PENDING_KEY
from kohakuterrarium.studio.persistence.kin import Relations
from kohakuterrarium.studio.persistence.session_index.exchange import (
    primary_agent,
    saved_summary,
)
from kohakuterrarium.studio.persistence.teams.teams import named_by, removed_from
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.raising.record import WHOSE
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.session.joined_name import title_in_meta


def _max_mtime_with_wal(path: Path, *, fallback: float | None = None) -> float:
    """Fingerprint data changes, ignoring reader-created SHM and empty WAL.

    SHM contains SQLite reader bookkeeping, not session data. Including it
    makes a read invalidate its own index entry and causes endless rescans.
    """
    try:
        best = path.stat().st_mtime if fallback is None else fallback
    except OSError:
        best = 0.0
    try:
        wal = os.stat(str(path) + "-wal")
        if wal.st_size > 0:
            best = max(best, wal.st_mtime)
    except OSError:
        pass
    return best


def _worker_of(meta: dict[str, Any]) -> str:
    """The worker a session belongs to, empty for one of this computer."""
    node = str(meta.get("on_node", "") or "")
    return "" if node == "_host" else node


def _place_in(meta: dict[str, Any]) -> Place | None:
    """The other place at which the tools of its first creature work, if any."""
    graph = meta.get(MANIFEST_KEY)
    there = graph.get("creatures") if isinstance(graph, dict) else None
    first = next((one for one in there or () if isinstance(one, dict)), {})
    config = first.get("config_snapshot")
    text = config.get("works_at") if isinstance(config, dict) else None
    try:
        return parse_place(text) if text else None
    except PlaceTextError:
        return None


def folder_in(meta: dict[str, Any]) -> str:
    """The folder a session is listed under.

    A team whose creatures all work in one folder is listed there, also when its
    metadata name the one in which the KT of its machine was started.
    """
    saved = str(meta.get(PENDING_KEY) or meta.get("pwd") or "")
    graph = meta.get(MANIFEST_KEY)
    if meta.get(PENDING_KEY) or meta.get("config_type") != "terrarium":
        return saved
    members = graph.get("creatures") if isinstance(graph, dict) else None
    folders = {
        str(one.get("pwd") or "") for one in members or () if isinstance(one, dict)
    }
    return folders.pop() if len(folders) == 1 and "" not in folders else saved


# Bump for any stored or FTS schema change; the derived sidecar is rebuilt on
# mismatch. Version 2 added terrarium/config search fields and WAL-aware
# fingerprints. Version 3 added the persisted conversation-open marker;
# version 4 added stable conversation identities.
# Version 5 refreshes listing previews from the saved active conversation.
# Version 6 adds the title, summary, latest exchange and lifecycle.
# Version 7 has only what was said of prompts that came through a channel.
# Version 8 has no sender in the summary either.
# Version 9 has the session that one was merged into.
# Version 10 has the team a session names.
# Version 11 finds words by their beginning, and Chinese, Japanese and Korean
# ones inside a sentence.
# Version 12 has the latest exchange of sessions that ran on another machine.
# Version 13 has what was said first as the preview.
# Version 14 has who is in the session now.
# Version 15 has only words of the user as what was said first and last.
# Version 16 has the vectors of the present history index.
# Version 17 has the sessions that one records.
# Version 18 has the line of a skill in place of its instructions.
# Version 19 has what the user said, for the lists of a terminal.
# Version 20 has the words of a message with pictures, or their names, without marks.
# Version 21 has the words of a session only in the table of what was said.
# Version 23 has the creature that Studio raised in a session.
# Version 24 has who gave a session, and the answer to a question by its option alone.
# Version 25 tells the name that KT gave a session from its title.
# Version 26 has the other place at which its tools work, and the folder there.
SCHEMA_VERSION = 26

# The columns of the full-text table, as ``to_search_columns`` names them. Changing them
# requires a new ``SCHEMA_VERSION``, so that the table is made anew.
SEARCH_COLUMNS = (
    "name",
    "preview",
    "config_path",
    "agents",
    "pwd",
    "terrarium_name",
    "config_type",
    "title",
    "summary",
    "last_user",
    "last_reply",
    "given_by",
)

# The kind of a keeper that raises creatures (``studio/raising/``).
STUDIO = "studio"


def _present(meta: dict[str, Any]) -> list[str]:
    """The names of who is in the session now; ``agents`` also has who left it."""
    graph = meta.get(MANIFEST_KEY)
    there = graph.get("creatures") if isinstance(graph, dict) else None
    names = [
        str(one.get("display_name") or one.get("name") or "")
        for one in there or ()
        if isinstance(one, dict)
    ]
    return names or list(meta.get("agents") or [])


def starter_name(meta: dict[str, Any]) -> str:
    """Who started the session of ``meta`` for the user; empty when the user did.

    The session a Gem itself lives in is marked without a name.
    """
    mark = meta.get("started_by")
    return str(mark.get("name") or "") if isinstance(mark, dict) else ""


def _given(meta: dict[str, Any], turn: int) -> dict[str, Any]:
    """Who gave the session; ``asked`` names who else said what was said last, in ``turn``."""
    mark = given_in(meta)
    return mark and mark | {"asked": asked_by(mark, primary_agent(meta), turn)}


def _raised_in(meta: dict[str, Any]) -> dict[str, str]:
    """The ``folder`` of the creature that Studio raised there, its id as ``creature``, and
    as which ``part``."""
    mark = meta.get("started_by")
    if not isinstance(mark, dict) or mark.get("kind") != STUDIO:
        return {}
    whose = {WHOSE: str(mark[WHOSE])} if mark.get(WHOSE) else {}
    part = str(mark.get("call") or "")
    return {"folder": str(mark.get("id") or ""), "part": part, **whose}


def _cut_off_in(meta: dict[str, Any], runs: Mapping[str, dict]) -> list[dict]:
    """Whose turn a restart cut off; one that asked and stood still has its question."""
    lifecycle = run_state.read_lifecycle(meta)
    asks = {one["creature"] for one in open_questions_in(meta) if one.get("wait")}
    found = {name: run_state.cut_off_in(run, lifecycle) for name, run in runs.items()}
    return [
        {"creature": name, **by}
        for name, by in found.items()
        if by and (by["noted"] or name not in asks)
    ]


def _older_files_of(meta: dict[str, Any]) -> dict[str, list]:
    records = meta.get(SOURCE_KEY)
    if not isinstance(records, dict):
        return {}
    return {name: record.get("mark") or [] for name, record in records.items()}


# What a list tells of a session besides when it was used last and what was answered.
SHOWN_FIELDS = (
    "name",
    "preview",
    "config_path",
    "agents",
    "creatures",
    "pwd",
    "status",
    "node_id",
    "place",
    "terrarium_name",
    "conversation_open",
    "has_vector_index",
    "forked_children",
    "kept_from",
    "merged_into",
    "team",
    "removed_from",
    "title",
    "summary",
    "last_user",
    "last_turn_failed",
    "pwd_change_pending",
    "started_by",
    "studio",
    "questions",
    "workers",
    "damage",
)

# What a row takes from the conversation and not from the metadata.
TALK_FIELDS = ("preview", "last_user", "last_reply", "turn_count", "given", "heard")


@dataclass
class SessionIndexEntry:
    """One row of the session-listing sidecar."""

    filename: str
    name: str

    file_mtime: float
    file_size: int

    # What was said first.
    preview: str
    config_path: str
    agents: list[str]
    pwd: str

    config_type: str
    status: str
    last_active: str
    created_at: str
    format_version: int
    node_id: str

    terrarium_name: str = ""
    conversation_open: bool = False
    conversation_id: str | None = None
    has_vector_index: bool = False
    parent_session_id: str | None = None
    fork_point: int | None = None
    forked_children: list[str] = field(default_factory=list)
    # The machine whose own part this is, when the session went on elsewhere.
    kept_from: str = ""
    # The session that continues this one since it was merged into that.
    merged_into: str = ""
    # The sessions this one names as its team, each with its machine.
    team: dict[str, str] = field(default_factory=dict)
    # The team that its last creature was removed from, like ``team``.
    removed_from: dict[str, str] = field(default_factory=dict)
    migrated_from_version: int | None = None
    creatures: list[str] = field(default_factory=list)
    # The name a person gave it (``title_in_meta``), and in place of that the one KT did.
    title: str = ""
    kt_name: str = ""
    summary: str = ""
    summary_source: str = ""
    last_user: str = ""
    last_reply: str = ""
    turn_count: int = 0
    # Whether the primary creature's last turn ended with an error.
    last_turn_failed: bool = False
    lifecycle: dict = field(default_factory=dict)
    place: str = ""
    pwd_change_pending: bool = False
    pwd_change_error: dict | None = None
    # A row without it reads like a session without owners, so no rebuild is due.
    owners: list[str] = field(default_factory=list)
    # The name of the Gem or Symbiont that started it; an older row has none.
    started_by: str = ""
    # The creature it was raised in, a trial or a talk with its keeper (``_raised_in``).
    studio: dict[str, str] = field(default_factory=dict)
    # Who gave this copy (``session.given``), with ``asked`` when they also wrote
    # ``last_user``; an older row has none.
    given: dict = field(default_factory=dict)
    # Name and mark of the older file this one was converted from.
    converted_from: dict = field(default_factory=dict)
    # What it asks the user, each with its creature; an older row has none.
    questions: list[dict] = field(default_factory=list)
    # Its Drives that stopped and need the user, each with its ``creature``.
    stopped_drives: list[dict] = field(default_factory=list)
    # The creatures whose turn a restart cut off, each with it (``run_state.cut_off_in``).
    cut_off: list[dict] = field(default_factory=list)
    # The machines that have a copy, the one that continues it first; an older row has none.
    workers: list[str] = field(default_factory=list)
    # How the file is damaged (``session.repair.damage``); empty for a readable one.
    damage: str = ""

    # The sessions it records, by ``Relations.to_dict``; of a damaged file only its name.
    kin: dict[str, list[str]] = field(default_factory=dict)
    # How far its log was looked through for what was said first (``first_said``).
    heard: dict[str, list] = field(default_factory=dict)
    # Whether ``TALK_FIELDS`` are those of an earlier row, until ``late_talk`` has them.
    talk_due: bool = False

    _search_rowid: int = 0

    @classmethod
    def from_meta(
        cls,
        *,
        path: Path,
        meta: dict[str, Any],
        preview: str,
        has_vector_index: bool,
        file_mtime: float | None = None,
        file_size: int | None = None,
        exchange: dict | None = None,
        runs: Mapping[str, dict] | None = None,
        heard: dict[str, list] | None = None,
    ) -> "SessionIndexEntry":
        """Build an entry from loaded metadata and an optional fingerprint.

        Missing fingerprint components are read from disk; supplied values let
        callers reuse an earlier stat and keep the indexed snapshot coherent.
        ``exchange`` is the primary conversation's latest exchange, ``runs`` the
        run records of the creatures.
        """
        if file_mtime is None or file_size is None:
            st = path.stat()
            if file_mtime is None:
                file_mtime = _max_mtime_with_wal(path)
            if file_size is None:
                file_size = st.st_size
        lineage = meta.get("lineage") if isinstance(meta.get("lineage"), dict) else None
        fork = (
            (lineage or {}).get("fork")
            if isinstance((lineage or {}).get("fork"), dict)
            else None
        )
        migration = (
            (lineage or {}).get("migration")
            if isinstance((lineage or {}).get("migration"), dict)
            else None
        )
        summary = saved_summary(meta)
        exchange = exchange or {}
        primary = primary_agent(meta)
        successor = merged_into(meta)
        place = _place_in(meta)
        folder = folder_in(meta)
        forked_raw = meta.get("forked_children") or []
        forked_children = [
            c.get("session_id") if isinstance(c, dict) else c
            for c in forked_raw
            if c is not None
        ]
        return cls(
            filename=path.name,
            name=normalize_session_stem(path),
            file_mtime=float(file_mtime),
            file_size=int(file_size),
            preview=str(preview or ""),
            config_path=str(meta.get("config_path", "") or ""),
            agents=list(meta.get("agents") or []),
            pwd=place.named_folder if place else folder,
            config_type=str(meta.get("config_type", "unknown") or "unknown"),
            status=str(meta.get("status", "") or ""),
            last_active=str(meta.get("last_active", "") or ""),
            created_at=str(meta.get("created_at", "") or ""),
            format_version=int(meta.get("format_version", 1) or 1),
            node_id=_worker_of(meta),
            place=place.base if place else "",
            terrarium_name=str(meta.get("terrarium_name", "") or ""),
            conversation_open=bool(meta.get("conversation_open", False)),
            conversation_id=(
                str(meta["conversation_id"]) if meta.get("conversation_id") else None
            ),
            has_vector_index=bool(has_vector_index),
            parent_session_id=(fork or {}).get("parent_session_id") if fork else None,
            fork_point=(fork or {}).get("fork_point") if fork else None,
            forked_children=forked_children,
            kept_from=str((fork or {}).get("kept_from") or ""),
            merged_into=normalize_session_stem(successor) if successor else "",
            team=named_by(meta),
            removed_from=removed_from(meta),
            migrated_from_version=(
                (migration or {}).get("source_version") if migration else None
            ),
            creatures=_present(meta),
            title=(title := title_in_meta(meta)),
            kt_name="" if title else str(meta.get("name") or ""),
            summary=summary["text"],
            summary_source=summary["source"],
            last_user=str(exchange.get("last_user") or ""),
            last_reply=str(exchange.get("last_reply") or ""),
            turn_count=int(exchange.get("turn_count") or 0),
            last_turn_failed=bool((runs or {}).get(primary, {}).get("failed")),
            lifecycle=dict(run_state.read_lifecycle(meta)),
            pwd_change_pending=bool(meta.get(PENDING_KEY)),
            pwd_change_error=meta.get(FAILURE_KEY),
            owners=owners_of(meta),
            started_by=starter_name(meta),
            studio=_raised_in(meta),
            given=_given(meta, int(exchange.get("turn_count") or 0)),
            converted_from=_older_files_of(meta),
            questions=open_questions_in(meta),
            stopped_drives=stopped_drives_in(meta),
            cut_off=_cut_off_in(meta, runs or {}),
            workers=workers_of(meta),
            kin=Relations.of(path, meta).to_dict(),
            heard=heard or {},
        )

    @classmethod
    def of_damaged(
        cls, path: Path, damage: str, *, file_mtime: float, file_size: int
    ) -> "SessionIndexEntry":
        """The entry of a file that cannot be read: its name, and when it last changed."""
        changed = datetime.fromtimestamp(file_mtime, timezone.utc).isoformat()
        entry = cls.from_meta(
            path=path,
            meta={"last_active": changed},
            preview="",
            has_vector_index=False,
            file_mtime=file_mtime,
            file_size=file_size,
        )
        return replace(entry, damage=damage)

    def with_known(self, known: dict[str, Any] | None) -> "SessionIndexEntry":
        """This entry; of a damaged file with all that ``known`` says of the session."""
        if not self.damage or not known:
            return self
        return replace(
            self.from_dict(known),
            file_mtime=self.file_mtime,
            file_size=self.file_size,
            damage=self.damage,
            talk_due=False,
        )

    def with_talk_of(self, known: dict[str, Any]) -> "SessionIndexEntry":
        """This entry with the conversation as the row ``known`` has it, to be read later."""
        talk = {name: known[name] for name in TALK_FIELDS if name in known}
        return replace(self, **talk, talk_due=True)

    @property
    def shown(self) -> str:
        """What a list calls the session: its title, else what it is about, else what was
        said first in it; "" when new."""
        said = (self.title, self.summary, self.preview)
        return next((text for text in said if text.strip()), "")

    @property
    def below(self) -> str:
        """The summary, where a list calls the session by the name the user gave it."""
        given, about = self.title.strip(), self.summary.strip()
        return about if given and about != given else ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SessionIndexEntry":
        """Recreate an entry from a stored row.

        Optional fields may be absent in older rows; required fields remain
        required by the dataclass constructor.
        """
        kwargs: dict[str, Any] = {}
        for f in (
            "filename",
            "name",
            "file_mtime",
            "file_size",
            "preview",
            "config_path",
            "agents",
            "pwd",
            "config_type",
            "status",
            "last_active",
            "created_at",
            "format_version",
            "node_id",
        ):
            if f in d:
                kwargs[f] = d[f]
        for f in (
            "terrarium_name",
            "conversation_open",
            "conversation_id",
            "has_vector_index",
            "parent_session_id",
            "fork_point",
            "forked_children",
            "kept_from",
            "merged_into",
            "team",
            "removed_from",
            "migrated_from_version",
            "creatures",
            "title",
            "kt_name",
            "summary",
            "summary_source",
            "last_user",
            "last_reply",
            "turn_count",
            "last_turn_failed",
            "lifecycle",
            "place",
            "pwd_change_pending",
            "pwd_change_error",
            "owners",
            "started_by",
            "studio",
            "given",
            "converted_from",
            "questions",
            "stopped_drives",
            "cut_off",
            "workers",
            "damage",
            "kin",
            "heard",
            "talk_due",
            "_search_rowid",
        ):
            if f in d:
                kwargs[f] = d[f]
        return cls(**kwargs)

    def to_search_columns(self) -> dict[str, str]:
        """Return denormalized FTS text using ``SessionIndex`` column names."""
        columns = {
            "name": self.name,
            "preview": self.preview,
            "config_path": self.config_path,
            "agents": " ".join(self.agents),
            "pwd": self.pwd,
            "terrarium_name": self.terrarium_name,
            "config_type": self.config_type,
            "title": self.title or self.kt_name,
            "summary": self.summary,
            "last_user": self.last_user,
            "last_reply": self.last_reply,
            "given_by": str(self.given.get("by") or ""),
        }
        return {name: storable(text) for name, text in columns.items()}

    def to_dict(self) -> dict[str, Any]:
        """Serialize all fields for sidecar storage."""
        return asdict(self)

    def to_listing_dict(self) -> dict[str, Any]:
        """Serialize public listing fields without the FTS row ID.

        ``stop_reason`` (``user`` / ``shutdown`` / ``crash`` / ``away`` / None while
        live) is judged now, against this server boot, not when the row was indexed.
        """
        d = asdict(self)
        d.pop("_search_rowid", None)
        d.pop("converted_from", None)
        d.pop("team", None)
        d.pop("removed_from", None)
        d.pop("workers", None)
        d.pop("kin", None)
        d.pop("heard", None)
        d.pop("talk_due", None)
        d["stop_reason"] = run_state.saved_stop_reason(d)
        return d

    def fingerprint(self) -> tuple[float, int]:
        return (self.file_mtime, self.file_size)
