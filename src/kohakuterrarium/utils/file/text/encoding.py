"""In which encoding a text file is, so that a change of it keeps every other byte.

UTF-8 and UTF-16 are recognized by what the file holds. Anything else is a guess among
the encodings that Windows used for each language.
"""

import codecs
import locale
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO, TypeVar

from kohakuterrarium.utils.file.atomic import open_to_read, read_all

T = TypeVar("T")

_CHUNK = 1024 * 1024
_HEAD = 8192
_UTF16 = ((codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))
# The characters in daily use, by encoding: their first bytes and the lowest second one.
_COMMON = {
    "cp950": (0xA1, 0xC6, 0x40),
    "gb18030": (0xA1, 0xD7, 0xA1),
    "cp932": (0x81, 0x9F, 0x40),
    "cp949": (0xB0, 0xC8, 0xA1),
}
_KANA = re.compile("[\u3041-\u30ff]")
_LABELS = {
    "cp950": "Big5 (cp950)",
    "cp932": "Shift JIS (cp932)",
    "utf-16-le": "UTF-16",
    "utf-16-be": "UTF-16",
}
_SURROGATE = re.compile("[\udc80-\udcff]")
_NOT_ASCII = re.compile(r"[^\x00-\x7f]+")
# Words of cp1251 or cp1252. Only in the second is a high byte among ASCII letters usual.
_WORDS = re.compile(rb"[A-Za-z\xc0-\xff]+")
_CYRILLIC = re.compile(rb"[\xc0-\xff]{2,}")


@dataclass(frozen=True)
class Encoding:
    """How the text of a file becomes its bytes. A byte that is no text is kept as it is."""

    name: str = "utf-8"
    bom: bytes = b""
    guessed: bool = False

    @property
    def usual(self) -> bool:
        """Whether nobody has to be told about it."""
        return self.name == "utf-8"

    @property
    def label(self) -> str:
        return _LABELS.get(self.name, self.name)

    @property
    def codec(self) -> str:
        """The name for ``open`` that leaves the mark at the start out of the text."""
        if self.name == "utf-8":
            return "utf-8-sig"
        return "utf-16" if self.bom else self.name

    def decode(self, raw: bytes) -> str:
        return raw.removeprefix(self.bom).decode(self.name, "surrogateescape")

    def encode(self, text: str) -> bytes:
        """Raises ``UnicodeEncodeError`` for a character that it does not have."""
        return self.bom + text.encode(self.name, "surrogateescape")


def shown(text: str) -> str:
    """``text`` with a replacement character for every byte that is no text."""
    return _SURROGATE.sub("\ufffd", text)


def has_other_bytes(text: str) -> bool:
    """Whether a decoded ``text`` holds bytes that are no text."""
    return _SURROGATE.search(text) is not None


def utf16_of(head: bytes) -> Encoding | None:
    """UTF-16, when the first bytes of a file say so."""
    even = head[: len(head) // 2 * 2]
    for bom, name in _UTF16:
        if head.startswith(bom) and _reads(even[2:], name):
            return Encoding(name, bom)
    halves = {
        "utf-16-le": (even[1::2], even[::2]),
        "utf-16-be": (even[::2], even[1::2]),
    }
    for name, (high, low) in halves.items():
        if high.count(0) * 2 > len(high) and 0 not in low and _reads(even, name):
            return Encoding(name)
    return None


def _reads(raw: bytes, name: str) -> bool:
    try:
        codecs.getincrementaldecoder(name)().decode(raw)
    except UnicodeDecodeError:
        return False
    return True


def encoding_of(path: str | Path) -> Encoding:
    """The encoding of the text file at ``path`` (blocking)."""
    with open_to_read(path) as file:
        head = file.read(_HEAD)
        if found := utf16_of(head):
            return found
        bom = codecs.BOM_UTF8 if head.startswith(codecs.BOM_UTF8) else b""
        decoder = codecs.getincrementaldecoder("utf-8")()
        file.seek(0)
        while chunk := file.read(_CHUNK):
            try:
                decoder.decode(chunk)
            except UnicodeDecodeError:
                return Encoding(bom=bom) if bom else _legacy(chunk)
    return Encoding(bom=bom)


def read_with(path: str | Path, use: Callable[[TextIO], T]) -> tuple[T, Encoding]:
    """What ``use`` makes of the open text file at ``path``, and its encoding (blocking).

    ``use`` is called once more when the file is not in the encoding it began as.
    """
    with open_to_read(path) as file:
        head = file.read(_HEAD)
    bom = codecs.BOM_UTF8 if head.startswith(codecs.BOM_UTF8) else b""
    likely = utf16_of(head) or Encoding(bom=bom)
    try:
        with open_to_read(path, encoding=likely.codec) as file:
            return use(file), likely
    except UnicodeDecodeError:
        found = encoding_of(path)
        with open_to_read(path, encoding=found.codec, errors="surrogateescape") as file:
            return use(file), found


def load_text(path: str | Path) -> tuple[str, Encoding]:
    """The text of a file, its line endings as they are, and its encoding (blocking).

    Writing the text back in that encoding gives the same bytes.
    """
    encoding, raw = encoding_of(path), read_all(path)
    text = encoding.decode(raw)
    if encoding.encode(text) != raw:
        encoding = Encoding("latin-1", guessed=True)
        text = encoding.decode(raw)
    return text, encoding


def mostly_utf8(raw: bytes) -> bool:
    """Whether ``raw`` is UTF-8 with only a few broken characters, or cut in its last."""
    if _reads(raw, "utf-8"):
        return _NOT_ASCII.search(raw.decode("utf-8", "ignore")) is not None
    text = raw.decode("utf-8", "replace")
    return sum(map(len, _NOT_ASCII.findall(text))) > text.count("\ufffd") * 4


def _legacy(sample: bytes) -> Encoding:
    """The most likely encoding of bytes that are no UTF-8."""
    if mostly_utf8(sample):
        return Encoding()
    whole = sample[: sample.rfind(b"\n") + 1] or sample
    own = _own_encoding()
    scores = {name: _score(whole, name) for name in _COMMON}
    # Korean read as Chinese looks common too; Chinese read as Korean does not.
    order = ("cp949", "cp932", "gb18030", "cp950")
    best = max(order, key=lambda name: (scores[name], name == own))
    if scores[best] > 0.7:
        return Encoding(best, guessed=True)
    names = ["cp1252"] if own in ("utf-8", *_COMMON) else [own, "cp1252"]
    words = _WORDS.findall(whole)
    cyrillic = sum(len(word) for word in words if _CYRILLIC.fullmatch(word))
    if cyrillic * 2 > sum(byte >= 0xC0 for word in words for byte in word):
        names.insert(0, "cp1251")
    for name in names:
        if _reads(whole, name):
            return Encoding(name, guessed=True)
    return Encoding("latin-1", guessed=True)


def _in_rows(runs: list[str]) -> bool:
    """Whether most characters of ``runs`` stand beside another one."""
    total = sum(map(len, runs))
    return total > 0 and sum(len(run) for run in runs if len(run) > 1) * 2 >= total


def _score(raw: bytes, name: str) -> float:
    """How much of ``raw`` is characters in daily use of ``name``, several in a row."""
    try:
        text = raw.decode(name)
    except UnicodeDecodeError:
        return 0.0
    runs = _NOT_ASCII.findall(text)
    if not _in_rows(runs) or (name == "cp932" and not _KANA.search(text)):
        return 0.0
    low, high, second = _COMMON[name]
    chars = [char.encode(name) for run in runs for char in run]
    common = [c for c in chars if len(c) == 2 and low <= c[0] <= high]
    return sum(c[1] >= second for c in common) / len(chars)


def system_encoding() -> str:
    """What this system writes text in that is not UTF-8, also where Python itself reads
    and writes UTF-8 (its UTF-8 mode, which is usual from 3.15 on)."""
    if sys.version_info >= (3, 11):
        return locale.getencoding()
    return locale.getpreferredencoding(False)


def _own_encoding() -> str:
    try:
        name = codecs.lookup(system_encoding()).name
    except LookupError:
        return "utf-8"
    # ASCII is what a system without a language has: it says nothing of other bytes.
    same = {"gbk": "gb18030", "big5": "cp950", "shift_jis": "cp932", "ascii": "utf-8"}
    return same.get(name, name)


__all__ = [
    "Encoding",
    "encoding_of",
    "has_other_bytes",
    "load_text",
    "mostly_utf8",
    "read_with",
    "shown",
    "system_encoding",
    "utf16_of",
]
