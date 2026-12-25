"""What a job has written so far, for people to read: from the file its command writes to
while it runs, else from its stored result."""

import os
from pathlib import Path
from typing import Any

from kohakuterrarium.core.jobs.job import JobStatus, JobStore
from kohakuterrarium.utils.process.command_output import decode_output

# one read brings at most this much, from the end
LINES = 2000
READ_BYTES = 1_000_000
# characters of a running job's output that its creature reads when it goes on without it
SO_FAR_CHARS = 1500


def job_output(
    store: JobStore, job_id: str, after: int | None = None
) -> dict[str, Any] | None:
    """The output of ``job_id`` from byte ``after`` on (None: its last lines). None for an
    unknown job. Blocking: it reads a file.

    ``start`` and ``cursor`` are where ``text`` begins and ends; pass ``cursor`` as the next
    ``after``. ``start`` beyond ``after`` means output in between was left out. ``live``:
    the text grows while the job runs; without it, it appears when the job ends.
    """
    status = store.get_status(job_id)
    if status is None:
        return None
    # read before the output: what a job wrote last is then never missed
    running = not status.is_complete
    found = _from_file(status, after, running)
    live = found is not None
    start, data = found or _from_result(store, job_id, after)
    return {
        "job_id": job_id,
        "text": decode_output(data),
        "start": start,
        "cursor": start + len(data),
        "live": live,
        "running": running,
        "state": status.state.value,
        "error": status.error,
        "duration": status.duration,
    }


def output_so_far(status: JobStatus) -> str | None:
    """The end of what a running job's command has written; None without a file."""
    if status.output_file is None:
        return None
    try:
        with status.output_file.open("rb") as file:
            size = file.seek(0, os.SEEK_END)
            start = max(0, size - 4 * SO_FAR_CHARS)
            file.seek(start)
            data = file.read(size - start)
    except OSError:
        return None
    data = data[: len(data) - _unfinished(data)]
    text = decode_output(data[data.find(b"\n") + 1 :] if start else data).strip()
    return text if len(text) <= SO_FAR_CHARS else "…" + text[-SO_FAR_CHARS:]


def _from_file(
    status: JobStatus, after: int | None, running: bool
) -> tuple[int, bytes] | None:
    path = status.output_file
    if path is None:
        return None
    try:
        start, data = _tail(path, after)
    except OSError:
        return None
    return start, data[: len(data) - _unfinished(data)] if running else data


def _tail(path: Path, after: int | None) -> tuple[int, bytes]:
    with path.open("rb") as file:
        size = file.seek(0, os.SEEK_END)
        first = max(0, size - READ_BYTES)
        start = first if after is None else min(max(after, first), size)
        file.seek(start)
        data = file.read(size - start)
    return _last_lines(start, data, cut=first > 0 and (after is None or after < first))


def _from_result(store: JobStore, job_id: str, after: int | None) -> tuple[int, bytes]:
    result = store.get_result(job_id)
    data = result.get_text_output().encode("utf-8", "replace") if result else b""
    start = min(after or 0, len(data))
    return _last_lines(start, data[start:], cut=False)


def _last_lines(start: int, data: bytes, cut: bool) -> tuple[int, bytes]:
    """The last ``LINES`` lines; ``cut``: the first one may have lost its beginning."""
    drop = data.find(b"\n") + 1 if cut else 0
    lines = data.count(b"\n", drop) + (not data.endswith(b"\n"))
    for _ in range(lines - LINES):
        drop = data.find(b"\n", drop) + 1
    return start + drop, data[drop:]


def _unfinished(data: bytes) -> int:
    """The bytes at the end that begin a character whose rest is still to come."""
    for back in range(1, min(4, len(data)) + 1):
        byte = data[-back]
        if byte >= 0xC0:
            length = 2 if byte < 0xE0 else 3 if byte < 0xF0 else 4
            return back if back < length else 0
        if byte < 0x80:
            return 0
    return 0
