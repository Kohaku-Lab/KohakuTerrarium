"""Bounded physical history pages for event, channel, and snapshot streams."""

import base64
import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.channel import is_message
from kohakuterrarium.core.conversation.file_note import is_over
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.history.page_paths import (
    PATH_FIELD,
    PathReader,
    common_length,
)
from kohakuterrarium.session.history.told import JOB_TOLD
from kohakuterrarium.session.vault.io import read_values, scan_keys
from kohakuterrarium.utils.deferred import deferred

bytes_as_files = deferred("kohakuterrarium.session.history.files:bytes_as_files")

DEFAULT_LIMIT = 400
MAX_LIMIT = 400
MAX_PAGE_BYTES = 4 * 1024 * 1024
# Earlier messages on a page that is read around one message.
ROWS_BEFORE_FOUND = 10
# Diagnostics recorded beside a conversation, which the trace viewer reads, and
# results a second time, in the words the model had them in.
UNPAGED_TYPES = frozenset({"plugin_hook_timing", JOB_TOLD})
# Stands for a branch path while the rest of its record is encoded.
_PATH_SLOT = f"path-{uuid4().hex}"


class HistoryPagingError(InvalidRequestError):
    """Invalid history page or detail request."""


def require_bounded_history_page(*, paged: bool, limit: int) -> None:
    """Reject unbounded full-log history HTTP reads."""
    if not paged or limit <= 0:
        raise HistoryPagingError(
            "Unbounded history payloads are not served; pass paged=true "
            "with a positive limit and optional before/after cursors."
        )


@dataclass(frozen=True, slots=True)
class PageCursor:
    """Opaque exclusive cursor bound to one physical record."""

    stream: str
    target: str
    ref: str
    fingerprint: str
    history_id: str = ""


def _canonical_json(record: Any) -> bytes:
    return json.dumps(
        record, sort_keys=True, separators=(",", ":"), default=str
    ).encode()


def _record_fingerprint(record: Any) -> str:
    return _text_fingerprint(_canonical_json(record))


def _text_fingerprint(text: bytes) -> str:
    return hashlib.sha256(text).hexdigest()[:16]


def _unavailable_fingerprint(ref: str) -> str:
    return "u:" + hashlib.sha256(ref.encode()).hexdigest()[:16]


def encode_cursor(cursor: PageCursor) -> str:
    """Encode an opaque, URL-safe exclusive record cursor."""
    payload = dict(
        v=1,
        s=cursor.stream,
        t=cursor.target,
        r=cursor.ref,
        f=cursor.fingerprint,
        h=cursor.history_id,
    )
    return base64.urlsafe_b64encode(_canonical_json(payload)).decode("ascii")


def decode_cursor(raw: str) -> PageCursor:
    """Decode a structurally valid cursor."""
    try:
        if not isinstance(raw, str) or len(raw) > 16384:
            raise ValueError("invalid size")
        payload = json.loads(
            base64.b64decode(raw.encode("ascii"), altchars=b"-_", validate=True)
        )
        if not isinstance(payload, dict) or payload.get("v") != 1:
            raise ValueError("invalid version")
        if not all(
            isinstance(payload.get(k), str) and payload[k] for k in ("s", "t", "r", "f")
        ):
            raise ValueError("invalid fields")
        if not isinstance(payload.get("h", ""), str):
            raise ValueError("invalid identity")
        return PageCursor(
            payload["s"], payload["t"], payload["r"], payload["f"], payload.get("h", "")
        )
    except (ValueError, TypeError, UnicodeError) as exc:
        raise HistoryPagingError("malformed history cursor") from exc


def _stream_identity(session_id: str, stream: str, target: str) -> str:
    return hashlib.sha256(_canonical_json([session_id, stream, target])).hexdigest()[
        :16
    ]


def physical_refs(vault: Any, target: str, kind: str) -> list[str]:
    """Enumerate exact target records in numeric storage order, without values."""
    vault.flush_cache()
    prefix = f"{target}:{kind}"
    refs = []
    for key in scan_keys(vault, prefix):
        ref = key.decode("utf-8") if isinstance(key, bytes) else key
        suffix = ref[len(prefix) :]
        if suffix and suffix.isascii() and suffix.isdigit():
            refs.append(ref)
    return sorted(refs, key=lambda ref: int(ref[len(prefix) :]))


def _ordered_event_refs(store: Any, agent: str) -> list[str]:
    indexed = getattr(store, "event_refs", None)
    return indexed(agent) if indexed else physical_refs(store.events, agent, "e")


def _same_turn(one: Any, other: Any) -> bool:
    """Whether two event records belong to one turn of one branch."""
    if not isinstance(one, dict) or not isinstance(other, dict):
        return False
    turn = one.get("turn_index")
    return (
        type(turn) is int
        and other.get("turn_index") == turn
        and other.get("branch_id") == one.get("branch_id")
    )


def _history_key(stream: str, target: str, ref: str) -> str:
    return f"{stream}:{target}:{ref}"


def _read(get_record: Callable, ref: str) -> dict | None:
    """The record at ``ref``, or None when it cannot be read."""
    try:
        record = get_record(ref)
    except Exception:
        return None
    return record if isinstance(record, dict) else None


def _read_in_order(table: Any, refs: list[str]) -> Iterator[dict | None]:
    """The record at each of ``refs``, read in batches as they are asked for."""
    rows = read_values(table, refs, on_unreadable=lambda key, error: None)
    ahead: tuple[Any, Any] | None = None
    for ref in refs:
        if ahead is None:
            ahead = next(rows, None)
        if ahead is None or ahead[0] != ref:
            yield None
            continue
        record = ahead[1]
        ahead = None
        yield record if isinstance(record, dict) else None


class _PathTexts:
    """Canonical JSON of records, encoding a branch path once for its neighbours."""

    def __init__(self) -> None:
        self._reader = PathReader()
        self._path: list | None = None
        self._text = b""

    def encode(self, record: dict) -> tuple[bytes, list | None, int]:
        """The canonical JSON of ``record``, its branch path and that path's length."""
        path = self._reader.read(record)
        if path is None:
            return _canonical_json(record), None, 0
        if path is not self._path:
            self._path, self._text = path, _canonical_json(path)
        rest = _canonical_json({**record, PATH_FIELD: _PATH_SLOT})
        text = rest.replace(b'"%s"' % _PATH_SLOT.encode(), self._text, 1)
        return text, path, len(self._text)


def _identify(
    record: dict | None, ref: str, texts: _PathTexts
) -> tuple[dict | None, str, int, list | None, int]:
    """A record, its fingerprint and canonical length, its path and that one's length."""
    if record is not None:
        try:
            text, path, path_size = texts.encode(record)
            return record, _text_fingerprint(text), len(text), path, path_size
        except Exception:
            pass
    return None, _unavailable_fingerprint(ref), 0, None, 0


def _path_growth(previous: list, path: list) -> int:
    """At most how much a page's list of paths grows by ``path`` beside ``previous``."""
    if path is previous:
        return 0
    kept = common_length(previous, path)
    return len(_canonical_json([len(path), previous[kept:], path[kept:]]))


def _keyed_size(record: dict, size: int, key: str) -> int:
    """Canonical length of ``record`` once ``_history_key`` names it ``key``.

    ``size`` is the canonical length of ``record`` itself.
    """
    if "_history_key" in record or any(type(name) is not str for name in record):
        return len(_canonical_json({**record, "_history_key": key}))
    added = len(_canonical_json({"_history_key": key})) - 2
    return size + added + (1 if record else 0)


def _preview_value(value: Any, depth: int = 0) -> Any:
    if depth >= 4:
        return "…"
    if isinstance(value, str):
        return value if len(value) <= 2000 else value[:2000] + "…"
    if isinstance(value, list):
        return [_preview_value(item, depth + 1) for item in value[:8]]
    if isinstance(value, dict):
        return {
            str(k)[:100]: _preview_value(v, depth + 1)
            for k, v in list(value.items())[:20]
        }
    return value


def _bounded_preview(record: dict, detail: str, max_bytes: int) -> dict:
    """Produce a preview retaining physical identity within the byte budget."""
    markers = {
        "_history_key": record["_history_key"],
        "_history_detail": detail,
        "_history_truncated": True,
    }
    preview = {**_preview_value(record), **markers}
    if isinstance(preview.get("output"), str):
        preview["output_preview"] = preview["output"][:50]
    while len(_canonical_json(preview)) > min(4096, max_bytes):
        candidates = [k for k in preview if k not in markers]
        if not candidates:
            break
        key = max(candidates, key=lambda k: len(_canonical_json({k: preview[k]})))
        value = preview[key]
        if isinstance(value, str) and len(value) > 16:
            preview[key] = value[: len(value) // 2] + "…"
        else:
            del preview[key]
    return preview


def _clamp_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise HistoryPagingError("limit must be a positive integer")
    return min(limit, MAX_LIMIT)


def _page(
    refs: list[str],
    get_record: Callable,
    *,
    stream: str,
    target: str,
    session_id: str,
    limit: int = DEFAULT_LIMIT,
    before: str | None = None,
    after: str | None = None,
    history_id: str | None = None,
    is_processing: bool = False,
    live_job_ids: tuple[str, ...] = (),
    envelope: dict | None = None,
    revision: str | None = None,
    whole_turns: bool = False,
    unpaged: frozenset[str] = frozenset(),
    skipped: Callable[[dict], bool] = lambda record: False,
    shared_paths: bool = False,
    get_records: Callable[[list[str]], Iterator[dict | None]] | None = None,
    start: int | None = None,
    lighter: Callable[[dict], dict] = lambda record: record,
) -> dict:
    """Read one bounded page of ``refs``.

    ``start`` reads forward from that position instead of from a cursor.

    With ``whole_turns`` a page runs past ``limit``, by at most ``limit`` more,
    so that it ends on a turn boundary in the direction it was read. Records
    of an ``unpaged`` type and those that are ``skipped`` are passed over, and do not
    count as older or newer.
    With ``shared_paths`` the page is filled as if each branch path were sent
    once; see :mod:`page_paths` for the form the response then takes.
    ``get_records`` reads many refs in order, where ``get_record`` reads one.
    ``lighter`` makes a record smaller that is too large for a page, before it is cut.
    """
    limit = _clamp_limit(limit)
    most = limit * 2 if whole_turns else limit
    if before is not None and after is not None:
        raise HistoryPagingError("before and after cursors are mutually exclusive")
    identity = _stream_identity(session_id, stream, target)
    if revision is not None:
        identity = _record_fingerprint([identity, revision])
    reset = history_id is not None and history_id != identity
    index = None
    texts = _PathTexts()
    if before is not None or after is not None:
        cursor = decode_cursor(before if before is not None else after)
        if cursor.stream != stream or cursor.target != target:
            raise HistoryPagingError("cursor stream or target does not match")
        if cursor.history_id and cursor.history_id != identity:
            reset = True
        try:
            index = refs.index(cursor.ref)
        except ValueError:
            reset = True
        else:
            _, fingerprint, *_ = _identify(
                _read(get_record, cursor.ref), cursor.ref, texts
            )
            reset |= fingerprint != cursor.fingerprint
    meta = dict(
        version=1,
        stream=stream,
        history_id=identity,
        before=None,
        after=None,
        has_older=False,
        has_newer=False,
        reset_required=reset,
    )
    result = dict(
        items=[],
        history_page=meta,
        is_processing=is_processing,
        live_job_ids=list(live_job_ids),
    )
    reserve = dict(result)
    # One stream's refs share a prefix, so the longest ref encodes longest.
    longest = max(refs, key=len, default="0")
    placeholder = encode_cursor(
        PageCursor(stream, target, longest, "u:" + "f" * 16, identity)
    )
    reserve["history_page"] = {**meta, "before": placeholder, "after": placeholder}
    if envelope is not None:
        reserve = {**reserve, **envelope, "events": [], "messages": []}
    budget = MAX_PAGE_BYTES - len(_canonical_json(reserve)) - most
    if budget <= 0:
        raise HistoryPagingError("history metadata exceeds page byte budget")
    if reset:
        return result
    if start is not None:
        index = start - 1
    forward = start is not None or (after is not None and index is not None)
    indexes = (
        range(index + 1, len(refs))
        if forward
        else range((index if index is not None else len(refs)) - 1, -1, -1)
    )

    def passed_over(record: dict | None) -> bool:
        return record is not None and (record.get("type") in unpaged or skipped(record))

    def any_paged(rest: range) -> bool:
        return any(not passed_over(_read(get_record, refs[idx])) for idx in rest)

    if get_records is None:
        found = (_read(get_record, refs[idx]) for idx in indexes)
    else:
        found = get_records([refs[idx] for idx in indexes])
    consumed = []
    total = 0
    edge: Any = None
    last_path: list = []
    for idx in indexes:
        if len(consumed) == most:
            break
        ref = refs[idx]
        record = next(found)
        if passed_over(record):
            continue
        record, fingerprint, size, path, path_size = _identify(record, ref, texts)
        if len(consumed) >= limit and not _same_turn(record, edge):
            break
        edge = record
        token = encode_cursor(PageCursor(stream, target, ref, fingerprint, identity))
        key = _history_key(stream, target, ref)
        if record is None:
            item = dict(
                _history_key=key, _history_unavailable=True, _history_detail=token
            )
            size = len(_canonical_json(item))
        else:
            item = {**record, "_history_key": key}
            size = _keyed_size(record, size, key)
            if path is not None:
                # One list for all records of a path, however each was read.
                item[PATH_FIELD] = path
            if size > budget:
                item = lighter(item)
                size = len(_canonical_json(item))
            shares = shared_paths and path is not None
            growth = _path_growth(last_path, path) if shares else 0
            if growth > budget // 2:
                # Too long to send whole: shortened with the record.
                shares, growth = False, 0
            if shares:
                size += growth - path_size
                last_path = path
            if size > budget:
                if shares:
                    del item[PATH_FIELD]
                item = _bounded_preview(item, token, budget - growth)
                size = len(_canonical_json(item)) + growth
                if shares:
                    item[PATH_FIELD] = path
        if total + size > budget:
            if not consumed:
                raise HistoryPagingError("record identity exceeds page byte budget")
            break
        consumed.append((idx, token, item))
        total += size
    if not forward:
        consumed.reverse()
    if consumed:
        meta.update(
            before=consumed[0][1],
            after=consumed[-1][1],
            has_older=any_paged(range(consumed[0][0] - 1, -1, -1)),
            has_newer=any_paged(range(consumed[-1][0] + 1, len(refs))),
        )
    result["items"] = [entry[2] for entry in consumed]
    return result


def page_events(store: Any, agent: str, *, session_id: str, **kwargs) -> dict:
    """Page an agent's physical event records, leaving out diagnostics."""
    since = getattr(store, "unsaved_since", None)
    return _page(
        _ordered_event_refs(store, agent),
        lambda ref: store.events[ref],
        stream="events",
        target=agent,
        session_id=session_id,
        whole_turns=True,
        unpaged=UNPAGED_TYPES,
        skipped=lambda record: is_over(record, since),
        get_records=lambda refs: _read_in_order(store.events, refs),
        **kwargs,
    )


def _page_around(position: int | None, message_id: str) -> int:
    """Where a page begins that shows a message with some before it."""
    if position is None:
        raise NotFoundError(f"message {message_id!r} is not in this channel")
    return max(0, position - ROWS_BEFORE_FOUND)


def page_channel_store(
    store: Any,
    channel: str,
    *,
    session_id: str,
    around: str | None = None,
    **kwargs,
) -> dict:
    """Page channel records without loading the full message log.

    ``around`` names a message the page has to show, in place of a cursor.
    """
    refs = store.get_channel_message_keys(channel)
    if around is not None:
        found = store.find_channel_message(channel, around)
        kwargs["start"] = _page_around(refs.index(found[0]) if found else None, around)
    page = _page(
        refs,
        lambda ref: store.channels[ref],
        stream="channel",
        target=channel,
        session_id=session_id,
        lighter=lambda record: bytes_as_files(record, store),
        **kwargs,
    )
    page["items"] = store.with_decisions(page["items"])
    return page


def page_channels(
    messages: list[dict],
    *,
    session_id: str,
    channel: str,
    around: str | None = None,
    **kwargs,
) -> dict:
    """Page an already merged channel list in its existing order."""
    if around is not None:
        position = next(
            (
                index
                for index in range(len(messages) - 1, -1, -1)
                if is_message(messages[index].get("message_id"), around)
            ),
            None,
        )
        kwargs["start"] = _page_around(position, around)
    return _page(
        [str(i) for i in range(len(messages))],
        lambda ref: messages[int(ref)],
        stream="channel",
        target=channel,
        session_id=session_id,
        **kwargs,
    )


def page_snapshot(
    messages: list[dict], *, session_id: str, target: str, **kwargs
) -> dict:
    """Page a legacy snapshot with absolute-position record identities."""
    return _page(
        [str(i) for i in range(len(messages))],
        lambda ref: messages[int(ref)],
        stream="snapshot",
        target=target,
        session_id=session_id,
        revision=_record_fingerprint(messages),
        **kwargs,
    )
