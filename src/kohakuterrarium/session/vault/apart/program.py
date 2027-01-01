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
# How many bytes of other pages stand for missing ones at most: a damaged header may
# count any number of them.
_FILL_AT_MOST = 1 << 30
_Row = tuple[bytes, bytes]
# The answer to a check of a file whose tables KT did not make.
OTHERS = "tables of others"
_WORD = re.compile(r"\w+|[^\w\s]")
# What reading a row of random bytes can end in, besides SQLite's word for damage.
_LOST_ROW = ("too big", "Could not decode")
# SQLITE_IOERR_SHORT_READ: the page would lie past the end of the file.
_PAST_THE_END = 522
# What SQLite also says when it cannot make the file of its shared memory.
_IO_ERROR = "disk I/O error"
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

    def check(self, path: str, read_ahead: bool, script: str) -> str:
        """What SQLite says after a look through all of ``path``, :data:`OTHERS` when it
        finds no fault in it and KT did not make its tables by ``script``.

        ``read_ahead`` has the system read the file first; SQLite asks for one small
        page at a time.
        """
        if read_ahead:
            _bring_into_memory(path)
        with closing(self._reader(path)) as db:
            report = db.execute("PRAGMA integrity_check(1)").fetchone()[0]
            return OTHERS if report == "ok" and not made_by(db, script) else report

    def read_into(self, source: str, target: str, script: str, page_size: int) -> int:
        """Copy the rows of ``source`` into the tables that ``script`` makes in the new file
        ``target``; how many."""
        count = 0
        with (
            closing(self._reader(source)) as old,
            closing(sqlite3.connect(target)) as new,
        ):
            new.execute(f"PRAGMA page_size = {page_size}")
            new.executescript(script)
            there = _tables_left(old)
            tables = new.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            for (table,) in tables.fetchall():
                if table.startswith("sqlite_") or table not in there:
                    continue
                own, its = (
                    [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
                    for db in (new, old)
                )
                names = [name for name in own if name in its]
                if not names:
                    continue
                columns, marks = ", ".join(names), ", ".join("?" * len(names))
                rows = old.execute(f"SELECT {columns} FROM {table}")
                into = f"INSERT OR IGNORE INTO {table} ({columns}) VALUES ({marks})"
                while found := rows.fetchmany(_BATCH):
                    new.executemany(into, found)
                    count += len(found)
            new.commit()
        return count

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
            return table in _tables_left(db) and any(_rows([db], table))

    @contextmanager
    def _readers(self, source: str, copy: str) -> Iterator[list[sqlite3.Connection]]:
        """``source``, and before it a ``copy`` with other pages for those it lacks.

        SQLite may read zeros for a page that is missing or cut, and a row in it would
        look whole. Only what both say is in the file.
        """
        with closing(self._reader(source)) as db:
            _tables_left(db)
            page, whole, missing = _missing_pages(db, source)
            if not missing:
                yield [db]
                return
            try:
                shutil.copyfile(source, copy)
                with open(copy, "r+b") as file:
                    file.truncate(whole * page)
                    file.seek(0, os.SEEK_END)
                    for _ in range(missing):
                        # No page of a table, and none that names a next one.
                        file.write(bytes(4) + b"\x01" * (page - 4))
                if Path(f"{source}-wal").exists():
                    shutil.copyfile(f"{source}-wal", f"{copy}-wal")
                with closing(self._reader(copy)) as filled:
                    yield [filled, db]
            finally:
                for name in (copy, f"{copy}-wal", f"{copy}-shm"):
                    Path(name).unlink(missing_ok=True)

    def salvage(
        self, source: str, target: str, tables: Sequence[str], page_size: int
    ) -> int:
        """Copy every readable row of ``source`` into the new file ``target``; how many."""
        count = 0
        with (
            self._readers(source, f"{target}-pages") as readers,
            closing(sqlite3.connect(target)) as new,
        ):
            new.execute(f"PRAGMA page_size = {page_size}")
            names = set.intersection(*map(_tables_left, readers))
            for table in tables:
                new.execute(
                    f"CREATE TABLE {table} "
                    "(key BLOB PRIMARY KEY NOT NULL, value BLOB NOT NULL)"
                )
                if table not in names:
                    continue
                for rows in _rows(readers, table):
                    new.executemany(
                        f"INSERT OR IGNORE INTO {table} VALUES (?, ?)", rows
                    )
                    count += len(rows)
            new.commit()
        return count


def made_by(db: sqlite3.Connection, script: str) -> bool:
    """Whether the tables of ``db`` that ``script`` names are as it makes them, and nothing
    but a table or an index is in it. Further tables may be there; KT does not use them.
    """
    with closing(sqlite3.connect(":memory:")) as own:
        own.executescript(script)
        wanted = {name: _laid_out(*row) for name, row in _objects(own)}
    tables, seen = {table for _, _, table, _ in wanted.values()}, set()
    for name, row in _objects(db):
        if row[0] not in ("table", "index") or name in seen:
            return False
        seen.add(name)
        is_used = name in wanted or str(row[2]).casefold() in tables
        if is_used and wanted.get(name) != _laid_out(*row):
            return False
    return db.execute("PRAGMA encoding").fetchone()[0] == "UTF-8"


def _objects(db: sqlite3.Connection) -> Iterator[tuple[str, tuple]]:
    """What is in a database, by the name under which SQLite finds it."""
    for row in db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master"):
        yield str(row[1]).casefold(), row


def _laid_out(kind: str, name: str, table: str, sql: str | None) -> tuple:
    """A row of the schema with the words and signs of its statement in one way."""
    return kind, name, table, tuple(_WORD.findall(sql.casefold())) if sql else ()


def _missing_pages(db: sqlite3.Connection, path: str) -> tuple[int, int, int]:
    """The page size of ``path``, how many whole pages are there and how many are not."""
    with open(path, "rb") as file:
        head = file.read(100)
    page = int.from_bytes(head[16:18], "big")
    # 1 stands for 65536; without a header SQLite says what is wrong.
    page = 0x10000 if page == 1 else page
    if not page:
        return 0, 0, 0
    whole, rest = divmod(Path(path).stat().st_size, page)
    # The count of the header holds only when it was written with the last change.
    told = int.from_bytes(head[28:32], "big") if head[24:28] == head[92:96] else 0
    try:
        counted = db.execute("PRAGMA page_count").fetchone()[0]
    except sqlite3.DatabaseError as error:
        _check_lost(error)
        counted = 0
    missing = max(counted - whole, told - whole, 1 if rest else 0)
    return page, whole, min(missing, _FILL_AT_MOST // page)


def _tables_left(db: sqlite3.Connection) -> set[str]:
    """The names of the tables a damaged file still tells."""
    try:
        # Lets SQLite read a file that is shorter than it says.
        db.execute("PRAGMA writable_schema = ON")
        # Anything else with the name of a table has no rows of its own.
        found = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {name.casefold() for (name,) in found}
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
        return _IO_ERROR in str(error) and not (log.exists() and log.stat().st_size)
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


def _check_lost(error: sqlite3.DatabaseError, copied: bool = False) -> None:
    """Raise ``error`` again unless what was read is damaged.

    Python before 3.11 gives no number. The disk is well when the file was just
    ``copied``, so that an error of reading means a page past the end.
    """
    code = getattr(error, "sqlite_errorcode", None)
    lost = code == _PAST_THE_END
    lost = lost or (copied and code is None and _IO_ERROR in str(error))
    lost = lost or any(words in str(error) for words in _LOST_ROW)
    if not lost and not is_corruption(error):
        raise error


def _rows(readers: Sequence[sqlite3.Connection], table: str) -> Iterator[list[_Row]]:
    """The rows of ``table`` that every one of ``readers`` has."""
    for start in range(1, _last_row(readers[0], table) + 1, _BATCH):
        copied = len(readers) > 1
        found, *others = (_rows_from(db, table, start, copied) for db in readers)
        for other in map(set, others):
            found = [row for row in found if row in other]
        if found:
            yield found


def _rows_from(
    db: sqlite3.Connection, table: str, start: int, copied: bool
) -> list[_Row]:
    """The readable rows of one batch."""
    read = f"SELECT key, value FROM {table} NOT INDEXED WHERE rowid BETWEEN ? AND ?"
    end = start + _BATCH - 1
    try:
        return db.execute(read, (start, end)).fetchall()
    except sqlite3.DatabaseError as error:
        _check_lost(error, copied)
    found = []
    for row in range(start, end + 1):
        try:
            found += db.execute(read, (row, row)).fetchall()
        except sqlite3.DatabaseError as error:
            _check_lost(error, copied)
    return found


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
