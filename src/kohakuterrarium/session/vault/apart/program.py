"""Work on a database file that KohakuVault may have open (blocking).

It needs the standard library alone, for it also runs as a program of its own: see
``process.py``. A public method of :class:`Work` is an order it takes.
"""

import filecmp
import os
import pickle
import re
import shutil
import sqlite3
import sys
from collections.abc import Iterable, Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, BinaryIO

# SQLITE_CORRUPT and SQLITE_NOTADB, and their words where Python gives no number.
CORRUPT = frozenset({11, 26})
_CORRUPT_WORDS = ("malformed", "not a database")
_READ_AT_ONCE = 1 << 20
_BATCH = 256
# How many rows past the last one seen may still be there when the end is damaged.
_BEYOND = 4096
_Row = tuple[bytes, bytes]
# What reading a row of random bytes can end in, besides SQLite's word for damage.
_LOST_ROW = ("too big", "Could not decode")
# SQLITE_IOERR_SHORT_READ: the page would lie past the end of the file.
_PAST_THE_END = 522
# What SQLite says when it cannot make the file of its shared memory.
_NO_SHARED_MEMORY = "disk I/O error"
_VECTOR_TABLE = re.compile(r"memory_vec_\d+d\Z")
_CHUNK_TABLE = re.compile(r"_(?:chunks|vector_chunks\d+|metadatachunks\d+)\Z")


class Work:
    """The orders, and what stays open from one to the next."""

    def __init__(self, busy_seconds: float) -> None:
        self._busy = busy_seconds
        self._watched: dict[str, sqlite3.Connection] = {}

    def close(self) -> None:
        while self._watched:
            self._watched.popitem()[1].close()

    def _reader(self, path: str, immutable: bool = False) -> sqlite3.Connection:
        # An order may come from another thread than the one before.
        db = sqlite3.connect(
            _uri(path, immutable),
            uri=True,
            timeout=self._busy,
            check_same_thread=False,
            isolation_level=None,
        )
        if immutable or not _lacks_shared_memory(db, path):
            return db
        db.close()
        return self._reader(path, immutable=True)

    def read(self, path: str, queries: Sequence[tuple], immutable: bool = False) -> Any:
        """The rows of each ``(sql, *values)``, all from the same moment.

        ``immutable`` makes no files beside ``path``; it is for one nobody writes to.
        """
        with closing(self._reader(path, immutable)) as db:
            db.execute("BEGIN")
            return [db.execute(sql, values).fetchall() for sql, *values in queries]

    def fill(
        self,
        path: str,
        script: str,
        source: str,
        orders: Sequence[tuple],
        immutable: bool = False,
    ) -> list[int]:
        """Make the database ``path`` by ``script``, then ``orders`` with ``source`` as ``old``.

        Returns how many rows each ``(sql, *values)`` changed.
        """
        uri = Path(path).resolve().as_uri()
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
            db.executescript(script)
            db.execute("ATTACH DATABASE ? AS old", (_uri(source, immutable),))
            db.execute("BEGIN IMMEDIATE")
            done = [max(db.execute(sql, values).rowcount, 0) for sql, *values in orders]
            db.execute("COMMIT")
        return done

    def take_writing(self, path: str) -> None:
        """Be the writer of ``path`` for a moment; an error when somebody else is."""
        uri = f"{Path(path).resolve().as_uri()}?mode=rw"
        with closing(
            sqlite3.connect(uri, uri=True, timeout=self._busy, isolation_level=None)
        ) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("ROLLBACK")

    def data_version(self, path: str) -> int:
        """A number that is another one once somebody else has written to ``path``."""
        if path not in self._watched:
            self._watched[path] = self._reader(path)
        return self._watched[path].execute("PRAGMA data_version").fetchone()[0]

    def check(self, path: str, read_ahead: bool) -> str:
        """What SQLite says after a look through all of ``path``.

        ``read_ahead`` has the system read the file first; SQLite asks for one small
        page at a time.
        """
        if read_ahead:
            _bring_into_memory(path)
        with closing(self._reader(path)) as db:
            return db.execute("PRAGMA quick_check(1)").fetchone()[0]

    def copy(self, source: str, target: str, immutable: bool = False) -> None:
        """Copy a database as it is at one moment, write-ahead data included.

        SQLite looks through the finished copy; one that is damaged is an error.
        ``immutable`` is as in :meth:`read`.
        """
        with closing(self._reader(source, immutable)) as reader:
            with closing(sqlite3.connect(target)) as writer:
                reader.backup(writer)
                report = writer.execute("PRAGMA quick_check(1)").fetchone()[0]
        if report != "ok":
            raise sqlite3.DatabaseError(f"the copy is malformed: {report}")

    def copy_files(self, pairs: Sequence[tuple[str, str]], exact: bool) -> None:
        """Copy files byte by byte, each ``(source, target)`` that is there.

        ``exact`` reads both again and fails when they differ.
        """
        for source, target in pairs:
            if not Path(source).exists():
                continue
            shutil.copy2(source, target)
            if exact and not filecmp.cmp(source, target, shallow=False):
                raise OSError(f"{target} is not the same as {source}")

    def shrink(self, path: str, page_size: int) -> bool:
        """Give a file pages of this size; False when somebody has it open."""
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
            # A write-ahead log fixes the page size; leaving it needs the file alone.
            if db.execute("PRAGMA journal_mode = DELETE").fetchone()[0] != "delete":
                return False
            db.execute(f"PRAGMA page_size = {page_size}")
            db.execute("VACUUM")
            return True

    def leave_wal(self, path: str) -> None:
        """Have a file that nobody has open work without a write-ahead log."""
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
            db.execute("PRAGMA journal_mode = DELETE")

    def compact(self, path: str, word_tables: Sequence[str]) -> None:
        """Give back the space of deleted search rows; merge the word lists of these tables."""
        with closing(sqlite3.connect(path, timeout=self._busy)) as db:
            _release_vector_space(db)
            for table in word_tables:
                try:
                    db.execute(f"INSERT INTO {table}({table}) VALUES ('optimize')")
                    db.commit()
                except sqlite3.OperationalError:
                    # The table is missing, or this Python has no full-text module.
                    continue
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def has_row(self, path: str, table: str) -> bool:
        """Whether at least one row of ``table`` can be read of a damaged file."""
        with closing(self._reader(path)) as db:
            return table in _tables_left(db) and any(_rows(db, table))

    def salvage(
        self, source: str, target: str, tables: Sequence[str], page_size: int
    ) -> int:
        """Copy every readable row of ``source`` into the new file ``target``; how many."""
        count = 0
        with (
            _in_whole_pages(source, f"{target}-pages") as whole,
            closing(self._reader(whole)) as old,
            closing(sqlite3.connect(target)) as new,
        ):
            new.execute(f"PRAGMA page_size = {page_size}")
            names = _tables_left(old)
            for table in tables:
                new.execute(
                    f"CREATE TABLE {table} "
                    "(key BLOB PRIMARY KEY NOT NULL, value BLOB NOT NULL)"
                )
                if table not in names:
                    continue
                for rows in _rows(old, table):
                    new.executemany(
                        f"INSERT OR IGNORE INTO {table} VALUES (?, ?)", rows
                    )
                    count += len(rows)
            new.commit()
        return count


@contextmanager
def _in_whole_pages(source: str, copy: str) -> Iterator[str]:
    """``source``, or while this lasts a ``copy`` without the page it is cut within.

    SQLite reads zeros for the rest of such a page, and a row in it would look whole.
    """
    with open(source, "rb") as file:
        page = int.from_bytes(file.read(18)[16:], "big")
    size = Path(source).stat().st_size
    # 1 stands for 65536; without a header SQLite says what is wrong.
    page = 0x10000 if page == 1 else page
    if not page or not size % page:
        yield source
        return
    try:
        shutil.copyfile(source, copy)
        os.truncate(copy, size - size % page)
        if Path(f"{source}-wal").exists():
            shutil.copyfile(f"{source}-wal", f"{copy}-wal")
        yield copy
    finally:
        for name in (copy, f"{copy}-wal", f"{copy}-shm"):
            Path(name).unlink(missing_ok=True)


def _tables_left(db: sqlite3.Connection) -> set[str]:
    """The names of the tables a damaged file still tells."""
    try:
        # Lets SQLite read a file that is shorter than it says.
        db.execute("PRAGMA writable_schema = ON")
        return {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
    except sqlite3.DatabaseError as error:
        _check_lost(error)
        return set()


def is_corruption(error: BaseException) -> bool:
    """Whether SQLite says that a file is damaged, not that it cannot be read just now."""
    code = getattr(error, "sqlite_errorcode", None)
    if code is not None:
        return code & 0xFF in CORRUPT
    return isinstance(error, sqlite3.Error) and any(
        words in str(error) for words in _CORRUPT_WORDS
    )


def _uri(path: str, immutable: bool) -> str:
    mode = "immutable=1" if immutable else "mode=ro"
    return f"{Path(path).resolve().as_uri()}?{mode}"


def _lacks_shared_memory(db: sqlite3.Connection, path: str) -> bool:
    """Whether a full disk keeps ``path``, which nobody writes to, from being opened."""
    try:
        db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.Error as error:
        log = Path(f"{path}-wal")
        return _NO_SHARED_MEMORY in str(error) and not (
            log.exists() and log.stat().st_size
        )
    return False


def _bring_into_memory(path: str) -> None:
    try:
        with open(path, "rb", buffering=0) as file:
            while file.read(_READ_AT_ONCE):
                pass
    except OSError:
        # SQLite says what is wrong with it.
        pass


def _release_vector_space(db: sqlite3.Connection) -> None:
    """Give back what emptied vector tables still hold, as if newly created.

    The vector extension keeps the chunks of deleted rows.
    """
    names = [name for (name,) in db.execute("SELECT name FROM sqlite_master")]
    for table in filter(_VECTOR_TABLE.match, names):
        if db.execute(f'SELECT 1 FROM "{table}_rowids" LIMIT 1').fetchone():
            continue
        for name in names:
            if name.startswith(f"{table}_") and _CHUNK_TABLE.search(name):
                db.execute(f'DELETE FROM "{name}"')
        db.execute("DELETE FROM sqlite_sequence WHERE name = ?", (f"{table}_chunks",))
    db.commit()


def _check_lost(error: sqlite3.DatabaseError) -> None:
    """Raise ``error`` again unless what was read is damaged."""
    lost = getattr(error, "sqlite_errorcode", None) == _PAST_THE_END
    lost = lost or any(words in str(error) for words in _LOST_ROW)
    if not lost and not is_corruption(error):
        raise error


def _rows(db: sqlite3.Connection, table: str) -> Iterator[list[_Row]]:
    read = f"SELECT key, value FROM {table} NOT INDEXED WHERE rowid BETWEEN ? AND ?"
    for start in range(1, _last_row(db, table) + 1, _BATCH):
        end = start + _BATCH - 1
        try:
            found = db.execute(read, (start, end)).fetchall()
        except sqlite3.DatabaseError as error:
            _check_lost(error)
            found = []
            for row in range(start, end + 1):
                try:
                    found += db.execute(read, (row, row)).fetchall()
                except sqlite3.DatabaseError as error:
                    _check_lost(error)
        if found:
            yield found


def _last_row(db: sqlite3.Connection, table: str) -> int:
    """The highest row number of ``table``, or one above it when that is damaged."""
    try:
        query = f"SELECT rowid FROM {table} NOT INDEXED ORDER BY rowid DESC LIMIT 1"
        return next(iter(db.execute(query)), (0,))[0]
    except sqlite3.DatabaseError as error:
        _check_lost(error)
    last = 0
    index = f"INDEXED BY sqlite_autoindex_{table}_1"
    for way in ("NOT INDEXED ORDER BY rowid", index, f"{index} ORDER BY key DESC"):
        try:
            for (row,) in db.execute(f"SELECT rowid FROM {table} {way}"):
                last = max(last, row)
        except sqlite3.DatabaseError as error:
            _check_lost(error)
    return last + _BEYOND


def _orders(source: BinaryIO) -> Iterable[tuple[str, tuple]]:
    while True:
        try:
            yield pickle.load(source)
        except EOFError:
            return


def serve(busy_seconds: float, source: BinaryIO, target: BinaryIO) -> None:
    """Take orders from ``source`` until it ends, and answer each on ``target``."""
    with closing(Work(busy_seconds)) as work:
        for order, values in _orders(source):
            try:
                answer = (True, getattr(work, order)(*values))
            except Exception as error:  # noqa: BLE001 - whoever gave the order gets it
                answer = (False, error)
            pickle.dump(answer, target)
            target.flush()


if __name__ == "__main__":
    serve(float(sys.argv[1]), sys.stdin.buffer, sys.stdout.buffer)
