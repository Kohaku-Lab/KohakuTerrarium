"""Recognize standalone session memory archives on a private copy."""

import gc
import re
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

# Full-text tables of the current and the former index, with their columns.
_TEXT_TABLES = {
    "history_blocks": ("content", "facets"),
    "memory_fts": ("content",),
}
_TEXT_PARTS = ("values", "data", "idx", "content", "docsize", "config")


def _virtual_table(sql: str, name: str, module: str) -> bool:
    identifier = rf'(?:{name}|"{name}"|\'{name}\'|`{name}`|\[{name}\])'
    return bool(
        re.match(
            rf"\s*CREATE\s+VIRTUAL\s+TABLE\s+{identifier}\s+USING\s+{module}\s*\(",
            sql,
            re.I,
        )
    )


def _columns(db: sqlite3.Connection, table: str) -> list[tuple[str, str, int]]:
    return [
        (row[1], row[2].upper(), row[5])
        for row in db.execute(f'PRAGMA table_info("{table}")')
    ]


def _legacy_memory_only(path: Path) -> bool:
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('trigger', 'view') LIMIT 1"
        ).fetchone():
            return False
        tables = dict(
            db.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
        )
        texts = [name for name in _TEXT_TABLES if name in tables]
        if "memory_state" not in tables or not texts:
            return False
        allowed = {
            "memory_state",
            "history_vectors",
            "sqlite_sequence",
            "kohakuvault_meta",
        }
        for name in texts:
            allowed |= {name, *(f"{name}_{part}" for part in _TEXT_PARTS)}
        for name in tables.keys() - allowed:
            match = re.fullmatch(
                r"(memory_vec_([1-9][0-9]*)d)(?:_info|_chunks|_rowids|_vector_chunks[0-9]+|_metadatachunks[0-9]+|_values)?",
                name,
            )
            if match is None:
                return False
            sql = tables.get(match[1], "")
            if not _virtual_table(sql, match[1], "vec0") or not re.search(
                rf"(?:\(|,)\s*vector\s+float\s*\[\s*{match[2]}\s*\]", sql, re.I
            ):
                return False
        key_values = {"memory_state", "history_vectors"} & tables.keys()
        return all(
            _columns(db, name) == [("key", "BLOB", 1), ("value", "BLOB", 0)]
            for name in key_values
        ) and all(
            _virtual_table(tables[name], name, "fts5")
            and _columns(db, name)
            == [(column, "", 0) for column in (*_TEXT_TABLES[name], "value_ref")]
            and _columns(db, f"{name}_values")
            == [("id", "INTEGER", 1), ("value", "BLOB", 0)]
            for name in texts
        )
    finally:
        db.close()


def copy_legacy_memory_only(source: Path) -> bool:
    """Classify a missing-meta archive from a private file family copy."""
    tmp = Path(tempfile.mkdtemp(prefix="kt-session-read-"))
    try:
        target = tmp / source.name
        shutil.copy2(source, target)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{source}{suffix}")
            if sidecar.exists():
                shutil.copy2(sidecar, Path(f"{target}{suffix}"))
        return _legacy_memory_only(target)
    finally:
        for attempt in range(4):
            try:
                shutil.rmtree(tmp)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                gc.collect()
                time.sleep(0.02 * (attempt + 1))
